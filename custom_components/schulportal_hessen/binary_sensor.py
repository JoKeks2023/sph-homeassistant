"""Cancellation (Entfall) and holiday binary sensors for Schulportal Hessen."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import SphConfigEntry
from .cancellations import cancellations_on, first_hours_cancelled
from .const import APPLET_SUBSTITUTIONS, CONF_FIRST_HOURS, DEFAULT_FIRST_HOURS
from .coordinator import SphData
from .entity import SphEntity
from .holidays import KNOWN_UNTIL
from .subjects import full_subject

SCAN_INTERVAL = timedelta(minutes=1)


@dataclass(frozen=True, kw_only=True)
class SphBinarySensorDescription(BinarySensorEntityDescription):
    """Description of a cancellation sensor."""

    day_offset: int
    first_hours_only: bool = False


BINARY_SENSORS: tuple[SphBinarySensorDescription, ...] = (
    SphBinarySensorDescription(key="cancellation_today", day_offset=0),
    SphBinarySensorDescription(
        key="cancellation_first_hours", day_offset=0, first_hours_only=True
    ),
    SphBinarySensorDescription(key="cancellation_tomorrow", day_offset=1),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: SphConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Create the sensors; cancellations need the substitution plan."""
    coordinator = entry.runtime_data
    entities: list[BinarySensorEntity] = [
        SphHolidaySensor(coordinator, "holiday_today", 0),
        SphHolidaySensor(coordinator, "holiday_tomorrow", 1),
    ]
    if coordinator.data.has_applet(APPLET_SUBSTITUTIONS):
        entities += [SphCancellationSensor(coordinator, d) for d in BINARY_SENSORS]
    async_add_entities(entities)


class SphHolidaySensor(SphEntity, BinarySensorEntity):
    """On if the day is a school holiday, public holiday or extra free day.

    A plain weekend is not a holiday, so the sensor stays off.
    """

    # The day rolls over with the clock, so re-evaluate from cached data.
    _attr_should_poll = True

    def __init__(self, coordinator, key: str, day_offset: int) -> None:
        """Initialise the sensor."""
        super().__init__(coordinator, key)
        self._day_offset = day_offset

    async def async_update(self) -> None:
        """Re-evaluate; never hits the portal."""

    @property
    def available(self) -> bool:
        """Always available: the dates do not come from the portal."""
        return True

    def _day(self) -> date:
        return dt_util.now().date() + timedelta(days=self._day_offset)

    @property
    def is_on(self) -> bool | None:
        """Return True on a free day, None beyond the published dates."""
        day = self._day()
        if day in self.coordinator.data.free_days:
            return True
        return None if day > KNOWN_UNTIL else False

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the date and the name of the holiday."""
        day = self._day()
        return {"date": day.isoformat(), "reason": self.coordinator.data.free_days.get(day)}


class SphCancellationSensor(SphEntity, BinarySensorEntity):
    """On if a lesson of the own class is cancelled on the given day."""

    entity_description: SphBinarySensorDescription
    # The day rolls over with the clock, so re-evaluate from cached data.
    _attr_should_poll = True

    def __init__(self, coordinator, description: SphBinarySensorDescription) -> None:
        """Initialise the sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    async def async_update(self) -> None:
        """Re-evaluate from cached data; never hits the portal."""

    @property
    def available(self) -> bool:
        """Unavailable until substitutions were loaded once (not "no cancellation")."""
        return super().available and self.coordinator.data.has_fetched("substitutions")

    @property
    def _first_hours(self) -> int:
        return int(
            self.coordinator.config_entry.options.get(
                CONF_FIRST_HOURS, DEFAULT_FIRST_HOURS
            )
        )

    def _day(self) -> date:
        return dt_util.now().date() + timedelta(days=self.entity_description.day_offset)

    def _rows(self):
        data: SphData = self.coordinator.data
        return cancellations_on(data.my_substitutions(), self._day())

    @property
    def is_on(self) -> bool:
        """Return True if a relevant lesson is cancelled."""
        rows = self._rows()
        if self.entity_description.first_hours_only:
            return first_hours_cancelled(rows, self._first_hours)
        return bool(rows)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the cancelled lessons of the day."""
        attrs: dict[str, Any] = {
            "date": self._day().isoformat(),
            "stale": self.coordinator.data.stale,
            "entries": [
                {**s.as_dict(), "subject_full": full_subject(s.subject_old or s.subject)}
                for s in self._rows()
            ][:25],
        }
        if self.entity_description.first_hours_only:
            attrs["first_hours"] = self._first_hours
        return attrs
