"""Popover for switching, adding, renaming, and deleting lists."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango

from sticky_todo.i18n import t
from sticky_todo.ui.widgets import icon_button


class ListPopover(Gtk.Popover):
    def __init__(self, relative, model, on_switch, on_add, on_rename, on_delete, on_color=None):
        super().__init__(relative_to=relative)
        self.model = model
        self.on_switch = on_switch
        self.on_add = on_add
        self.on_rename = on_rename
        self.on_delete = on_delete
        self.on_color = on_color
        self.add_entry: Gtk.Entry | None = None
        self.set_position(Gtk.PositionType.BOTTOM)
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.box.set_border_width(8)
        self.box.set_size_request(280, -1)
        self.add(self.box)

    def open_for(self, focus_add: bool = False) -> None:
        self._rebuild()
        self.show_all()
        self.popup()
        if focus_add and self.add_entry is not None:
            GLib.idle_add(self.add_entry.grab_focus)

    def _rebuild(self) -> None:
        for child in list(self.box.get_children()):
            self.box.remove(child)
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_propagate_natural_height(True)
        scrolled.set_max_content_height(220)
        scrolled.set_min_content_height(36)
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        only_one = len(self.model.data.lists) <= 1
        for todo in self.model.data.lists:
            inner.add(self._row(todo, only_one))
        scrolled.add(inner)
        self.box.add(scrolled)
        self.box.add(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
        add_row = Gtk.Box(spacing=6)
        self.add_entry = Gtk.Entry()
        self.add_entry.set_placeholder_text(t("new_list_placeholder"))
        self.add_entry.set_max_length(40)
        self.add_entry.set_hexpand(True)
        self.add_entry.connect("activate", lambda *_a: self._add())
        add_button = Gtk.Button.new_with_label(t("add"))
        add_button.connect("clicked", lambda *_a: self._add())
        add_row.add(self.add_entry)
        add_row.add(add_button)
        self.box.add(add_row)

    def _row(self, todo, only_one: bool) -> Gtk.Box:
        row = Gtk.Box(spacing=4)
        mark = Gtk.EventBox()
        mark.set_size_request(8, 8)
        mark.set_valign(Gtk.Align.CENTER)
        mark.get_style_context().add_class("list-mark")
        if todo.color:
            mark.get_style_context().add_class(f"mark-{todo.color}")
            mark.set_tooltip_text(t("list_color"))
        else:
            mark.set_opacity(0.28)
            mark.get_style_context().add_class("prio-none")
            mark.set_tooltip_text(t("list_color"))
        mark_click = Gtk.Button()
        mark_click.set_relief(Gtk.ReliefStyle.NONE)
        mark_click.set_tooltip_text(t("list_color"))
        mark_click.add(mark)
        mark_click.connect("clicked", lambda *_a, list_id=todo.id: self._color(list_id))
        name_button = Gtk.Button()
        name_button.set_relief(Gtk.ReliefStyle.NONE)
        name_button.set_hexpand(True)
        label = Gtk.Label()
        label.set_xalign(0)
        label.set_hexpand(True)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        if todo.id == self.model.data.active_list_id:
            label.set_markup(f"<b>{GLib.markup_escape_text(todo.name)}</b>")
        else:
            label.set_text(todo.name)
        name_button.add(label)
        name_button.connect("clicked", lambda *_a, list_id=todo.id: self._switch(list_id))
        open_count = sum(1 for task in todo.tasks if not task.done)
        count = Gtk.Label(label=str(open_count))
        count.get_style_context().add_class("muted")
        count.set_tooltip_text(t("list_count_tip", open=open_count, total=len(todo.tasks)))
        rename = icon_button("document-edit-symbolic", t("rename"))
        rename.connect("clicked", lambda *_a, list_id=todo.id: self._rename(list_id))
        delete = icon_button(
            "edit-delete-symbolic",
            t("keep_one_list") if only_one else t("delete_list"),
        )
        delete.set_sensitive(not only_one)
        delete.connect("clicked", lambda *_a, list_id=todo.id: self._delete(list_id))
        row.pack_start(mark_click, False, False, 0)
        row.pack_start(name_button, True, True, 0)
        row.pack_start(count, False, False, 0)
        row.pack_start(rename, False, False, 0)
        row.pack_start(delete, False, False, 0)
        return row

    def _color(self, list_id: str) -> None:
        if self.on_color is not None:
            self.on_color(list_id)

    def _switch(self, list_id: str) -> None:
        self.popdown()
        self.on_switch(list_id)

    def _add(self) -> None:
        if self.add_entry is None:
            return
        name = self.add_entry.get_text()
        if not name.strip():
            self.add_entry.grab_focus()
            return
        self.popdown()
        self.on_add(name)

    def _rename(self, list_id: str) -> None:
        self.popdown()
        self.on_rename(list_id)

    def _delete(self, list_id: str) -> None:
        self.popdown()
        self.on_delete(list_id)
