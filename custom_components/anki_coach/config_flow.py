"""Set up on screen: the server, then the phones."""
from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components import webhook
from homeassistant.config_entries import (
    SOURCE_USER,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_TOKEN, CONF_URL, CONF_WEBHOOK_ID
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.service_info.hassio import HassioServiceInfo
from yarl import URL

from .api import CannotConnect, Refused, Server, WrongToken, assist_entries
from .const import CONF_ADDON, CONF_ASSIST, CONF_LATER, CONF_PHONES, DOMAIN

SECRET = selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD))
OPTIONS = vol.Schema({
    vol.Optional(CONF_PHONES, default=[]): selector.DeviceSelector(selector.DeviceSelectorConfig(
        multiple=True, filter=selector.DeviceFilterSelectorConfig(integration="mobile_app"))),
    vol.Optional(CONF_LATER, default=60): selector.NumberSelector(selector.NumberSelectorConfig(
        min=10, max=240, step=10, unit_of_measurement="min", mode=selector.NumberSelectorMode.SLIDER))})


class CoachFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}

    async def _problem(self, url: str, token: str) -> str | None:
        try:
            parsed = URL(url)
            if parsed.scheme not in ("http", "https") or not parsed.host:
                return "invalid_url"
        except ValueError:
            return "invalid_url"
        try:
            await Server(async_get_clientsession(self.hass), url, token).tool("nudge_settings")
        except WrongToken:
            return "invalid_auth"
        except (CannotConnect, Refused):
            return "cannot_connect"
        return None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self._async_current_entries(include_ignore=False):
            return self.async_abort(reason="single_instance_allowed")
        errors = {}
        if user_input is not None:
            url, token = user_input[CONF_URL].strip().rstrip("/"), user_input[CONF_TOKEN].strip()
            if problem := await self._problem(url, token):
                errors["base"] = problem
            else:
                self._data = {CONF_URL: url, CONF_TOKEN: token, CONF_WEBHOOK_ID: webhook.async_generate_id()}
                return await self.async_step_phones()
        schema = vol.Schema({vol.Required(CONF_URL): str, vol.Required(CONF_TOKEN): SECRET})
        return self.async_show_form(step_id="user", errors=errors, data_schema=self.add_suggested_values_to_schema(
            schema, {CONF_URL: (user_input or {}).get(CONF_URL, "")}))

    async def async_step_phones(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is None:
            return self.async_show_form(step_id="phones", data_schema=OPTIONS.extend(
                {vol.Optional(CONF_ASSIST, default=True): bool}))
        if self._async_current_entries(include_ignore=False):
            return self.async_abort(reason="single_instance_allowed")
        if user_input.pop(CONF_ASSIST, False):
            # Home Assistant's own MCP integration gives the tools to Assist.
            server = Server(async_get_clientsession(self.hass), self._data[CONF_URL], self._data[CONF_TOKEN])
            self.hass.async_create_task(self.hass.config_entries.flow.async_init(
                "mcp", context={"source": SOURCE_USER}, data={CONF_URL: server.mcp_url}))
        return self.async_create_entry(title="Anki", data=self._data, options=user_input)

    async def async_step_hassio(self, discovery_info: HassioServiceInfo) -> ConfigFlowResult:
        """The add-on runs here and says where. It says so at each start, so changes arrive too."""
        config = discovery_info.config
        found = {CONF_URL: f"http://{config['host']}:{config['port']}", CONF_TOKEN: config["token"]}
        await self.async_set_unique_id(discovery_info.slug, raise_on_progress=False)
        for flow in self._async_in_progress(include_uninitialized=True):
            if flow["context"].get("unique_id") == discovery_info.slug:
                self.hass.config_entries.flow.async_abort(flow["flow_id"])      # an older card, maybe with an old token
        for entry in self._async_current_entries(include_ignore=False):
            if entry.data.get(CONF_ADDON) != discovery_info.slug:
                return self.async_abort(reason="single_instance_allowed")      # set up by hand: left alone
            return self.async_update_reload_and_abort(entry, data_updates=found, reason="already_configured",
                                                      reload_even_if_entry_is_unchanged=False)
        self._abort_if_unique_id_configured()       # ignored
        self._data = {**found, CONF_ADDON: discovery_info.slug, CONF_WEBHOOK_ID: webhook.async_generate_id()}
        self.context["title_placeholders"] = {"name": discovery_info.name}
        return await self.async_step_hassio_confirm()

    async def async_step_hassio_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self._async_current_entries(include_ignore=False):
            return self.async_abort(reason="single_instance_allowed")
        errors = {}
        if user_input is not None:
            if not (problem := await self._problem(self._data[CONF_URL], self._data[CONF_TOKEN])):
                return self.async_create_entry(title="Anki", data=self._data, options=user_input)
            errors["base"] = problem
        return self.async_show_form(step_id="hassio_confirm", data_schema=OPTIONS, errors=errors)

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reconfigure()

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = (self._get_reauth_entry() if self.source == "reauth" else self._get_reconfigure_entry())
        errors = {}
        if user_input is not None:
            url, token = user_input[CONF_URL].strip().rstrip("/"), user_input[CONF_TOKEN].strip()
            if problem := await self._problem(url, token):
                errors["base"] = problem
            else:
                await self._move(entry, Server(async_get_clientsession(self.hass), url, token))
                return self.async_update_reload_and_abort(entry, data_updates={CONF_URL: url, CONF_TOKEN: token})
        schema = vol.Schema({vol.Required(CONF_URL): str, vol.Required(CONF_TOKEN): SECRET})
        return self.async_show_form(step_id="reconfigure", errors=errors, data_schema=
                                    self.add_suggested_values_to_schema(schema, {CONF_URL: entry.data[CONF_URL]}))

    async def _move(self, entry: ConfigEntry, new: Server) -> None:
        """Assist follows, and a server at the old address stops nudging."""
        old = Server(async_get_clientsession(self.hass), entry.data[CONF_URL], entry.data[CONF_TOKEN])
        for other in assist_entries(self.hass, old):
            self.hass.config_entries.async_update_entry(other, data={**other.data, CONF_URL: new.mcp_url})
            self.hass.config_entries.async_schedule_reload(other.entry_id)
        if old.url != new.url:
            try:
                await old.connect("", self.hass.config.time_zone)
            except (CannotConnect, Refused, WrongToken):
                pass        # gone already

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return CoachOptions()


class CoachOptions(OptionsFlowWithReload):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(step_id="init", data_schema=self.add_suggested_values_to_schema(
            OPTIONS, self.config_entry.options))
