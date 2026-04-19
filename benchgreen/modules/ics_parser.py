"""
ICS calendar parser.

Reads an uploaded .ics file and extracts existing calendar events so the
scheduler can find free windows to insert protocol blocks.

Uses the `icalendar` library (pip install icalendar).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, date, timedelta, timezone
from typing import IO

from icalendar import Calendar


@dataclass
class CalendarEvent:
    uid: str
    summary: str
    start: datetime
    end: datetime
    all_day: bool = False


def _to_datetime(value: date | datetime) -> datetime:
    """Coerce a date or datetime to a timezone-aware datetime (UTC)."""
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value
    # Plain date → treat as midnight UTC
    return datetime(value.year, value.month, value.day, tzinfo=timezone.utc)


def parse_ics(file_obj: IO[bytes] | str) -> list[CalendarEvent]:
    """
    Parse an ICS file and return a list of CalendarEvent objects.

    Args:
        file_obj: A file-like object (bytes) or a string path to an .ics file.

    Returns:
        Sorted list of CalendarEvent ordered by start time.
    """
    if isinstance(file_obj, str):
        with open(file_obj, "rb") as fh:
            cal = Calendar.from_ical(fh.read())
    else:
        cal = Calendar.from_ical(file_obj.read())

    events: list[CalendarEvent] = []

    for component in cal.walk():
        if component.name != "VEVENT":
            continue

        raw_start = component.get("DTSTART")
        raw_end = component.get("DTEND")

        if raw_start is None:
            continue

        start_val = raw_start.dt
        end_val = raw_end.dt if raw_end else (
            start_val + timedelta(hours=1)
        )

        all_day = isinstance(start_val, date) and not isinstance(start_val, datetime)

        events.append(CalendarEvent(
            uid=str(component.get("UID", "")),
            summary=str(component.get("SUMMARY", "Busy")),
            start=_to_datetime(start_val),
            end=_to_datetime(end_val),
            all_day=all_day,
        ))

    events.sort(key=lambda e: e.start)
    return events


def find_free_windows(
    events: list[CalendarEvent],
    search_start: datetime,
    search_end: datetime,
    min_duration_min: int = 30,
) -> list[tuple[datetime, datetime]]:
    """
    Return free time windows between existing calendar events.

    Args:
        events:           Sorted list of CalendarEvent (from parse_ics).
        search_start:     Earliest time to consider for scheduling.
        search_end:       Latest time to consider for scheduling.
        min_duration_min: Minimum window length in minutes to include.

    Returns:
        List of (window_start, window_end) tuples for free slots.
    """
    if search_start.tzinfo is None:
        search_start = search_start.replace(tzinfo=timezone.utc)
    if search_end.tzinfo is None:
        search_end = search_end.replace(tzinfo=timezone.utc)

    # Clip and sort busy intervals
    busy: list[tuple[datetime, datetime]] = []
    for ev in events:
        s = max(ev.start, search_start)
        e = min(ev.end, search_end)
        if s < e:
            busy.append((s, e))
    busy.sort()

    # Merge overlapping busy blocks
    merged: list[tuple[datetime, datetime]] = []
    for s, e in busy:
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))

    # Enumerate gaps
    free: list[tuple[datetime, datetime]] = []
    cursor = search_start
    for s, e in merged:
        if cursor < s:
            gap_min = (s - cursor).total_seconds() / 60
            if gap_min >= min_duration_min:
                free.append((cursor, s))
        cursor = max(cursor, e)

    if cursor < search_end:
        gap_min = (search_end - cursor).total_seconds() / 60
        if gap_min >= min_duration_min:
            free.append((cursor, search_end))

    return free
