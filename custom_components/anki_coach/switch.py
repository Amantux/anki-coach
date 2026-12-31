"""Nudges on or off."""
from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant

from .entity import CoachEntity
from .services import ask


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities) -> None:
    async_add_entities([Nudges(entry.runtime_data, "nudges")])


class Nudges(CoachEntity, SwitchEntity):
    @property
    def is_on(self) -> bool:
        return self.coordinator.data["nudges"]["on"]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        n = self.coordinator.data["nudges"]
        return {"times": n["times"], "quiet_until": n["quiet_until"], "problem": n["problem"]}

    async def _set(self, on: bool) -> None:
        nudges = await ask(self.coordinator, "set_nudges", on=on)
        self.coordinator.async_set_updated_data({**self.coordinator.data, "nudges": nudges})

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)
