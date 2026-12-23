"""Holidays in entities and options."""

from __future__ import annotations

from datetime import UTC, datetime

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .conftest import FakePortal
from .test_integration import eid, setup


async def test_holiday_entities(
    hass: HomeAssistant, entry: MockConfigEntry, portal: FakePortal, freezer
) -> None:
    # Tuesday noon local time (US/Pacific), the last day before the holidays.
    freezer.move_to(datetime(2026, 12, 22, 20, 0, tzinfo=UTC))
    await setup(hass, entry)

    assert hass.states.get(eid(hass, entry, "binary_sensor", "holiday_today")).state == "off"
    tomorrow = hass.states.get(eid(hass, entry, "binary_sensor", "holiday_tomorrow"))
    assert tomorrow.state == "on"
    assert tomorrow.attributes["reason"] == "Weihnachtsferien"
    # Only lesson: Mondays 08:00. First Monday after the holidays is Jan 18.
    start = hass.states.get(eid(hass, entry, "sensor", "school_start"))
    assert start.state == "2027-01-18T16:00:00+00:00"
    week = hass.states.get(eid(hass, entry, "sensor", "school_week"))
    assert [d["date"] for d in week.attributes["free_days"]] == [
        "2026-12-23", "2026-12-24", "2026-12-25",
    ]
    calendar = eid(hass, entry, "calendar", "timetable")
    result = await hass.services.async_call(
        "calendar",
        "get_events",
        {
            "entity_id": calendar,
            "start_date_time": "2026-12-22T00:00:00-08:00",
            "end_date_time": "2027-01-19T00:00:00-08:00",
        },
        blocking=True,
        return_response=True,
    )
    assert [e["start"][:10] for e in result[calendar]["events"]] == ["2027-01-18"]


async def test_extra_free_days_option(
    hass: HomeAssistant, entry: MockConfigEntry, portal: FakePortal, freezer
) -> None:
    freezer.move_to(datetime(2027, 2, 5, 20, 0, tzinfo=UTC))  # Friday
    await setup(hass, entry)
    start = eid(hass, entry, "sensor", "school_start")
    assert hass.states.get(start).state.startswith("2027-02-08")

    flow = hass.config_entries.options
    result = await flow.async_init(entry.entry_id)
    result = await flow.async_configure(
        result["flow_id"], {"first_hours": 2, "extra_free_days": "32.02.2027"}
    )
    assert result["errors"] == {"extra_free_days": "invalid_dates"}
    result = await flow.async_configure(
        result["flow_id"], {"first_hours": 2, "extra_free_days": "08.02.2027"}
    )
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()
    assert hass.states.get(start).state.startswith("2027-02-15")

    # Clearing the field removes the days again.
    result = await flow.async_init(entry.entry_id)
    await flow.async_configure(result["flow_id"], {"first_hours": 2})
    await hass.async_block_till_done()
    assert hass.states.get(start).state.startswith("2027-02-08")
