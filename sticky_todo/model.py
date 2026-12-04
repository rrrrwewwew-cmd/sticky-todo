"""Todo data model. Pure Python, no GTK."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime

from sticky_todo.formatting import clean_text, parse_due
from sticky_todo.i18n import t
from sticky_todo.recurrence import advance_due, normalize_recurrence

TITLE_MAX = 500
NOTES_MAX = 4000
LIST_NAME_MAX = 40
PRIORITIES = ("none", "low", "medium", "high")
LIST_COLORS = ("red", "orange", "green", "blue", "purple", "pink")
PRIORITY_LABELS = {
    "none": "无",
    "low": "低",
    "medium": "中",
    "high": "高",
}
STATUS_FILTERS = ("all", "active", "done", "overdue", "today", "scheduled")


def new_id() -> str:
    return uuid.uuid4().hex


def _reindex(items: list) -> None:
    for index, item in enumerate(items):
        item.order = index


def reorder_ids(ids: list[str], src_id: str, insert_at: int) -> list[str]:
    """Move ``src_id`` so its final index is ``insert_at``.

    ``insert_at`` is the index in the list *after* the source item is removed,
    which is also the index the item occupies in the finished list.
    """
    items = list(ids)
    old = items.index(src_id)
    items.pop(old)
    slot = max(0, min(int(insert_at), len(items)))
    items.insert(slot, src_id)
    return items


def insertion_index(spans: list[tuple[float, float]], src_index: int, y: float) -> int:
    """Where to drop a dragged row.

    ``spans`` is ``(top, height)`` for every row in the same coordinate space
    as ``y``. The source row is skipped. The result is an insertion index
    among the remaining rows (top half of a row inserts before it).
    """
    insert_at = 0
    for index, (top, height) in enumerate(spans):
        if index == src_index:
            continue
        midpoint = top + (height / 2.0)
        if y < midpoint:
            return insert_at
        insert_at += 1
    return insert_at


def _as_bool(value: object, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return bool(value)
    return default


def _as_int(value: object, default: int) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _optional_int(value: object) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def normalize_priority(value: object) -> str:
    text = str(value or "").strip().lower()
    if text in PRIORITIES:
        return text
    return "none"


def clean_notes(value: object, limit: int = NOTES_MAX) -> str:
    text = str(value if value is not None else "")
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if len(text) > limit:
        text = text[:limit].rstrip()
    return text


def normalize_color(value: object) -> str | None:
    text = str(value or "").strip().lower()
    if text in LIST_COLORS:
        return text
    return None


def normalize_due(value: object) -> str | None:
    if value is None or value == "":
        return None
    text = str(value).strip()
    try:
        return parse_due(text).strftime("%Y-%m-%dT%H:%M")
    except ValueError:
        return None


@dataclass
class Subtask:
    id: str
    title: str
    done: bool = False
    order: int = 0

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "done": self.done,
            "order": self.order,
        }

    @classmethod
    def from_dict(cls, raw: dict) -> Subtask:
        if not isinstance(raw, dict):
            raise TypeError("subtask")
        title = clean_text(raw.get("title", ""), TITLE_MAX)
        if not title:
            raise ValueError(t("err_sub_empty"))
        return cls(
            id=str(raw.get("id") or new_id()),
            title=title,
            done=_as_bool(raw.get("done"), False),
            order=_as_int(raw.get("order"), 0),
        )


@dataclass
class Task:
    id: str
    title: str
    done: bool = False
    priority: str = "none"
    due: str | None = None
    reminded_for: str | None = None
    expanded: bool = False
    order: int = 0
    notes: str = ""
    recurrence: str | None = None
    subtasks: list[Subtask] = field(default_factory=list)
    created_at: str = ""

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "done": self.done,
            "priority": self.priority,
            "due": self.due,
            "reminded_for": self.reminded_for,
            "expanded": self.expanded,
            "order": self.order,
            "notes": self.notes,
            "recurrence": self.recurrence,
            "created_at": self.created_at,
            "subtasks": [item.to_dict() for item in self.subtasks],
        }

    @classmethod
    def from_dict(cls, raw: dict) -> Task:
        if not isinstance(raw, dict):
            raise TypeError("task")
        title = clean_text(raw.get("title", ""), TITLE_MAX)
        if not title:
            raise ValueError(t("err_task_empty"))
        subtasks: list[Subtask] = []
        for item in raw.get("subtasks") or []:
            try:
                subtasks.append(Subtask.from_dict(item))
            except (TypeError, ValueError):
                continue
        subtasks.sort(key=lambda item: item.order)
        _reindex(subtasks)
        reminded = raw.get("reminded_for")
        reminded_text = str(reminded).strip() if isinstance(reminded, str) and reminded.strip() else None
        created = raw.get("created_at")
        return cls(
            id=str(raw.get("id") or new_id()),
            title=title,
            done=_as_bool(raw.get("done"), False),
            priority=normalize_priority(raw.get("priority")),
            due=normalize_due(raw.get("due")),
            reminded_for=reminded_text,
            expanded=_as_bool(raw.get("expanded"), False),
            order=_as_int(raw.get("order"), 0),
            notes=clean_notes(raw.get("notes") or ""),
            recurrence=normalize_recurrence(raw.get("recurrence")),
            subtasks=subtasks,
            created_at=str(created) if created else "",
        )


@dataclass
class TodoList:
    id: str
    name: str
    order: int = 0
    color: str | None = None
    tasks: list[Task] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "order": self.order,
            "color": self.color,
            "tasks": [task.to_dict() for task in self.tasks],
        }

    @classmethod
    def from_dict(cls, raw: dict) -> TodoList:
        if not isinstance(raw, dict):
            raise TypeError("list")
        name = clean_text(raw.get("name", ""), LIST_NAME_MAX) or t("unnamed")
        tasks: list[Task] = []
        for item in raw.get("tasks") or []:
            try:
                tasks.append(Task.from_dict(item))
            except (TypeError, ValueError):
                continue
        tasks.sort(key=lambda item: item.order)
        _reindex(tasks)
        return cls(
            id=str(raw.get("id") or new_id()),
            name=name,
            order=_as_int(raw.get("order"), 0),
            color=normalize_color(raw.get("color")),
            tasks=tasks,
        )


@dataclass
class WindowState:
    width: int = 400
    height: int = 600
    x: int | None = None
    y: int | None = None
    pinned: bool = True
    collapsed: bool = False
    chip_x: int | None = None
    chip_y: int | None = None

    def to_dict(self) -> dict:
        return {
            "width": self.width,
            "height": self.height,
            "x": self.x,
            "y": self.y,
            "pinned": self.pinned,
            "collapsed": self.collapsed,
            "chip_x": self.chip_x,
            "chip_y": self.chip_y,
        }

    @classmethod
    def from_dict(cls, raw: object) -> WindowState:
        data = raw if isinstance(raw, dict) else {}
        width = min(4000, max(320, _as_int(data.get("width"), 400)))
        height = min(4000, max(400, _as_int(data.get("height"), 600)))
        return cls(
            width=width,
            height=height,
            x=_optional_int(data.get("x")),
            y=_optional_int(data.get("y")),
            pinned=_as_bool(data.get("pinned"), True),
            collapsed=_as_bool(data.get("collapsed"), False),
            chip_x=_optional_int(data.get("chip_x")),
            chip_y=_optional_int(data.get("chip_y")),
        )


@dataclass
class Settings:
    remind_lead_minutes: int = 0
    show_on_start: bool = True
    theme: str = "auto"
    dismissed_tray_warning: bool = False
    language: str = "zh_CN"

    def to_dict(self) -> dict:
        return {
            "remind_lead_minutes": self.remind_lead_minutes,
            "show_on_start": self.show_on_start,
            "theme": self.theme,
            "dismissed_tray_warning": self.dismissed_tray_warning,
            "language": self.language,
        }

    @classmethod
    def from_dict(cls, raw: object) -> Settings:
        from sticky_todo.i18n import normalize_language
        from sticky_todo.theming import normalize_theme

        data = raw if isinstance(raw, dict) else {}
        lead = _as_int(data.get("remind_lead_minutes"), 0)
        lead = max(0, min(lead, 7 * 24 * 60))
        return cls(
            remind_lead_minutes=lead,
            show_on_start=_as_bool(data.get("show_on_start"), True),
            theme=normalize_theme(data.get("theme")),
            dismissed_tray_warning=_as_bool(data.get("dismissed_tray_warning"), False),
            language=normalize_language(data.get("language")),
        )


@dataclass
class AppData:
    version: int
    active_list_id: str
    lists: list[TodoList]
    window: WindowState = field(default_factory=WindowState)
    settings: Settings = field(default_factory=Settings)

    def to_dict(self) -> dict:
        return {
            "version": self.version,
            "active_list_id": self.active_list_id,
            "lists": [item.to_dict() for item in self.lists],
            "window": self.window.to_dict(),
            "settings": self.settings.to_dict(),
        }

    @classmethod
    def fresh(cls) -> AppData:
        work = TodoList(id=new_id(), name=t("default_work"), order=0, tasks=[])
        personal = TodoList(id=new_id(), name=t("default_personal"), order=1, tasks=[])
        return cls(
            version=1,
            active_list_id=work.id,
            lists=[work, personal],
            window=WindowState(),
            settings=Settings(),
        )

    @classmethod
    def from_dict(cls, raw: dict) -> AppData:
        if not isinstance(raw, dict):
            raise TypeError("root")
        lists: list[TodoList] = []
        for item in raw.get("lists") or []:
            try:
                lists.append(TodoList.from_dict(item))
            except (TypeError, ValueError):
                continue
        lists.sort(key=lambda item: item.order)
        _reindex(lists)
        if not lists:
            return cls.fresh()
        active = str(raw.get("active_list_id") or "")
        if not any(item.id == active for item in lists):
            active = lists[0].id
        return cls(
            version=1,
            active_list_id=active,
            lists=lists,
            window=WindowState.from_dict(raw.get("window")),
            settings=Settings.from_dict(raw.get("settings")),
        )


def _due_datetime(task: Task) -> datetime | None:
    if not task.due:
        return None
    try:
        return parse_due(task.due)
    except ValueError:
        return None


def is_overdue(task: Task, now: datetime) -> bool:
    if task.done:
        return False
    due = _due_datetime(task)
    if due is None:
        return False
    return now >= due


def is_due_today(task: Task, now: datetime) -> bool:
    due = _due_datetime(task)
    if due is None:
        return False
    return due.date() == now.date()


def today_remaining(data: AppData, now: datetime) -> int:
    """Incomplete tasks due today, across every list."""
    total = 0
    for todo in data.lists:
        for task in todo.tasks:
            if not task.done and is_due_today(task, now):
                total += 1
    return total


def task_matches(task: Task, needle_casefold: str) -> bool:
    if needle_casefold in task.title.casefold():
        return True
    return any(needle_casefold in sub.title.casefold() for sub in task.subtasks)


class TodoModel:
    """Mutating operations on an :class:`AppData` tree."""

    def __init__(self, data: AppData | None = None):
        self.data = data if data is not None else AppData.fresh()

    def active_list(self) -> TodoList:
        return self._list(self.data.active_list_id)

    def set_active(self, list_id: str) -> None:
        self._list(list_id)
        self.data.active_list_id = list_id

    def add_list(self, name: str) -> TodoList:
        cleaned = clean_text(name, LIST_NAME_MAX)
        if not cleaned:
            raise ValueError(t("err_list_empty"))
        todo = TodoList(id=new_id(), name=cleaned, order=len(self.data.lists), tasks=[])
        self.data.lists.append(todo)
        return todo

    def rename_list(self, list_id: str, name: str) -> None:
        cleaned = clean_text(name, LIST_NAME_MAX)
        if not cleaned:
            raise ValueError(t("err_list_empty"))
        self._list(list_id).name = cleaned

    def delete_list(self, list_id: str) -> None:
        if len(self.data.lists) <= 1:
            raise ValueError(t("err_keep_one"))
        self._list(list_id)
        self.data.lists = [item for item in self.data.lists if item.id != list_id]
        _reindex(self.data.lists)
        if self.data.active_list_id == list_id:
            self.data.active_list_id = self.data.lists[0].id

    def add_task(self, list_id: str, title: str) -> Task:
        cleaned = clean_text(title, TITLE_MAX)
        if not cleaned:
            raise ValueError(t("err_task_empty"))
        todo = self._list(list_id)
        task = Task(
            id=new_id(),
            title=cleaned,
            order=len(todo.tasks),
            created_at=datetime.now().isoformat(timespec="seconds"),
        )
        todo.tasks.append(task)
        return task

    def get_task(self, list_id: str, task_id: str) -> Task:
        return self._task(list_id, task_id)

    def task_index(self, list_id: str, task_id: str) -> int:
        for index, task in enumerate(self._list(list_id).tasks):
            if task.id == task_id:
                return index
        raise KeyError(task_id)

    def update_task_title(self, list_id: str, task_id: str, title: str) -> None:
        cleaned = clean_text(title, TITLE_MAX)
        if not cleaned:
            raise ValueError(t("err_task_empty"))
        self._task(list_id, task_id).title = cleaned

    def set_task_done(self, list_id: str, task_id: str, done: bool, now: datetime | None = None) -> str | None:
        """Set completion. A recurring task rolls forward instead of staying done.

        Returns the new due key when the task was rescheduled, otherwise None.
        """
        task = self._task(list_id, task_id)
        if done and task.recurrence:
            moment = now or datetime.now()
            task.due = advance_due(task.due, task.recurrence, moment)
            task.done = False
            task.reminded_for = None
            for sub in task.subtasks:
                sub.done = False
            return task.due
        task.done = bool(done)
        return None

    def set_task_priority(self, list_id: str, task_id: str, priority: str) -> None:
        if priority not in PRIORITIES:
            raise ValueError(t("err_priority"))
        self._task(list_id, task_id).priority = priority

    def set_task_due(self, list_id: str, task_id: str, due: str | None) -> None:
        if due is not None:
            due = normalize_due(due)
            if due is None:
                raise ValueError(t("err_due"))
        task = self._task(list_id, task_id)
        if task.due != due:
            task.due = due
            task.reminded_for = None

    def set_task_expanded(self, list_id: str, task_id: str, expanded: bool) -> None:
        self._task(list_id, task_id).expanded = bool(expanded)

    def set_task_notes(self, list_id: str, task_id: str, notes: str) -> None:
        self._task(list_id, task_id).notes = clean_notes(notes)

    def set_task_recurrence(self, list_id: str, task_id: str, recurrence: str | None) -> None:
        cleaned = normalize_recurrence(recurrence) if recurrence else None
        if recurrence and cleaned is None:
            raise ValueError(t("err_due"))
        self._task(list_id, task_id).recurrence = cleaned

    def cycle_list_color(self, list_id: str) -> str | None:
        todo = self._list(list_id)
        order = (None,) + LIST_COLORS
        try:
            index = order.index(todo.color)
        except ValueError:
            index = 0
        todo.color = order[(index + 1) % len(order)]
        return todo.color

    def import_external_tasks(self, list_name: str, tasks: list) -> int:
        """Copy imported tasks into a list with this name. Returns how many were added."""
        name = clean_text(list_name, LIST_NAME_MAX) or t("imported_list")
        target = next((item for item in self.data.lists if item.name == name), None)
        if target is None:
            target = self.add_list(name)
        added = 0
        for item in tasks:
            title = clean_text(getattr(item, "title", ""), TITLE_MAX)
            if not title:
                continue
            task = self.add_task(target.id, title)
            notes = clean_notes(getattr(item, "notes", "") or "")
            if notes:
                task.notes = notes
            due = normalize_due(getattr(item, "due", None))
            if due:
                task.due = due
            priority = normalize_priority(getattr(item, "priority", "none"))
            task.priority = priority
            task.done = bool(getattr(item, "done", False))
            task.recurrence = normalize_recurrence(getattr(item, "recurrence", None))
            added += 1
        if added:
            self.data.active_list_id = target.id
        return added

    def delete_task(self, list_id: str, task_id: str) -> Task:
        todo = self._list(list_id)
        for index, task in enumerate(todo.tasks):
            if task.id == task_id:
                removed = todo.tasks.pop(index)
                _reindex(todo.tasks)
                return removed
        raise KeyError(task_id)

    def insert_task(self, list_id: str, task: Task, index: int) -> None:
        todo = self._list(list_id)
        if any(item.id == task.id for item in todo.tasks):
            return
        slot = max(0, min(int(index), len(todo.tasks)))
        todo.tasks.insert(slot, task)
        _reindex(todo.tasks)

    def reorder_task(self, list_id: str, task_id: str, insert_at: int) -> None:
        todo = self._list(list_id)
        ids = reorder_ids([task.id for task in todo.tasks], task_id, insert_at)
        by_id = {task.id: task for task in todo.tasks}
        todo.tasks = [by_id[item] for item in ids]
        _reindex(todo.tasks)

    def move_task(self, list_id: str, task_id: str, delta: int) -> bool:
        index = self.task_index(list_id, task_id)
        target = index + int(delta)
        last = len(self._list(list_id).tasks) - 1
        target = max(0, min(last, target))
        if target == index:
            return False
        self.reorder_task(list_id, task_id, target)
        return True

    def add_subtask(self, list_id: str, task_id: str, title: str) -> Subtask:
        cleaned = clean_text(title, TITLE_MAX)
        if not cleaned:
            raise ValueError(t("err_sub_empty"))
        task = self._task(list_id, task_id)
        sub = Subtask(id=new_id(), title=cleaned, order=len(task.subtasks))
        task.subtasks.append(sub)
        task.expanded = True
        return sub

    def update_subtask_title(self, list_id: str, task_id: str, sub_id: str, title: str) -> None:
        cleaned = clean_text(title, TITLE_MAX)
        if not cleaned:
            raise ValueError(t("err_sub_empty"))
        self._subtask(list_id, task_id, sub_id).title = cleaned

    def set_subtask_done(self, list_id: str, task_id: str, sub_id: str, done: bool) -> None:
        self._subtask(list_id, task_id, sub_id).done = bool(done)

    def delete_subtask(self, list_id: str, task_id: str, sub_id: str) -> Subtask:
        task = self._task(list_id, task_id)
        for index, sub in enumerate(task.subtasks):
            if sub.id == sub_id:
                removed = task.subtasks.pop(index)
                _reindex(task.subtasks)
                return removed
        raise KeyError(sub_id)

    def subtask_index(self, list_id: str, task_id: str, sub_id: str) -> int:
        task = self._task(list_id, task_id)
        for index, sub in enumerate(task.subtasks):
            if sub.id == sub_id:
                return index
        raise KeyError(sub_id)

    def insert_subtask(self, list_id: str, task_id: str, sub: Subtask, index: int) -> None:
        task = self._task(list_id, task_id)
        if any(item.id == sub.id for item in task.subtasks):
            return
        slot = max(0, min(int(index), len(task.subtasks)))
        task.subtasks.insert(slot, sub)
        _reindex(task.subtasks)

    def reorder_subtask(self, list_id: str, task_id: str, sub_id: str, insert_at: int) -> None:
        task = self._task(list_id, task_id)
        ids = reorder_ids([sub.id for sub in task.subtasks], sub_id, insert_at)
        by_id = {sub.id: sub for sub in task.subtasks}
        task.subtasks = [by_id[item] for item in ids]
        _reindex(task.subtasks)

    def find_task(self, task_id: str) -> tuple[TodoList, Task] | None:
        for todo in self.data.lists:
            for task in todo.tasks:
                if task.id == task_id:
                    return todo, task
        return None

    def visible_tasks(
        self,
        list_id: str,
        *,
        query: str = "",
        status: str = "all",
        priority: str = "all",
        now: datetime | None = None,
    ) -> list[Task]:
        moment = now or datetime.now()
        needle = query.casefold().strip()
        chosen_status = status if status in STATUS_FILTERS else "all"
        result: list[Task] = []
        for task in self._list(list_id).tasks:
            if chosen_status == "active" and task.done:
                continue
            if chosen_status == "done" and not task.done:
                continue
            if chosen_status == "overdue" and not is_overdue(task, moment):
                continue
            if chosen_status == "today" and not is_due_today(task, moment):
                continue
            if chosen_status == "scheduled" and not task.due:
                continue
            if priority != "all" and task.priority != priority:
                continue
            if needle and not task_matches(task, needle):
                continue
            result.append(task)
        return result

    def _list(self, list_id: str) -> TodoList:
        for todo in self.data.lists:
            if todo.id == list_id:
                return todo
        raise KeyError(list_id)

    def _task(self, list_id: str, task_id: str) -> Task:
        for task in self._list(list_id).tasks:
            if task.id == task_id:
                return task
        raise KeyError(task_id)

    def _subtask(self, list_id: str, task_id: str, sub_id: str) -> Subtask:
        for sub in self._task(list_id, task_id).subtasks:
            if sub.id == sub_id:
                return sub
        raise KeyError(sub_id)
