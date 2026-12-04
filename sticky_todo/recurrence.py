"""Next due time for a daily or weekly task."""

from __future__ import annotations

from datetime import datetime, timedelta

from sticky_todo.formatting import format_due_key, parse_due

RECURRENCES = ("daily", "weekly")


def normalize_recurrence(value: object) -> str | None:
    text = str(value or "").strip().lower()
    if text in RECURRENCES:
        return text
    return None


def advance_due(due: str | None, recurrence: str, now: datetime) -> str:
    """The following occurrence, strictly after ``now``.

    The clock time of the current due date is kept. A task completed early
    moves one interval past its current due date. An overdue task skips
    forward until the next slot is still ahead.
    """
    kind = normalize_recurrence(recurrence)
    if kind is None:
        raise ValueError(recurrence)
    step = timedelta(days=1 if kind == "daily" else 7)
    if due:
        try:
            base = parse_due(due)
        except ValueError:
            base = now.replace(second=0, microsecond=0)
    else:
        base = now.replace(second=0, microsecond=0)
    nxt = base + step
    guard = 0
    while nxt <= now and guard < 4000:
        nxt += step
        guard += 1
    return format_due_key(nxt)
