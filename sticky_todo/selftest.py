"""Build the real window once, to prove the UI imports and lays out.

Used by ``sticky-todo --check`` and the unit tests. It does not enter a
lasting main loop.
"""

from __future__ import annotations

import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk

from sticky_todo.formatting import format_due_key
from sticky_todo.model import TodoModel
from sticky_todo.store import Store
from sticky_todo.ui.resources import ensure_icons
from sticky_todo.ui.window import StickyWindow


def _drain(milliseconds: int = 60) -> None:
    end = GLib.get_monotonic_time() + milliseconds * 1000
    while GLib.get_monotonic_time() < end:
        if not Gtk.events_pending():
            # Still sleep a slice so timeout callbacks queued by refresh can run.
            GLib.usleep(5_000)
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)


def exercise(directory: Path | None = None) -> None:
    ensure_icons()
    owns_directory = directory is None
    if directory is None:
        temporary = tempfile.TemporaryDirectory(prefix="sticky-todo-")
        directory = Path(temporary.name)
    else:
        temporary = None
    try:
        store = Store(Path(directory) / "data.json")
        data, warning = store.load()
        assert warning is None
        model = TodoModel(data)
        window = StickyWindow(model, store, tray_available=False)
        window.add_entry.set_text("买牛奶")
        window.commit_new_task()
        task = model.active_list().tasks[0]
        assert task.title == "买牛奶"
        window.on_set_priority(task.id, "high")
        due = datetime.now() + timedelta(days=1)
        window.on_set_due(task.id, format_due_key(due.replace(hour=18, minute=0)))
        window.on_add_subtask(task.id, "去超市")
        assert model.active_list().tasks[0].subtasks[0].title == "去超市"
        window.on_edit_title(task.id, "买牛奶和面包")
        assert model.get_task(model.active_list().id, task.id).title == "买牛奶和面包"
        long_title = "这是一条很长的任务标题用来确认窗口不会被文字撑得过宽" * 2
        model.add_task(model.active_list().id, long_title)
        window.refresh()
        window.reveal()
        _drain(80)
        _minimum, natural = window.get_preferred_width()
        assert natural < 900, natural
        row = next(child for child in window.listbox.get_children() if getattr(child, "task_id", None) == task.id)
        row._open_due(None)
        _drain(30)
        if row._due_popover is not None:
            row._due_popover.popdown()
        row._open_priority(None)
        _drain(30)
        if row._prio_popover is not None:
            row._prio_popover.popdown()
        window.list_popover.open_for(False)
        _drain(30)
        window.list_popover.popdown()
        assert window.on_key(window, _fake_key(Gdk.KEY_n, control=True)) is True
        assert window.on_key(window, _fake_key(Gdk.KEY_f, control=True)) is True
        window.close_search()
        window.theme.apply()
        model.data.settings.theme = "dark"
        window.theme.apply()
        assert window.theme.is_dark() is True
        model.data.settings.theme = "light"
        window.theme.apply()
        assert window.theme.is_dark() is False
        model.data.settings.theme = "auto"
        window.theme.apply()
        _drain(40)
        window.destroy()
        _drain(40)
    finally:
        if temporary is not None and owns_directory:
            temporary.cleanup()


class _FakeEvent:
    def __init__(self, keyval: int, state: int):
        self.keyval = keyval
        self.state = state


def _fake_key(keyval: int, *, control: bool = False, shift: bool = False) -> _FakeEvent:
    state = 0
    if control:
        state |= int(Gdk.ModifierType.CONTROL_MASK)
    if shift:
        state |= int(Gdk.ModifierType.SHIFT_MASK)
    return _FakeEvent(int(keyval), state)
