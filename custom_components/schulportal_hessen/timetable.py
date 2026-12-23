"""Timetable helpers (no Home Assistant dependencies)."""

from __future__ import annotations

from collections.abc import Container, Iterable, Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo

from .cancellations import is_cancellation, parse_periods
from .parsers import Lesson, Substitution

# Long enough to look past the Christmas holidays, short enough not to predict
# the next school year's lessons from the old plan during most of the summer.
LOOKAHEAD_DAYS = 28


def lesson_window(lesson: Lesson, day: date, tz: tzinfo) -> tuple[datetime, datetime]:
    """Return start/end datetimes of a lesson on a given day."""
    return (
        datetime.combine(day, lesson.start, tzinfo=tz),
        datetime.combine(day, lesson.end, tzinfo=tz),
    )


def lessons_between(
    lessons: list[Lesson],
    start: datetime,
    end: datetime,
    tz: tzinfo,
    no_school: Container[date] = (),
) -> Iterator[tuple[Lesson, datetime, datetime]]:
    """Yield lessons overlapping [start, end) by expanding the weekly plan.

    Days in ``no_school`` (holidays) have no lessons.
    """
    day = start.astimezone(tz).date()
    last_day = end.astimezone(tz).date()
    while day <= last_day:
        for lesson in lessons:
            if lesson.weekday != day.weekday() or day in no_school:
                continue
            lesson_start, lesson_end = lesson_window(lesson, day, tz)
            if lesson_end > start and lesson_start < end:
                yield lesson, lesson_start, lesson_end
        day += timedelta(days=1)


def next_lesson(
    lessons: list[Lesson], now: datetime, tz: tzinfo, no_school: Container[date] = ()
) -> tuple[Lesson, datetime, datetime] | None:
    """Return the current or next lesson within ``LOOKAHEAD_DAYS``."""
    end = now + timedelta(days=LOOKAHEAD_DAYS)
    found = list(lessons_between(lessons, now, end, tz, no_school))
    found = [item for item in found if item[2] > now]
    return min(found, key=lambda item: item[1]) if found else None


def matching_substitution(
    lesson: Lesson, day: date, rows: Iterable[Substitution]
) -> Substitution | None:
    """Return the substitution row that concerns this lesson on ``day``, if any.

    The substitution plan is per class while the timetable is personal, so a
    row only counts if its period matches the lesson's first period AND, when
    the row names a subject (old or new), that subject equals the lesson's.
    Anything uncertain counts as "no match" so a real lesson is never altered.
    Only the first period of double lessons is checked. A cancellation wins
    over other kinds if several rows match.
    """
    if not lesson.period.isdigit():
        return None
    number = int(lesson.period)
    own = lesson.subject.strip().casefold()
    matches: list[Substitution] = []
    for row in rows:
        if row.day != day or number not in parse_periods(row.lesson):
            continue
        named = {x.strip().casefold() for x in (row.subject_old, row.subject) if x.strip()}
        if named and own not in named:
            continue
        matches.append(row)
    if not matches:
        return None
    return next((m for m in matches if is_cancellation(m)), matches[0])


def is_lesson_cancelled(
    lesson: Lesson, day: date, cancellations: Iterable[Substitution]
) -> bool:
    """True if a cancellation row covers this lesson on ``day``."""
    row = matching_substitution(lesson, day, cancellations)
    return row is not None and is_cancellation(row)


def upcoming_lessons(
    lessons: list[Lesson],
    now: datetime,
    tz: tzinfo,
    cancellations: Iterable[Substitution] = (),
    no_school: Container[date] = (),
    days: int = LOOKAHEAD_DAYS,
) -> list[tuple[Lesson, datetime, datetime, bool]]:
    """Lessons that have not ended yet, ordered by start, with a cancelled flag."""
    cancellations = list(cancellations)
    result = [
        (lesson, start, end, is_lesson_cancelled(lesson, start.date(), cancellations))
        for lesson, start, end in lessons_between(
            lessons, now, now + timedelta(days=days), tz, no_school
        )
        if end > now
    ]
    return sorted(result, key=lambda item: item[1])


def next_lesson_skipping_cancelled(
    lessons: list[Lesson],
    now: datetime,
    tz: tzinfo,
    cancellations: Iterable[Substitution] = (),
    no_school: Container[date] = (),
) -> tuple[tuple[Lesson, datetime, datetime] | None, list[tuple[Lesson, datetime]]]:
    """Return (next lesson that takes place, cancelled lessons skipped on the way)."""
    skipped: list[tuple[Lesson, datetime]] = []
    for lesson, start, end, cancelled in upcoming_lessons(
        lessons, now, tz, cancellations, no_school
    ):
        if cancelled:
            skipped.append((lesson, start))
            continue
        return (lesson, start, end), skipped
    return None, skipped


def next_school_start(
    lessons: list[Lesson],
    now: datetime,
    tz: tzinfo,
    cancellations: Iterable[Substitution] = (),
    no_school: Container[date] = (),
) -> tuple[Lesson, datetime] | None:
    """Start of the first lesson that takes place on the next day that has one.

    Only days whose first non-cancelled lesson starts after ``now`` count, so
    after today's first lesson began this points to the next school day.
    """
    first_per_day: dict[date, tuple[Lesson, datetime]] = {}
    for lesson, start, _end, cancelled in upcoming_lessons(
        lessons, now, tz, cancellations, no_school
    ):
        if cancelled:
            continue
        day = start.date()
        if day not in first_per_day or start < first_per_day[day][1]:
            first_per_day[day] = (lesson, start)
    later = [item for item in first_per_day.values() if item[1] > now]
    return min(later, key=lambda item: item[1]) if later else None


