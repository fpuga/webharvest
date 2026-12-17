"""Dates as webharvest reads them from a page and writes them: ISO 8601 (ticket 04).

A page declares either a date or a date-time with its offset: ``read_date``
gives a ``date`` or an aware ``datetime``, and ``iso_8601`` is the one rule
that writes both, as ``timestamp`` writes webharvest's own moments.
"""

import re
from datetime import UTC, date, datetime, time, timedelta, timezone


MONTHS = (
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
)
MONTH_NUMBERS = {
    name: number
    for number, month in enumerate(MONTHS, start=1)
    for name in (month, month[:3])
} | {"sept": 9}
"""An English month, by its name or its abbreviation: never the locale's."""
WEEKDAYS = frozenset(
    name
    for day in (
        "monday",
        "tuesday",
        "wednesday",
        "thursday",
        "friday",
        "saturday",
        "sunday",
    )
    for name in (day, day[:3])
)
UTC_ZONES = frozenset({"gmt", "ut", "utc", "z"})
WORD_DATE = re.compile(
    r"""
    (?:(?P<weekday>[a-z]+)\.?,?\s+)?
    (?:
        (?P<day>\d{1,2})(?:st|nd|rd|th)?\s+(?P<month>[a-z]+)\.?
      | (?P<month_first>[a-z]+)\.?\s+(?P<day_second>\d{1,2})(?:st|nd|rd|th)?
    )
    ,?\s+(?P<year>\d{4})
    (?:\s+(?P<hour>\d{2}):(?P<minute>\d{2})(?::(?P<second>\d{2}))?
       (?:\s+(?P<zone>[a-z]+|[+-]\d{4}))?)?
    """,
    re.IGNORECASE | re.VERBOSE,
)
"""A date with the month as an English word and a 4-digit year, in either order.

With an optional weekday, and the time and zone of RFC 2822 (``Wed, 10 Dec
2025 10:00:00 GMT``). Never ``03/04/2025``, whose order is the locale's.
"""
END_OF_DAY = re.compile(r"[Tt ]24(?::?00){0,2}(?:[.,]0+)?\Z")
"""A time of ``24:00`` at the end of an ISO 8601 date-time: the end of its date."""
MINUTE = timedelta(minutes=1)


def read_date(text: str) -> date | datetime | None:
    """``text`` as the date or date-time it declares, or ``None`` when it is neither.

    A date-time is kept only with its offset, as an aware ``datetime``; without
    one, its zone is unknown and only its date counts.
    """
    text = text.strip()
    return _iso(text) or _words(text)


def iso_8601(value: date | datetime) -> str:
    """``value`` in ISO 8601: ``YYYY-MM-DD``, or a date-time to the second.

    A date-time keeps its offset, written ``±HH:MM`` and ``Z`` for UTC; an
    offset that is not whole minutes cannot be written so, and the moment is
    written in UTC, as is a naive one, taken as local time (``astimezone``).
    """
    if not isinstance(value, datetime):
        return value.isoformat()
    offset = value.utcoffset()
    moment = value.astimezone(UTC) if offset is None or offset % MINUTE else value
    written = moment.replace(microsecond=0).isoformat()
    return (
        written.removesuffix("+00:00") + "Z"
        if moment.utcoffset() == timedelta(0)
        else written
    )


def timestamp(moment: datetime) -> str:
    """``moment`` in UTC, ISO 8601 to the second: ``2026-12-16T09:30:00Z``."""
    return iso_8601(moment.astimezone(UTC))


def _iso(text: str) -> date | datetime | None:
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return None
    if moment.tzinfo is not None:
        return moment
    # The date written: Python reads 24:00 as 00:00 of the next day.
    day = moment.date()
    return day - timedelta(days=1) if END_OF_DAY.search(text) else day


def _words(text: str) -> date | datetime | None:
    match = WORD_DATE.fullmatch(text)
    if match is None:
        return None
    weekday = match["weekday"]
    month = MONTH_NUMBERS.get((match["month"] or match["month_first"]).lower())
    if (weekday and weekday.lower() not in WEEKDAYS) or month is None:
        return None
    try:
        day = date(int(match["year"]), month, int(match["day"] or match["day_second"]))
        zone = _zone(match["zone"])
        if match["hour"] is None or zone is None:
            return day
        return datetime.combine(
            day,
            time(int(match["hour"]), int(match["minute"]), int(match["second"] or 0)),
            tzinfo=zone,
        )
    except ValueError:
        return None


def _zone(text: str | None) -> timezone | None:
    """An RFC 2822 zone whose offset is known: UTC or ``±HHMM``.

    ``-0000``, a missing zone and the other names leave the offset unknown.
    """
    if text is None or text == "-0000":
        return None
    if text.lower() in UTC_ZONES:
        return UTC
    if not text[1:].isdigit():
        return None
    sign = -1 if text[0] == "-" else 1
    return timezone(sign * timedelta(hours=int(text[1:3]), minutes=int(text[3:5])))
