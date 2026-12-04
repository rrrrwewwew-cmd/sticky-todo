"""One-time read of local Evolution / GNOME To Do task files.

The files under ``~/.local/share/evolution/tasks`` are iCalendar data.
Import copies VTODO entries into the sticky note. Nothing is written back,
and nothing keeps watching that folder.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from sticky_todo.formatting import format_due_key
from sticky_todo.model import PRIORITIES, normalize_priority
from sticky_todo.recurrence import normalize_recurrence


@dataclass
class ImportedTask:
    title: str
    notes: str = ""
    due: str | None = None
    priority: str = "none"
    done: bool = False
    recurrence: str | None = None


def evolution_tasks_dir() -> Path:
    base = os.environ.get("XDG_DATA_HOME")
    root = Path(base).expanduser() if base else Path.home() / ".local" / "share"
    return root / "evolution" / "tasks"


def load_evolution_tasks(directory: Path | None = None) -> list[ImportedTask]:
    root = Path(directory) if directory is not None else evolution_tasks_dir()
    if not root.is_dir():
        return []
    found: list[ImportedTask] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if path.suffix.lower() != ".ics" and path.name.lower() != "tasks.ics":
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        found.extend(parse_vtodos(text))
    return found


def parse_vtodos(text: str) -> list[ImportedTask]:
    unfolded = _unfold(text)
    tasks: list[ImportedTask] = []
    current: dict[str, tuple[str, str]] | None = None
    for raw_line in unfolded.split("\n"):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        upper = line.upper()
        if upper == "BEGIN:VTODO":
            current = {}
            continue
        if upper == "END:VTODO":
            if current is not None:
                task = _task_from_fields(current)
                if task is not None:
                    tasks.append(task)
            current = None
            continue
        if current is None or ":" not in line:
            continue
        left, value = line.split(":", 1)
        name, params = _split_name(left)
        current[name] = (params, value)
    return tasks


def _task_from_fields(fields: dict[str, tuple[str, str]]) -> ImportedTask | None:
    summary = fields.get("SUMMARY")
    title = _unescape(summary[1]).strip() if summary else ""
    if not title:
        return None
    notes = ""
    if "DESCRIPTION" in fields:
        notes = _unescape(fields["DESCRIPTION"][1]).strip()
    due = None
    if "DUE" in fields:
        params, value = fields["DUE"]
        due = _parse_due(params, value.strip())
    priority = "none"
    if "PRIORITY" in fields:
        priority = _map_priority(fields["PRIORITY"][1].strip())
    if priority not in PRIORITIES:
        priority = normalize_priority(priority)
    done = False
    status = fields.get("STATUS", ("", ""))[1].strip().upper()
    if status in ("COMPLETED", "CANCELLED"):
        done = True
    percent = fields.get("PERCENT-COMPLETE", ("", ""))[1].strip()
    if percent == "100":
        done = True
    recurrence = None
    if "RRULE" in fields:
        recurrence = _map_rrule(fields["RRULE"][1])
    return ImportedTask(
        title=title,
        notes=notes,
        due=due,
        priority=priority,
        done=done,
        recurrence=recurrence,
    )


def _parse_due(params: str, value: str) -> str | None:
    if not value:
        return None
    date_only = "VALUE=DATE" in params.upper() or "T" not in value
    if date_only and len(value) >= 8 and "T" not in value:
        try:
            day = datetime.strptime(value[:8], "%Y%m%d")
        except ValueError:
            return None
        return format_due_key(day.replace(hour=18, minute=0))
    if value.endswith("Z"):
        try:
            moment = datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        except ValueError:
            return None
        local = moment.astimezone().replace(tzinfo=None)
        return format_due_key(local)
    for fmt in ("%Y%m%dT%H%M%S", "%Y%m%dT%H%M"):
        try:
            return format_due_key(datetime.strptime(value, fmt))
        except ValueError:
            continue
    return None


def _map_priority(value: str) -> str:
    try:
        number = int(value)
    except ValueError:
        return "none"
    if number <= 0:
        return "none"
    if number <= 4:
        return "high"
    if number == 5:
        return "medium"
    return "low"


def _map_rrule(value: str) -> str | None:
    parts = {}
    for piece in value.split(";"):
        if "=" not in piece:
            continue
        key, item = piece.split("=", 1)
        parts[key.strip().upper()] = item.strip().upper()
    return normalize_recurrence(parts.get("FREQ", "").lower())


def _split_name(left: str) -> tuple[str, str]:
    if ";" in left:
        name, params = left.split(";", 1)
        return name.strip().upper(), params
    return left.strip().upper(), ""


def _unfold(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines: list[str] = []
    for line in text.split("\n"):
        if lines and line[:1] in (" ", "\t"):
            lines[-1] += line[1:]
        else:
            lines.append(line)
    return "\n".join(lines)


def _unescape(value: str) -> str:
    output: list[str] = []
    index = 0
    while index < len(value):
        char = value[index]
        if char == "\\" and index + 1 < len(value):
            nxt = value[index + 1]
            output.append({"n": "\n", "N": "\n", ",": ",", ";": ";", "\\": "\\"}.get(nxt, nxt))
            index += 2
            continue
        output.append(char)
        index += 1
    return "".join(output)