FREE_PERIOD_MIN_GAP = timedelta(minutes=30)


@dataclass(frozen=True)
class DaySummary:
    """Computed overview of one school day."""

    day: date
    total: int
    cancelled: int
    substitutions: int
    first: tuple[Lesson, datetime] | None
    last: tuple[Lesson, datetime] | None
    free_periods: tuple[tuple[datetime, datetime], ...]


def day_summary(
    lessons: list[Lesson],
    day: date,
    tz: tzinfo,
    rows: Iterable[Substitution] = (),
    no_school: Container[date] = (),
) -> DaySummary | None:
    """Summarise ``day`` from the timetable and the class's substitution rows.

    First/last and free periods only consider lessons that take place. A free
    period is a gap longer than ``FREE_PERIOD_MIN_GAP`` between two lessons
    that take place (normal breaks are shorter); this is a heuristic.
    Returns None if there is no lesson on that day (weekday or holiday).
    """
    if day in no_school:
        return None
    rows = [r for r in rows if r.day == day]
    planned = sorted(
        (item for item in lessons if item.weekday == day.weekday()),
        key=lambda item: item.start,
    )
    if not planned:
        return None
    cancelled = 0
    changed = 0
    held: list[tuple[Lesson, datetime, datetime]] = []
    for lesson in planned:
        start, end = lesson_window(lesson, day, tz)
        row = matching_substitution(lesson, day, rows)
        if row is not None and is_cancellation(row):
            cancelled += 1
            continue
        if row is not None:
            changed += 1
        held.append((lesson, start, end))
    gaps = tuple(
        (a[2], b[1])
        for a, b in zip(held, held[1:], strict=False)
        if b[1] - a[2] > FREE_PERIOD_MIN_GAP
    )
    return DaySummary(
        day=day,
        total=len(planned),
        cancelled=cancelled,
        substitutions=changed,
        first=(held[0][0], held[0][1]) if held else None,
        last=(held[-1][0], held[-1][2]) if held else None,
        free_periods=gaps,
    )


def relevant_day_summary(
    lessons: list[Lesson],
    now: datetime,
    tz: tzinfo,
    rows: Iterable[Substitution] = (),
    no_school: Container[date] = (),
) -> DaySummary | None:
    """Today's summary while today still has a lesson to come, else the next school day."""
    rows = list(rows)
    day = now.astimezone(tz).date()
    for offset in range(LOOKAHEAD_DAYS):
        summary = day_summary(lessons, day + timedelta(days=offset), tz, rows, no_school)
        if summary is None:
            continue
        if summary.last is None:  # whole day cancelled
            if offset == 0:
                return summary
            continue
        if summary.last[1] > now:
            return summary
    return None


@dataclass(frozen=True)
class WeekSummary:
    """School days of the current week, derived from timetable and holidays."""

    calendar_week: int
    remaining_days: int
    next_school_day: date | None
    days_until_next: int | None
    today_is_school_day: bool


def week_summary(
    lessons: list[Lesson],
    now: datetime,
    tz: tzinfo,
    rows: Iterable[Substitution] = (),
    no_school: Container[date] = (),
) -> WeekSummary:
    """Remaining school days this week (Mon-Fri) and the next school day.

    The personal timetable, cancellations and ``no_school`` days count.
    """
    rows = list(rows)
    today = now.astimezone(tz).date()
    monday = today - timedelta(days=today.weekday())
    remaining = 0
    for offset in range(5):
        day = monday + timedelta(days=offset)
        if day < today:
            continue
        summary = day_summary(lessons, day, tz, rows, no_school)
        if summary is None or summary.last is None:
            continue
        if day > today or summary.last[1] > now:
            remaining += 1
    nxt = relevant_day_summary(lessons, now, tz, rows, no_school)
    today_summary = day_summary(lessons, today, tz, rows, no_school)
    return WeekSummary(
        calendar_week=today.isocalendar().week,
        remaining_days=remaining,
        next_school_day=nxt.day if nxt else None,
        days_until_next=(nxt.day - today).days if nxt else None,
        today_is_school_day=bool(today_summary and today_summary.last),
    )


def week_plan(
    lessons: list[Lesson],
    now: datetime,
    tz: tzinfo,
    rows: Iterable[Substitution] = (),
    no_school: Container[date] = (),
) -> tuple[date, list[dict[str, str]]]:
    """Lessons of the school week (Mon-Fri) with substitutions merged in.

    On Saturday/Sunday the following week is returned. ``status`` is "normal",
    "cancelled" or "changed" (a substitution row matches the lesson).
    """
    rows = list(rows)
    today = now.astimezone(tz).date()
    monday = today - timedelta(days=today.weekday())
    if today.weekday() >= 5:
        monday += timedelta(days=7)
    plan: list[dict[str, str]] = []
    for offset in range(5):
        day = monday + timedelta(days=offset)
        if day in no_school:
            continue
        for lesson in sorted(
            (item for item in lessons if item.weekday == day.weekday()),
            key=lambda item: item.start,
        ):
            row = matching_substitution(lesson, day, rows)
            status = "normal"
            if row is not None:
                status = "cancelled" if is_cancellation(row) else "changed"
            entry = {
                "date": day.isoformat(),
                "period": lesson.period,
                "start": lesson.start.strftime("%H:%M"),
                "end": lesson.end.strftime("%H:%M"),
                "subject": lesson.subject,
                "teacher": lesson.teacher,
                "room": lesson.room,
                "status": status,
            }
            if row is not None and status == "changed":
                entry["new_subject"] = row.subject
                entry["new_teacher"] = row.substitute
                entry["new_room"] = row.room
            plan.append(entry)
    return monday, plan
