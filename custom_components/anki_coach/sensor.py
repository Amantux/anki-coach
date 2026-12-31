"""Cards waiting, streak, HSK progress and a word to think about."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.const import PERCENTAGE, UnitOfTime
from homeassistant.core import HomeAssistant

from .entity import CoachEntity

COUNT = SensorStateClass.MEASUREMENT


@dataclass(frozen=True, kw_only=True)
class CoachSensor(SensorEntityDescription):
    value: Callable[[dict[str, Any]], Any]
    more: Callable[[dict[str, Any]], dict[str, Any]] = lambda d: {}


def level(n: int) -> Callable[[dict[str, Any]], dict[str, Any]]:
    return lambda d: next(x for x in d["progress"]["levels"] if x["level"] == n)


def known(n: int) -> Callable[[dict[str, Any]], int]:
    def percent(d: dict[str, Any]) -> int:
        x = level(n)(d)
        return round(100 * (x["mature"] + x["young"]) / x["words"])
    return percent


SENSORS = (
    CoachSensor(key="due", native_unit_of_measurement="cards", state_class=COUNT, value=lambda d: d["today"]["due"],
                more=lambda d: {"sync": d["today"].get("sync")}),
    CoachSensor(key="new", native_unit_of_measurement="cards", state_class=COUNT, value=lambda d: d["today"]["new"]),
    CoachSensor(key="done_today", native_unit_of_measurement="cards", state_class=COUNT,
                value=lambda d: d["today"]["done_today"]),
    CoachSensor(key="minutes_left", native_unit_of_measurement=UnitOfTime.MINUTES, state_class=COUNT,
                value=lambda d: d["today"]["minutes_left"]),
    CoachSensor(key="streak", native_unit_of_measurement=UnitOfTime.DAYS, state_class=COUNT,
                value=lambda d: d["today"]["streak_days"]),
    CoachSensor(key="word", value=lambda d: (d["today"]["word"] or {}).get("word"),
                more=lambda d: {k: v for k, v in (d["today"]["word"] or {}).items() if k != "word"}),
    *(CoachSensor(key=f"hsk_{n}", native_unit_of_measurement=PERCENTAGE, state_class=COUNT, value=known(n),
                  more=level(n)) for n in (1, 2, 3)),
)


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities) -> None:
    async_add_entities(Sensor(entry.runtime_data, d) for d in SENSORS)


class Sensor(CoachEntity, SensorEntity):
    entity_description: CoachSensor

    def __init__(self, coordinator, description: CoachSensor) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        return self.entity_description.value(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self.entity_description.more(self.coordinator.data)
