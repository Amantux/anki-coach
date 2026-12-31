"""Asks the server how the deck is doing."""
from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.components import webhook
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_WEBHOOK_ID
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.network import NoURLAvailableError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import CannotConnect, Refused, Server, WrongToken
from .const import CONF_ADDON, DOMAIN

_LOGGER = logging.getLogger(__name__)
# Each look also syncs with AnkiWeb, so not more often.
EVERY = timedelta(minutes=15)


class Coordinator(DataUpdateCoordinator[dict[str, Any]]):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, server: Server) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, config_entry=entry, update_interval=EVERY)
        self.server = server

    async def tell(self) -> dict[str, Any] | None:
        """Tell the server where nudges go."""
        config = self.hass.config
        if CONF_ADDON in self.config_entry.data and config.api and not config.api.use_ssl:
            # Between add-ons and Home Assistant this name always works, a .local one may not.
            path = webhook.async_generate_path(self.config_entry.data[CONF_WEBHOOK_ID])
            return await self.server.connect(f"http://homeassistant:{config.api.port}{path}", config.time_zone)
        try:
            address = webhook.async_generate_url(self.hass, self.config_entry.data[CONF_WEBHOOK_ID],
                                                 allow_external=False, prefer_external=False)
        except NoURLAvailableError:
            _LOGGER.warning("Nudges cannot arrive: set the local network address in Settings > System > Network")
            return None
        return await self.server.connect(address, config.time_zone)

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            nudges = await self.server.tool("nudge_settings")
            if nudges["problem"]:       # it lost, or never got, the address for nudges
                nudges = await self.tell() or nudges
            return {"today": await self.server.tool("study_today"),
                    "progress": await self.server.tool("hsk_progress"),
                    "nudges": nudges}
        except WrongToken as err:
            raise ConfigEntryAuthFailed("The token is not accepted") from err
        except CannotConnect as err:
            raise UpdateFailed("The Anki server does not answer") from err
        except Refused as err:
            raise UpdateFailed(str(err)) from err
