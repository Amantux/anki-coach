"""Each nudge as an event, for automations: a speaker, a light, a display."""
from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import SIGNAL_NUDGE
from .entity import CoachEntity


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities) -> None:
    async_add_entities([Nudge(entry.runtime_data, "nudge")])


class Nudge(CoachEntity, EventEntity):
    _attr_event_types = ["nudge", "done"]

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_NUDGE, self._came))

    @callback
    def _came(self, body: dict[str, str]) -> None:
        self._trigger_event(body["kind"], {k: body[k] for k in ("title", "message", "word", "answer")})
        self.async_write_ha_state()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Only a nudge changes this one."""
