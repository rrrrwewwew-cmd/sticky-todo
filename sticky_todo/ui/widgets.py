"""Small GTK helpers shared by the sticky note widgets."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango

from sticky_todo.formatting import clean_text
from sticky_todo.i18n import t
from sticky_todo.model import TITLE_MAX


def pick_icon(*names: str) -> str:
    theme = Gtk.IconTheme.get_default()
    for name in names:
        if theme is not None and theme.has_icon(name):
            return name
    return names[-1]


def icon_button(icon_name: str, tooltip: str) -> Gtk.Button:
    button = Gtk.Button()
    button.set_image(Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.BUTTON))
    button.set_tooltip_text(tooltip)
    button.set_relief(Gtk.ReliefStyle.NONE)
    return button


def icon_image(*names: str) -> Gtk.Image:
    return Gtk.Image.new_from_icon_name(pick_icon(*names), Gtk.IconSize.BUTTON)


def apply_title_style(label: Gtk.Label, text: str, done: bool) -> None:
    label.set_text(text)
    if not done:
        label.set_attributes(None)
        return
    attrs = Pango.AttrList()
    strike = Pango.attr_strikethrough_new(True)
    strike.start_index = 0
    strike.end_index = len(text.encode("utf-8"))
    attrs.insert(strike)
    label.set_attributes(attrs)


def wrapped_label(text: str = "", xalign: float = 0) -> Gtk.Label:
    label = Gtk.Label(label=text)
    label.set_xalign(xalign)
    label.set_line_wrap(True)
    label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    return label


class InlineTitle(Gtk.Stack):
    """Label that turns into an entry when clicked."""

    def __init__(self, text: str, done: bool, on_commit, limit: int = TITLE_MAX):
        super().__init__()
        self.on_commit = on_commit
        self._limit = limit
        self._text = text
        self._editing = False
        self._dead = False
        self.set_hexpand(True)
        self.label = Gtk.Label()
        self.label.set_xalign(0)
        self.label.set_hexpand(True)
        self.label.set_ellipsize(Pango.EllipsizeMode.END)
        self.label.set_width_chars(8)
        apply_title_style(self.label, text, done)
        self.event = Gtk.EventBox()
        self.event.set_visible_window(False)
        self.event.set_tooltip_text(t("click_edit"))
        self.event.add(self.label)
        self.event.connect("button-press-event", self.start_edit)
        self.entry = Gtk.Entry()
        self.entry.set_hexpand(True)
        self.entry.set_max_length(limit)
        self.entry.connect("activate", lambda *_args: self._commit_now())
        self.entry.connect("key-press-event", self._on_key)
        self.entry.connect("focus-out-event", self._focus_out)
        self.add_named(self.event, "label")
        self.add_named(self.entry, "edit")
        self.connect("destroy", self._mark_dead)

    def set_title(self, text: str, done: bool) -> None:
        self._text = text
        apply_title_style(self.label, text, done)

    def start_edit(self, *_args):
        if self._dead:
            return True
        self._editing = True
        self.entry.set_text(self._text)
        self.set_visible_child_name("edit")
        self.entry.grab_focus()
        self.entry.select_region(0, -1)
        return True

    def _mark_dead(self, *_args) -> None:
        self._dead = True
        self._editing = False

    def _on_key(self, _entry, event) -> bool:
        if event.keyval == Gdk.KEY_Escape:
            self._cancel()
            return True
        if event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self._commit_now()
            return True
        return False

    def _focus_out(self, *_args) -> bool:
        if self._editing and not self._dead:
            GLib.idle_add(self._commit_now)
        return False

    def _cancel(self) -> None:
        self._editing = False
        self.entry.set_text(self._text)
        if not self._dead:
            self.set_visible_child_name("label")

    def _commit_now(self) -> bool:
        if self._dead or not self._editing:
            return False
        self._editing = False
        text = clean_text(self.entry.get_text(), self._limit)
        if text and text != self._text:
            self.on_commit(text)
            return False
        if not self._dead:
            self.set_visible_child_name("label")
        return False
