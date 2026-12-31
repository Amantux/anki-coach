"""Anki Study Coach: your deck, your progress and nudges, from the Anki MCP server."""
from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_TOKEN, CONF_URL, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from . import nudge, services
from .api import CannotConnect, Refused, Server, WrongToken, assist_entries
from .const import DOMAIN
from .coordinator import Coordinator

_LOGGER = logging.getLogger(__name__)
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.EVENT, Platform.SENSOR, Platform.SWITCH]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    services.register(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    server = Server(async_get_clientsession(hass), entry.data[CONF_URL], entry.data[CONF_TOKEN])
    coordinator = entry.runtime_data = Coordinator(hass, entry, server)
    nudge.start(hass, entry, coordinator)       # first: the look at the deck can take a while
    try:
        await coordinator.tell()
    except (CannotConnect, Refused, WrongToken):
        pass        # the look below says what is wrong, and tells it again
    await coordinator.async_config_entry_first_refresh()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """The server forgets the address, and Assist loses the deck with its token."""
    server = Server(async_get_clientsession(hass), entry.data[CONF_URL], entry.data[CONF_TOKEN])
    for other in assist_entries(hass, server):
        await hass.config_entries.async_remove(other.entry_id)
    try:
        await server.connect("", hass.config.time_zone)
    except (CannotConnect, Refused, WrongToken):
        _LOGGER.info("The Anki server could not be told that the integration is removed")
