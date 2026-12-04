"""Pointer-grab reorder for a Gtk.ListBox.

Uses a widget grab instead of the drag-and-drop protocol so the same code
works on X11 and GNOME Wayland. The insertion math lives in
``sticky_todo.model.insertion_index`` and is unit-tested without a display.
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from sticky_todo.model import insertion_index

DRAG_THRESHOLD = 8


class ReorderController:
    def __init__(self, listbox: Gtk.ListBox, on_move):
        self.listbox = listbox
        self.on_move = on_move
        self.handle = None
        self.row = None
        self.insert_at: int | None = None
        self._pressed = False
        self._dragging = False
        self._press_y = 0.0

    def attach(self, handle: Gtk.Widget, row: Gtk.ListBoxRow) -> None:
        handle.connect("button-press-event", self._press, row)
        handle.connect("button-release-event", self._release)
        handle.connect("motion-notify-event", self._motion)
        handle.connect("grab-broken-event", self._broken)

    def _press(self, widget, event, row):
        if getattr(event, "button", 1) != 1 or not widget.get_sensitive():
            return False
        self.handle = widget
        self.row = row
        self._pressed = True
        self._dragging = False
        self._press_y = float(event.y_root)
        self.insert_at = None
        widget.grab_add()
        return True

    def _motion(self, widget, event):
        if not self._pressed or widget is not self.handle or self.row is None:
            return False
        if not self._dragging:
            if abs(float(event.y_root) - self._press_y) < DRAG_THRESHOLD:
                return True
            self._dragging = True
            self.row.get_style_context().add_class("dragging")
        self._update_target(widget, event)
        return True

    def _update_target(self, widget, event) -> None:
        if self.row is None:
            return
        translated = widget.translate_coordinates(self.listbox, int(event.x), int(event.y))
        if translated is None:
            return
        _x, y = translated
        rows = [child for child in self.listbox.get_children() if isinstance(child, Gtk.ListBoxRow)]
        try:
            src_index = rows.index(self.row)
        except ValueError:
            return
        spans = []
        for row in rows:
            alloc = row.get_allocation()
            spans.append((float(alloc.y), float(max(alloc.height, 1))))
        self.insert_at = insertion_index(spans, src_index, float(y))
        self._highlight(rows, self.insert_at)

    def _highlight(self, rows, insert_at: int) -> None:
        for row in rows:
            context = row.get_style_context()
            context.remove_class("drop-target")
            context.remove_class("drop-end")
        others = [row for row in rows if row is not self.row]
        if not others:
            return
        if insert_at >= len(others):
            others[-1].get_style_context().add_class("drop-end")
        else:
            others[insert_at].get_style_context().add_class("drop-target")

    def _release(self, widget, _event):
        if widget is not self.handle:
            return False
        self._finish(commit=True)
        return True

    def _broken(self, widget, _event):
        if widget is self.handle:
            self._finish(commit=False)
        return False

    def _finish(self, commit: bool) -> None:
        row = self.row
        insert_at = self.insert_at
        dragging = self._dragging
        handle = self.handle
        if handle is not None:
            handle.grab_remove()
        self._clear_classes()
        self._pressed = False
        self._dragging = False
        self.handle = None
        self.row = None
        self.insert_at = None
        if commit and dragging and row is not None and insert_at is not None:
            self.on_move(row, insert_at)

    def _clear_classes(self) -> None:
        if self.row is not None:
            self.row.get_style_context().remove_class("dragging")
        for child in self.listbox.get_children():
            context = child.get_style_context()
            context.remove_class("drop-target")
            context.remove_class("drop-end")
