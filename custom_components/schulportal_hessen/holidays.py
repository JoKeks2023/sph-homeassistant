"""School-free days in Hessen (no Home Assistant dependencies).

The portal has no reliable marker for holidays, so the published dates are
shipped with the integration; no request is made at runtime.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

# First and last day, both inclusive. Source: Hessisches Kultusministerium,
# https://kultus.hessen.de/schulsystem/ferien/ferientermine
# (published up to school year 2029/30; extend when new dates are published).
SCHOOL_HOLIDAYS: tuple[tuple[str, date, date], ...] = (
    ("Herbstferien", date(2026, 10, 5), date(2026, 10, 17)),
    ("Weihnachtsferien", date(2026, 12, 23), date(2027, 1, 12)),
    ("Osterferien", date(2027, 3, 22), date(2027, 4, 2)),
    ("Sommerferien", date(2027, 6, 28), date(2027, 8, 6)),
    ("Herbstferien", date(2027, 10, 4), date(2027, 10, 16)),
    ("Weihnachtsferien", date(2027, 12, 23), date(2028, 1, 11)),
    ("Osterferien", date(2028, 4, 3), date(2028, 4, 14)),
    ("Sommerferien", date(2028, 7, 3), date(2028, 8, 11)),
    ("Herbstferien", date(2028, 10, 9), date(2028, 10, 20)),
    ("Weihnachtsferien", date(2028, 12, 27), date(2029, 1, 12)),
    ("Osterferien", date(2029, 3, 29), date(2029, 4, 13)),
    ("Sommerferien", date(2029, 7, 16), date(2029, 8, 24)),
    ("Herbstferien", date(2029, 10, 15), date(2029, 10, 26)),
    ("Weihnachtsferien", date(2029, 12, 24), date(2030, 1, 11)),
    ("Osterferien", date(2030, 4, 8), date(2030, 4, 22)),
    ("Sommerferien", date(2030, 7, 22), date(2030, 8, 30)),
)
KNOWN_UNTIL = SCHOOL_HOLIDAYS[-1][2]

EXTRA_DAY_NAME = "Beweglicher Ferientag"
_MAX_RANGE = timedelta(days=60)
_DATE = r"(\d{1,2})\.(\d{1,2})\.(\d{4})"
_ENTRY_RE = re.compile(rf"{_DATE}(?:\s*(?:-|–|bis)\s*{_DATE})?")


def _easter(year: int) -> date:
    """Easter Sunday (anonymous Gregorian algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    e = (32 + 2 * (b % 4) + 2 * (c // 4) - d - c % 4) % 7
    f = d + e - 7 * ((a + 11 * d + 22 * e) // 451) + 114
    return date(year, f // 31, f % 31 + 1)


def public_holidays(year: int) -> dict[date, str]:
    """Public holidays in Hessen."""
    easter = _easter(year)
    return {
        date(year, 1, 1): "Neujahr",
        easter - timedelta(days=2): "Karfreitag",
        easter + timedelta(days=1): "Ostermontag",
        date(year, 5, 1): "Tag der Arbeit",
        easter + timedelta(days=39): "Christi Himmelfahrt",
        easter + timedelta(days=50): "Pfingstmontag",
        easter + timedelta(days=60): "Fronleichnam",
        date(year, 10, 3): "Tag der Deutschen Einheit",
        date(year, 12, 25): "1. Weihnachtstag",
        date(year, 12, 26): "2. Weihnachtstag",
    }


def _days(first: date, last: date) -> list[date]:
    return [first + timedelta(days=n) for n in range((last - first).days + 1)]


def parse_extra_days(text: str) -> list[date]:
    """Parse "08.02.2027, 07.05.2027 - 10.05.2027". Raises ValueError if invalid."""
    result: list[date] = []
    for part in re.split(r"[,;\n]", text):
        if not (part := part.strip()):
            continue
        match = _ENTRY_RE.fullmatch(part)
        if match is None:
            raise ValueError(f"not a date: {part}")
        d1, m1, y1, d2, m2, y2 = match.groups()
        first = date(int(y1), int(m1), int(d1))
        last = date(int(y2), int(m2), int(d2)) if y2 else first
        if not timedelta(0) <= last - first <= _MAX_RANGE:
            raise ValueError(f"invalid range: {part}")
        result.extend(_days(first, last))
    return result


def build_free_days(extra: str = "") -> dict[date, str]:
    """All known school-free days with their name (weekends are not special)."""
    free = dict.fromkeys(parse_extra_days(extra), EXTRA_DAY_NAME)
    # Public holidays do not depend on published dates, so go beyond KNOWN_UNTIL.
    for year in range(SCHOOL_HOLIDAYS[0][1].year, KNOWN_UNTIL.year + 11):
        free |= public_holidays(year)
    for name, first, last in SCHOOL_HOLIDAYS:
        free |= dict.fromkeys(_days(first, last), name)
    return free
