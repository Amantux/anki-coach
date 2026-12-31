"""Shows nudges on the chosen phones and handles their buttons."""
from __future__ import annotations

import logging
from typing import Any

from aiohttp import web
from homeassistant.components import webhook
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_WEBHOOK_ID
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.dispatcher import async_dispatcher_send

from .const import CONF_LATER, CONF_PHONES, DOMAIN, SIGNAL_NUDGE
from .coordinator import Coordinator
from .services import ask

_LOGGER = logging.getLogger(__name__)
TAG = "anki_coach"
LATER, ANSWER = "ANKI_COACH_LATER", "ANKI_COACH_ANSWER"
ANDROID, IPHONE = "app://com.ichi2.anki", "anki://x-callback-url/sync"
TEXTS = ("kind", "title", "message", "word", "answer")


class Nudger:
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, coordinator: Coordinator) -> None:
        self.hass, self.entry, self.coordinator = hass, entry, coordinator
        self.last: dict[str, str] = {}

    async def webhook(self, hass: HomeAssistant, webhook_id: str, request) -> web.Response | None:
        """Answers at once, as phones can be slow. The answer is how the server knows it arrived."""
        try:
            got = await request.json()
            body = {k: str(got.get(k) or "")[:500] for k in TEXTS}
        except (ValueError, AttributeError):
            return None
        if body["kind"] not in ("nudge", "done"):
            return None
        self.last = body
        async_dispatcher_send(self.hass, SIGNAL_NUDGE, body)
        self.entry.async_create_background_task(self.hass, self._came(body), "anki_coach nudge")
        return web.json_response({"phones": len(self.entry.options.get(CONF_PHONES, []))})

    async def _came(self, body: dict[str, str]) -> None:
        if body["kind"] == "done":
            await self._show(None, "clear_notification", [])
            await self.coordinator.async_request_refresh()
            return
        buttons = [{"action": ANSWER, "title": "Show answer"}] if body["answer"] else []
        await self._show(body["title"], body["message"], [*buttons, {"action": LATER, "title": "Later"}])

    async def pressed(self, event: Event) -> None:
        action = event.data.get("action")
        later = [{"action": LATER, "title": "Later"}]
        if action == ANSWER:
            word, answer = self.last.get("word"), self.last.get("answer")
            if not answer and self.coordinator.data and (w := self.coordinator.data["today"]["word"]):
                # Home Assistant restarted since: it is still the word of the day.
                word, answer = w["word"], ": ".join(filter(None, (w["pinyin"], w["meaning"])))
            if answer:
                await self._show(word, answer, later)
        elif action == LATER:
            try:
                await ask(self.coordinator, "nudge_later", minutes=int(self.entry.options.get(CONF_LATER, 60)))
            except HomeAssistantError as err:
                _LOGGER.warning("Could not set a later nudge: %s", err)
                await self._show("Not set for later", "The Anki server does not answer.", later)

    async def _show(self, title: str | None, message: str, buttons: list[dict[str, str]]) -> None:
        for device_id in self.entry.options.get(CONF_PHONES, []):
            if not (found := self._phone(device_id)):
                _LOGGER.warning("A chosen phone is gone or takes no notifications: choose it again in the options")
                continue
            service, open_anki = found
            data: dict[str, Any] = {"tag": TAG}
            if title is not None:
                study = {"action": "URI", "title": "Study now", "uri": open_anki}
                data |= {"channel": "Anki", "url": open_anki, "clickAction": open_anki, "actions": [study, *buttons]}
            try:
                await self.hass.services.async_call("notify", service, {
                    "message": message, "data": data, **({"title": title} if title else {})}, blocking=True)
            except HomeAssistantError as err:
                _LOGGER.warning("Could not notify %s: %s", service, err)

    def _phone(self, device_id: str) -> tuple[str, str] | None:
        """The notify action of a phone, and how it opens Anki."""
        if "mobile_app" not in self.hass.config.components:
            return None
        from homeassistant.components.mobile_app.util import get_notify_service, webhook_id_from_device_id
        hook = webhook_id_from_device_id(self.hass, device_id)
        service = hook and get_notify_service(self.hass, hook)
        if not service:
            return None
        device = dr.async_get(self.hass).async_get(device_id)
        apple = device is not None and (device.manufacturer or "").lower() == "apple"
        return service, IPHONE if apple else ANDROID


@callback
def start(hass: HomeAssistant, entry: ConfigEntry, coordinator: Coordinator) -> None:
    nudger = Nudger(hass, entry, coordinator)
    webhook_id = entry.data[CONF_WEBHOOK_ID]
    webhook.async_register(hass, DOMAIN, "Anki Study Coach", webhook_id, nudger.webhook, local_only=True,
                           allowed_methods=["POST"])
    entry.async_on_unload(lambda: webhook.async_unregister(hass, webhook_id))
    entry.async_on_unload(hass.bus.async_listen("mobile_app_notification_action", nudger.pressed))
