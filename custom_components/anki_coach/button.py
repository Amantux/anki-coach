"""Nudge me now."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant

from .entity import CoachEntity
from .services import ask


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities) -> None:
    async_add_entities([NudgeNow(entry.runtime_data, "nudge_now")])


class NudgeNow(CoachEntity, ButtonEntity):
    async def async_press(self) -> None:
        await ask(self.coordinator, "nudge_now")
