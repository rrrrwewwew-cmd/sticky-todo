"""One task, its subtasks, and the controls on the note."""

from __future__ import annotations

from datetime import datetime

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk

from sticky_todo.formatting import format_due, parse_due
from sticky_todo.i18n import priority_label, t
from sticky_todo.model import Task, is_overdue
from sticky_todo.ui.popovers import DuePopover, PriorityPopover
from sticky_todo.ui.reorder import ReorderController
from sticky_todo.ui.widgets import InlineTitle, icon_button, icon_image


def _drag_handle(tooltip: str) -> Gtk.EventBox:
    handle = Gtk.EventBox()
    handle.get_style_context().add_class("drag-handle")
    handle.add(icon_image("list-drag-handle-symbolic", "view-more-symbolic"))
    handle.set_tooltip_text(tooltip)
    handle.add_events(
        Gdk.EventMask.BUTTON_PRESS_MASK
        | Gdk.EventMask.BUTTON_RELEASE_MASK
        | Gdk.EventMask.POINTER_MOTION_MASK
    )
    handle.connect("realize", _set_move_cursor)
    return handle


def _set_move_cursor(widget) -> None:
    window = widget.get_window()
    if window is not None:
        window.set_cursor(Gdk.Cursor.new_for_display(widget.get_display(), Gdk.CursorType.FLEUR))


class SubtaskRow(Gtk.ListBoxRow):
    def __init__(self, task: Task, sub, controller, reorder: ReorderController):
        super().__init__()
        self.task = task
        self.sub = sub
        self.sub_id = sub.id
        self.controller = controller
        self.set_can_focus(False)
        box = Gtk.Box(spacing=4)
        box.set_margin_top(1)
        box.set_margin_bottom(1)
        handle = _drag_handle(t("drag"))
        reorder.attach(handle, self)
        self.check = Gtk.CheckButton()
        self.check.set_active(sub.done)
        self.check.set_tooltip_text(t("mark_undone") if sub.done else t("mark_done"))
        self.check.set_valign(Gtk.Align.CENTER)
        self.check.connect("toggled", self._toggle)
        self.title = InlineTitle(sub.title, sub.done, self._commit)
        delete = icon_button("edit-delete-symbolic", t("delete_sub"))
        delete.set_valign(Gtk.Align.CENTER)
        delete.connect("clicked", lambda *_a: controller.on_delete_subtask(task.id, sub.id))
        box.pack_start(handle, False, False, 0)
        box.pack_start(self.check, False, False, 0)
        box.pack_start(self.title, True, True, 0)
        box.pack_end(delete, False, False, 0)
        self.add(box)
        if sub.done:
            self.get_style_context().add_class("done")

    def _toggle(self, button) -> None:
        self.controller.on_toggle_subtask(self.task.id, self.sub.id, button.get_active())

    def _commit(self, text: str) -> None:
        self.controller.on_edit_subtask(self.task.id, self.sub.id, text)


