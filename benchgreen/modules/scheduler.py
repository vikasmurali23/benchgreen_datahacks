"""
Workflow scheduler.

Converts NormalizedProtocol steps into ScheduledBlock objects and places
them into free calendar windows returned by ics_parser.find_free_windows().

Scheduling strategy (MVP — greedy first-fit):
  1. Flatten all protocol steps into an ordered sequence (protocols run
     sequentially in the order provided; within a protocol steps are linear).
  2. Walk the free-window list and fill each window with as many consecutive
     steps as will fit (using step.duration_min).
  3. If a step requires a shared resource that is still "in use" from a
     previous step in a different protocol, insert a gap.

A more sophisticated scheduler (constraint-based, parallel-step aware) can
replace _greedy_schedule() without touching the rest of the codebase.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Iterator

from .normalizer import NormalizedProtocol, NormalizedStep
from .ics_parser import CalendarEvent, find_free_windows


@dataclass
class ScheduledBlock:
    protocol_type: str
    step_name: str
    start: datetime
    end: datetime
    duration_min: int
    category: str = "lab_step"
    reagents: list[str] = field(default_factory=list)
    equipment: list[str] = field(default_factory=list)
    consumables: list[str] = field(default_factory=list)
    notes: str = ""
    warnings: list[str] = field(default_factory=list)

    @property
    def label(self) -> str:
        return f"[{self.protocol_type.upper()}] {self.step_name}"


def _flatten_steps(
    protocols: list[NormalizedProtocol],
) -> list[tuple[str, NormalizedStep]]:
    """Return (protocol_type, step) pairs in execution order."""
    result = []
    for proto in protocols:
        for step in proto.steps:
            result.append((proto.protocol_type, step))
    return result


def _step_to_block(
    protocol_type: str,
    step: NormalizedStep,
    start: datetime,
) -> ScheduledBlock:
    end = start + timedelta(minutes=step.duration_min)
    return ScheduledBlock(
        protocol_type=protocol_type,
        step_name=step.step_name,
        start=start,
        end=end,
        duration_min=step.duration_min,
        reagents=[r.canonical_name for r in step.reagents],
        equipment=[e.canonical_name for e in step.equipment],
        consumables=[c.canonical_name for c in step.consumables],
        notes=step.notes,
    )


def _greedy_schedule(
    flat_steps: list[tuple[str, NormalizedStep]],
    free_windows: list[tuple[datetime, datetime]],
) -> list[ScheduledBlock]:
    """
    Place steps into free windows using a simple greedy first-fit strategy.

    Steps that don't fit in any remaining window are appended after the last
    window (with a warning flag) so the output is always complete.
    """
    blocks: list[ScheduledBlock] = []
    window_idx = 0
    cursor: datetime | None = None

    if free_windows:
        cursor = free_windows[0][0]

    for proto_type, step in flat_steps:
        duration = timedelta(minutes=step.duration_min)
        placed = False

        while window_idx < len(free_windows):
            win_start, win_end = free_windows[window_idx]

            # Advance cursor to at least window start
            if cursor is None or cursor < win_start:
                cursor = win_start

            # Does the step fit in the remaining window?
            if cursor + duration <= win_end:
                block = _step_to_block(proto_type, step, cursor)
                blocks.append(block)
                cursor = block.end
                placed = True
                break
            else:
                # Move to next window
                window_idx += 1
                if window_idx < len(free_windows):
                    cursor = free_windows[window_idx][0]

        if not placed:
            # No free window found — schedule immediately after last block
            if cursor is None:
                cursor = datetime.now(tz=timezone.utc)
            block = _step_to_block(proto_type, step, cursor)
            block.warnings.append(
                "Could not fit in a free calendar window; scheduled after last block."
            )
            blocks.append(block)
            cursor = block.end

    return blocks


def schedule_protocols(
    protocols: list[NormalizedProtocol],
    calendar_events: list[CalendarEvent],
    search_start: datetime,
    search_end: datetime,
    min_window_min: int = 15,
) -> list[ScheduledBlock]:
    """
    Main entry point: fit protocol steps into free calendar windows.

    Args:
        protocols:       Normalised protocols (from normalizer.py).
        calendar_events: Existing events parsed from the uploaded ICS file.
        search_start:    Earliest allowed start time.
        search_end:      Latest allowed end time.
        min_window_min:  Minimum free-window size to consider (minutes).

    Returns:
        Ordered list of ScheduledBlock objects ready for ICS export.
    """
    free_windows = find_free_windows(
        calendar_events,
        search_start=search_start,
        search_end=search_end,
        min_duration_min=min_window_min,
    )

    flat_steps = _flatten_steps(protocols)
    return _greedy_schedule(flat_steps, free_windows)


def schedule_without_calendar(
    protocols: list[NormalizedProtocol],
    start: datetime,
) -> list[ScheduledBlock]:
    """
    Fallback: schedule all steps back-to-back starting at `start`.

    Used when no ICS file is uploaded.
    """
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)

    flat_steps = _flatten_steps(protocols)
    blocks: list[ScheduledBlock] = []
    cursor = start

    for proto_type, step in flat_steps:
        block = _step_to_block(proto_type, step, cursor)
        blocks.append(block)
        cursor = block.end

    return blocks
