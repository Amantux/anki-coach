"""Whether cards are waiting."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant

from .entity import CoachEntity


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities) -> None:
    async_add_entities([Waiting(entry.runtime_data, "waiting")])


class Waiting(CoachEntity, BinarySensorEntity):
    @property
    def is_on(self) -> bool:
        return self.coordinator.data["today"]["due"] > 0
