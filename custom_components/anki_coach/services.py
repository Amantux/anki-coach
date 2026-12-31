"""Actions that give data back, for automations and scripts."""
from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .api import CannotConnect, Refused, WrongToken
from .const import DOMAIN
from .coordinator import Coordinator


def _count(most: int):
    return vol.All(vol.Coerce(int), vol.Range(1, most))


# action -> (tool, fields)
ACTIONS = {
    "lesson": ("lesson_material", {vol.Optional("new_words"): _count(30), vol.Optional("deck"): cv.string}),
    "weak_words": ("weak_words", {vol.Optional("limit"): _count(100), vol.Optional("days"): _count(3650)}),
    "missing_words": ("missing_words", {vol.Optional("limit"): _count(100),
                                        vol.Optional("level"): vol.All(vol.Coerce(int), vol.In((1, 2, 3)))}),
    "find_cards": ("find_cards", {vol.Required("text"): cv.string, vol.Optional("limit"): _count(50)}),
}


async def ask(coordinator: Coordinator, name: str, **arguments: Any) -> dict[str, Any]:
    try:
        return await coordinator.server.tool(name, **arguments)
    except Refused as err:
        raise HomeAssistantError(str(err)) from err
    except (CannotConnect, WrongToken) as err:
        raise HomeAssistantError("The Anki server does not answer, or refuses the token.") from err


@callback
def register(hass: HomeAssistant) -> None:
    def handler(name: str):
        async def run(call: ServiceCall) -> ServiceResponse:
            entries = hass.config_entries.async_entries(DOMAIN)
            if not entries or entries[0].state is not ConfigEntryState.LOADED:
                raise ServiceValidationError("The Anki Study Coach is not set up or not connected.")
            return await ask(entries[0].runtime_data, name, **call.data)
        return run

    for action, (name, fields) in ACTIONS.items():
        hass.services.async_register(DOMAIN, action, handler(name), vol.Schema(fields), SupportsResponse.ONLY)
