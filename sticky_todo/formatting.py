"""Display helpers that do not depend on GTK."""

from __future__ import annotations

from datetime import datetime, timedelta

DUE_FORMAT = "%Y-%m-%dT%H:%M"


def clean_text(value: object, limit: int) -> str:
    text = str(value if value is not None else "")
    text = text.replace("\r\n", " ").replace("\n", " ").replace("\r", " ").strip()
    if len(text) > limit:
        text = text[:limit].rstrip()
    return text


def short_text(text: str, limit: int = 18) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


def format_due_key(due: datetime) -> str:
    return due.strftime(DUE_FORMAT)


def parse_due(value: str) -> datetime:
    return datetime.strptime(value, DUE_FORMAT)


def at_time(day: datetime, hour: int, minute: int) -> datetime:
    return day.replace(hour=hour, minute=minute, second=0, microsecond=0)


def today_evening(now: datetime) -> datetime:
    return at_time(now, 18, 0)


def tomorrow_evening(now: datetime) -> datetime:
    return at_time(now + timedelta(days=1), 18, 0)


def next_monday(now: datetime) -> datetime:
    """The coming Monday at 09:00. If today is Monday, jump a week."""
    days = (7 - now.weekday()) % 7
    if days == 0:
        days = 7
    return at_time(now + timedelta(days=days), 9, 0)


def format_due(due: datetime, now: datetime) -> str:
    from sticky_todo.i18n import t

    day = due.date()
    today = now.date()
    if day == today:
        prefix = t("day_today")
    elif day == today + timedelta(days=1):
        prefix = t("day_tomorrow")
    elif day == today - timedelta(days=1):
        prefix = t("day_yesterday")
    elif day.year == today.year:
        prefix = t("day_md", month=day.month, day=day.day)
    else:
        prefix = t("day_ymd", year=day.year, month=day.month, day=day.day)
    return f"{prefix} {due.strftime('%H:%M')}"


def minute_floor(moment: datetime) -> datetime:
    return moment.replace(second=0, microsecond=0)
