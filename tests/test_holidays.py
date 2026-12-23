"""Tests for school-free days and their effect on the timetable."""

import importlib
from datetime import date, datetime, time, timedelta, timezone

import pytest
import test_parsers  # noqa: F401 - registers the "sph" stub package

holidays = importlib.import_module("sph.holidays")
timetable = importlib.import_module("sph.timetable")
Lesson = importlib.import_module("sph.parsers").Lesson

TZ = timezone(timedelta(hours=1))
FREE = holidays.build_free_days()
# One lesson Monday to Friday
PLAN = [Lesson(wd, "1", time(8, 0), time(8, 45), "M", "ABC", "R1", "") for wd in range(5)]


def test_school_holidays_are_ordered_and_plausible():
    previous = date.min
    for name, first, last in holidays.SCHOOL_HOLIDAYS:
        assert previous < first < last, name
        previous = last


def test_boundaries_christmas_2026():
    assert date(2026, 12, 22) not in FREE
    assert FREE[date(2026, 12, 23)] == FREE[date(2027, 1, 12)] == "Weihnachtsferien"
    assert date(2027, 1, 13) not in FREE


def test_public_holidays_2027():
    days = {name: day for day, name in holidays.public_holidays(2027).items()}
    assert days["Karfreitag"] == date(2027, 3, 26)
    assert days["Ostermontag"] == date(2027, 3, 29)
    assert days["Christi Himmelfahrt"] == date(2027, 5, 6)
    assert days["Pfingstmontag"] == date(2027, 5, 17)
    assert days["Fronleichnam"] == date(2027, 5, 27)


def test_extra_days():
    assert holidays.parse_extra_days("") == []
    assert holidays.parse_extra_days("8.2.2027, 07.05.2027 - 09.05.2027;") == [
        date(2027, 2, 8), date(2027, 5, 7), date(2027, 5, 8), date(2027, 5, 9),
    ]
    assert date(2027, 2, 8) in holidays.build_free_days("08.02.2027")


@pytest.mark.parametrize(
    "text", ["foo", "31.02.2027", "2027-02-08", "10.05.2027 - 07.05.2027", "01.01.2027 - 01.01.2028"]
)
def test_invalid_extra_days(text):
    with pytest.raises(ValueError):
        holidays.parse_extra_days(text)


def test_timetable_skips_holidays():
    # Last school day, after the lesson: everything points past the holidays.
    now = datetime(2026, 12, 22, 12, 0, tzinfo=TZ)
    back = datetime(2027, 1, 13, 8, 0, tzinfo=TZ)
    assert timetable.next_lesson(PLAN, now, TZ, FREE)[1] == back
    assert timetable.next_lesson_skipping_cancelled(PLAN, now, TZ, (), FREE)[0][1] == back
    assert timetable.next_school_start(PLAN, now, TZ, (), FREE)[1] == back
    assert timetable.relevant_day_summary(PLAN, now, TZ, (), FREE).day == back.date()
    assert not list(
        timetable.lessons_between(PLAN, now, now + timedelta(days=20), TZ, FREE)
    )


def test_week_in_holidays():
    now = datetime(2026, 12, 21, 7, 0, tzinfo=TZ)  # Monday; holidays from Wednesday
    assert timetable.week_summary(PLAN, now, TZ, (), FREE).remaining_days == 2
    _, plan = timetable.week_plan(PLAN, now, TZ, (), FREE)
    assert [e["date"] for e in plan] == ["2026-12-21", "2026-12-22"]
    week = timetable.week_summary(PLAN, now + timedelta(days=2), TZ, (), FREE)
    assert (week.remaining_days, week.today_is_school_day) == (0, False)
    assert week.next_school_day == date(2027, 1, 13)


def test_no_prediction_early_in_summer():
    now = datetime(2027, 6, 28, 7, 0, tzinfo=TZ)
    assert timetable.next_lesson(PLAN, now, TZ, FREE) is None
