"""Decide which tasks are due for a desktop notification."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from sticky_todo.formatting import parse_due
from sticky_todo.model import AppData

# (minutes before due, Chinese label)
LEAD_PRESETS: tuple[tuple[int, str], ...] = (
    (0, "准时提醒"),
    (5, "提前 5 分钟"),
    (15, "提前 15 分钟"),
    (30, "提前 30 分钟"),
    (60, "提前 1 小时"),
    (1440, "提前 1 天"),
)

SUMMARY_LIMIT = 5


@dataclass(frozen=True)
class DueReminder:
    list_id: str
    list_name: str
    task_id: str
    title: str
    due: datetime
    due_key: str
    kind: str  # "soon" | "due" | "overdue"


def reminder_kind(due: datetime, now: datetime) -> str:
    if now >= due + timedelta(minutes=1):
        return "overdue"
    if now >= due:
        return "due"
    return "soon"


def collect_reminders(data: AppData, now: datetime, lead_minutes: int) -> list[DueReminder]:
    """Tasks that should notify now and have not already been notified for this due time."""
    lead = max(0, min(int(lead_minutes), 7 * 24 * 60))
    threshold = timedelta(minutes=lead)
    found: list[DueReminder] = []
    for todo in data.lists:
        for task in todo.tasks:
            if task.done or not task.due:
                continue
            if task.reminded_for == task.due:
                continue
            try:
                due = parse_due(task.due)
            except ValueError:
                continue
            if now >= due - threshold:
                found.append(
                    DueReminder(
                        list_id=todo.id,
                        list_name=todo.name,
                        task_id=task.id,
                        title=task.title,
                        due=due,
                        due_key=task.due,
                        kind=reminder_kind(due, now),
                    )
                )
    found.sort(key=lambda item: (item.due, item.list_name, item.title))
    return found


def mark_reminded(data: AppData, task_id: str, due_key: str) -> bool:
    """Remember that this due timestamp was announced.

    If the user changed the due time after the reminder was built, leave the
    new value alone so it can notify later.
    """
    for todo in data.lists:
        for task in todo.tasks:
            if task.id == task_id and task.due == due_key:
                task.reminded_for = due_key
                return True
    return False
