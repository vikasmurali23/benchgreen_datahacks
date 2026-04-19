"""
ICS schedule exporter.

Converts a list of ScheduledBlock objects (from scheduler.py) into a valid
.ics calendar file that can be downloaded and imported into any calendar app.

Uses the `icalendar` library.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from icalendar import Calendar, Event, vText

from .scheduler import ScheduledBlock


def build_ics(blocks: list[ScheduledBlock], calendar_name: str = "BenchGreen Schedule") -> bytes:
    """
    Serialise a list of ScheduledBlock objects to ICS bytes.

    Args:
        blocks:        Scheduled protocol blocks from schedule_protocols().
        calendar_name: PRODID / X-WR-CALNAME for the output calendar.

    Returns:
        UTF-8 encoded ICS file content as bytes.
    """
    cal = Calendar()
    cal.add("prodid", f"-//BenchGreen Orchestrator//{calendar_name}//EN")
    cal.add("version", "2.0")
    cal.add("x-wr-calname", calendar_name)
    cal.add("x-wr-timezone", "UTC")

    for block in blocks:
        event = Event()
        event.add("uid", str(uuid.uuid4()))
        event.add("summary", f"[{block.protocol_type.upper()}] {block.step_name}")
        event.add("dtstart", _ensure_utc(block.start))
        event.add("dtend", _ensure_utc(block.end))
        event.add("description", _build_description(block))
        event.add("categories", [block.protocol_type, block.category])
        cal.add_component(event)

    return cal.to_ical()


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _build_description(block: ScheduledBlock) -> str:
    lines = [
        f"Protocol: {block.protocol_type}",
        f"Step: {block.step_name}",
        f"Duration: {block.duration_min} min",
    ]
    if block.reagents:
        lines.append(f"Reagents: {', '.join(block.reagents)}")
    if block.equipment:
        lines.append(f"Equipment: {', '.join(block.equipment)}")
    if block.consumables:
        lines.append(f"Consumables: {', '.join(block.consumables)}")
    if block.notes:
        lines.append(f"Notes: {block.notes}")
    if block.warnings:
        lines.append(f"⚠ Warnings: {'; '.join(block.warnings)}")
    return "\n".join(lines)