class TaskRow(Gtk.ListBoxRow):
    def __init__(
        self,
        task: Task,
        controller,
        *,
        reorderable: bool,
        force_expand: bool,
        reorder: ReorderController,
        now: datetime | None = None,
    ):
        super().__init__()
        self.task = task
        self.task_id = task.id
        self.controller = controller
        self._due_popover = None
        self._prio_popover = None
        self._notes_popover = None
        self._repeat_popover = None
        self.set_can_focus(True)
        moment = now or datetime.now()
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        main = Gtk.Box(spacing=4)
        main.set_margin_top(4)
        main.set_margin_bottom(2)
        main.set_margin_start(4)
        main.set_margin_end(4)
        self.handle = _drag_handle(t("drag") if reorderable else t("drag_blocked"))
        if reorderable:
            reorder.attach(self.handle, self)
        else:
            self.handle.set_sensitive(False)
        bar = Gtk.EventBox()
        bar.set_size_request(4, 1)
        bar.set_valign(Gtk.Align.FILL)
        bar.set_margin_top(4)
        bar.set_margin_bottom(4)
        bar.set_tooltip_text(t("set_priority"))
        bar.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        bar.connect("button-press-event", self._on_priority_bar)
        bar.get_style_context().add_class(f"prio-{task.priority}")
        self.check = Gtk.CheckButton()
        self.check.set_active(task.done)
        self.check.set_valign(Gtk.Align.CENTER)
        self.check.set_tooltip_text(t("mark_undone") if task.done else t("mark_done"))
        self.check.connect("toggled", self._toggle)
        self.title = InlineTitle(task.title, task.done, self._commit_title)
        delete = icon_button("edit-delete-symbolic", t("delete_task"))
        delete.set_valign(Gtk.Align.CENTER)
        delete.connect("clicked", lambda *_a: controller.on_delete_task(task.id))
        main.pack_start(self.handle, False, False, 0)
        main.pack_start(bar, False, False, 0)
        main.pack_start(self.check, False, False, 0)
        main.pack_start(self.title, True, True, 0)
        main.pack_end(delete, False, False, 0)
        outer.add(main)

        meta = Gtk.Box(spacing=4)
        meta.set_margin_start(34)
        meta.set_margin_end(4)
        meta.set_margin_bottom(4)
        self.priority_btn = self._build_priority_button(task.priority)
        self.priority_btn.connect("clicked", self._open_priority)
        self.due_btn = Gtk.Button()
        self.due_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.due_btn.connect("clicked", self._open_due)
        self._sync_due(moment)
        self.notes_btn = icon_button("text-x-generic-symbolic", t("notes"))
        if (task.notes or "").strip():
            self.notes_btn.get_style_context().add_class("has-notes")
        self.notes_btn.connect("clicked", self._open_notes)
        self.repeat_btn = Gtk.Button()
        self.repeat_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.repeat_btn.set_tooltip_text(t("repeat"))
        if task.recurrence == "daily":
            self.repeat_btn.set_label(t("daily_short"))
        elif task.recurrence == "weekly":
            self.repeat_btn.set_label(t("weekly_short"))
        else:
            self.repeat_btn.set_image(icon_image("view-refresh-symbolic", "media-playlist-repeat-symbolic"))
        self.repeat_btn.connect("clicked", self._open_repeat)
        self.expand_btn = Gtk.ToggleButton(label=t("subtasks"))
        self.expand_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.expand_btn.get_style_context().add_class("expander")
        self.expand_label = self.expand_btn.get_child()
        shown = bool(task.expanded or force_expand)
        self.expand_btn.set_active(shown)
        self._expand_handler = self.expand_btn.connect("toggled", self._on_expand)
        self._sync_expand_label()
        meta.pack_start(self.priority_btn, False, False, 0)
        meta.pack_start(self.due_btn, False, False, 0)
        meta.pack_start(self.repeat_btn, False, False, 0)
        meta.pack_start(self.notes_btn, False, False, 0)
        meta.pack_start(self.expand_btn, False, False, 0)
        outer.add(meta)

        self.revealer = Gtk.Revealer()
        self.revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.revealer.set_reveal_child(shown)
        sub_wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        sub_wrap.set_margin_start(28)
        sub_wrap.set_margin_end(8)
        sub_wrap.set_margin_bottom(6)
        self.sub_list = Gtk.ListBox()
        self.sub_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self.sub_list.get_style_context().add_class("subtasks")
        self.sub_reorder = ReorderController(self.sub_list, self._reorder_sub)
        for sub in task.subtasks:
            self.sub_list.add(SubtaskRow(task, sub, controller, self.sub_reorder))
        if not task.subtasks:
            self.sub_list.set_no_show_all(True)
            self.sub_list.hide()
        sub_wrap.add(self.sub_list)
        add_row = Gtk.Box(spacing=4)
        self.sub_entry = Gtk.Entry()
        self.sub_entry.set_placeholder_text(t("add_sub_placeholder"))
        self.sub_entry.set_hexpand(True)
        self.sub_entry.set_max_length(500)
        self.sub_entry.connect("activate", self._add_sub)
        add_row.add(self.sub_entry)
        sub_wrap.add(add_row)
        self.revealer.add(sub_wrap)
        outer.add(self.revealer)
        self.add(outer)
        if task.done:
            self.get_style_context().add_class("done")

    def focus_sub_entry(self) -> None:
        self.revealer.set_reveal_child(True)
        self.sub_entry.grab_focus()

    def start_edit(self, *_args):
        self.controller.on_select_task(self.task.id)
        return self.title.start_edit()

    def _build_priority_button(self, priority: str) -> Gtk.Button:
        button = Gtk.Button()
        button.set_relief(Gtk.ReliefStyle.NONE)
        button.set_tooltip_text(t("set_priority"))
        row = Gtk.Box(spacing=4)
        dot = Gtk.Label(label="●")
        dot.get_style_context().add_class(f"prio-text-{priority}")
        label = Gtk.Label(label=priority_label(priority))
        row.add(dot)
        row.add(label)
        button.add(row)
        return button

    def _sync_due(self, now: datetime) -> None:
        label = self.due_btn.get_child()
        if not isinstance(label, Gtk.Label):
            label = Gtk.Label()
            self.due_btn.add(label)
        context = self.due_btn.get_style_context()
        if self.task.due:
            try:
                moment = parse_due(self.task.due)
            except ValueError:
                moment = None
            if moment is None:
                label.set_text(t("due_placeholder"))
                context.remove_class("overdue")
                self.due_btn.set_tooltip_text(t("set_due"))
            else:
                label.set_text(format_due(moment, now))
                overdue = is_overdue(self.task, now)
                if overdue:
                    context.add_class("overdue")
                else:
                    context.remove_class("overdue")
                hint = format_due(moment, now)
                if overdue:
                    hint += " · " + t("overdue_suffix")
                self.due_btn.set_tooltip_text(hint)
        else:
            label.set_text(t("due_placeholder"))
            context.remove_class("overdue")
            self.due_btn.set_tooltip_text(t("set_due"))

    def _sync_expand_label(self) -> None:
        total = len(self.task.subtasks)
        done = sum(1 for sub in self.task.subtasks if sub.done)
        mark = "▾" if self.expand_btn.get_active() else "▸"
        if total:
            text = f"{mark} {t('subtasks_count', done=done, total=total)}"
        else:
            text = f"{mark} {t('subtasks')}"
        if isinstance(self.expand_label, Gtk.Label):
            self.expand_label.set_text(text)

    def _toggle(self, button) -> None:
        self.controller.on_select_task(self.task.id)
        self.controller.on_toggle_done(self.task.id, button.get_active())

    def _commit_title(self, text: str) -> None:
        self.controller.on_edit_title(self.task.id, text)

    def _on_expand(self, button) -> None:
        expanded = button.get_active()
        self.revealer.set_reveal_child(expanded)
        self._sync_expand_label()
        self.controller.on_set_expanded(self.task.id, expanded)

    def _add_sub(self, *_args) -> None:
        text = self.sub_entry.get_text()
        if not text.strip():
            return
        self.sub_entry.set_text("")
        self.controller.on_add_subtask(self.task.id, text)

    def _reorder_sub(self, row, insert_at: int) -> None:
        sub_id = getattr(row, "sub_id", None)
        if sub_id:
            self.controller.on_reorder_subtask(self.task.id, sub_id, insert_at)

    def _on_priority_bar(self, _widget, _event):
        self._open_priority(None)
        return True

    def _hook(self, popover) -> None:
        if hasattr(self.controller, "prepare_popover"):
            self.controller.prepare_popover(popover)

    def _open_notes(self, _button) -> None:
        if self._notes_popover is not None:
            self._notes_popover.popdown()
        popover = Gtk.Popover(relative_to=self.notes_btn)
        popover.set_position(Gtk.PositionType.BOTTOM)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.set_border_width(8)
        hint = Gtk.Label(label=t("notes_hint"))
        hint.set_xalign(0)
        hint.get_style_context().add_class("muted")
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_size_request(220, 110)
        view = Gtk.TextView()
        view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        view.set_left_margin(6)
        view.set_right_margin(6)
        view.set_top_margin(4)
        buffer = view.get_buffer()
        buffer.set_text(self.task.notes or "")
        scrolled.add(view)
        box.add(hint)
        box.add(scrolled)
        popover.add(box)
        self._notes_popover = popover

        def on_closed(*_args) -> None:
            start, end = buffer.get_bounds()
            text = buffer.get_text(start, end, True)
            self.controller.on_set_notes(self.task.id, text)

        popover.connect("closed", on_closed)
        self._hook(popover)
        popover.show_all()
        popover.popup()

    def _open_repeat(self, _button) -> None:
        if self._repeat_popover is not None:
            self._repeat_popover.popdown()
        popover = Gtk.Popover(relative_to=self.repeat_btn)
        popover.set_position(Gtk.PositionType.BOTTOM)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.set_border_width(8)
        current = self.task.recurrence
        for key, label in ((None, t("repeat_none")), ("daily", t("repeat_daily")), ("weekly", t("repeat_weekly"))):
            button = Gtk.Button.new_with_label(label)
            button.set_relief(Gtk.ReliefStyle.NONE)
            child = button.get_child()
            if isinstance(child, Gtk.Label):
                child.set_xalign(0)
            if key == current:
                button.get_style_context().add_class("suggested-action")
            button.connect("clicked", self._choose_repeat, key, popover)
            box.add(button)
        hint = Gtk.Label(label=t("repeat_hint"))
        hint.set_xalign(0)
        hint.set_line_wrap(True)
        hint.set_max_width_chars(22)
        hint.get_style_context().add_class("muted")
        box.add(hint)
        popover.add(box)
        self._repeat_popover = popover
        self._hook(popover)
        popover.show_all()
        popover.popup()

    def _choose_repeat(self, _button, key, popover) -> None:
        popover.popdown()
        self.controller.on_set_recurrence(self.task.id, key)

    def _open_priority(self, _button) -> None:
        if self._prio_popover is not None:
            self._prio_popover.popdown()
        pop = PriorityPopover(
            self.priority_btn,
            self.task.priority,
            lambda key: self.controller.on_set_priority(self.task.id, key),
        )
        self._prio_popover = pop
        if hasattr(self.controller, "prepare_popover"):
            self.controller.prepare_popover(pop)
        pop.show_all()
        pop.popup()

    def _open_due(self, _button) -> None:
        if self._due_popover is not None:
            self._due_popover.popdown()
        initial = None
        if self.task.due:
            try:
                initial = parse_due(self.task.due)
            except ValueError:
                initial = None
        pop = DuePopover(
            self.due_btn,
            initial,
            lambda value: self.controller.on_set_due(self.task.id, value),
        )
        self._due_popover = pop
        if hasattr(self.controller, "prepare_popover"):
            self.controller.prepare_popover(pop)
        pop.show_all()
        pop.popup()
