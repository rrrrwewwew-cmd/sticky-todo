"""Due-date and priority popovers."""

from __future__ import annotations

from datetime import datetime

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from sticky_todo.formatting import (
    format_due_key,
    next_monday,
    today_evening,
    tomorrow_evening,
)
from sticky_todo.i18n import priority_label, t
from sticky_todo.model import PRIORITIES


def _calendar_ymd(calendar: Gtk.Calendar) -> tuple[int, int, int]:
    date = calendar.get_date()
    if hasattr(date, "year"):
        return int(date.year), int(date.month) + 1, int(date.day)
    year, month, day = date
    return int(year), int(month) + 1, int(day)


class DuePopover(Gtk.Popover):
    def __init__(self, relative, initial: datetime | None, on_set):
        super().__init__(relative_to=relative)
        self.on_set = on_set
        self.set_position(Gtk.PositionType.BOTTOM)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(10)

        quick = Gtk.Box(spacing=6)
        for label, factory in (
            (t("today_btn"), today_evening),
            (t("tomorrow_btn"), tomorrow_evening),
            (t("next_monday"), next_monday),
        ):
            button = Gtk.Button.new_with_label(label)
            button.connect("clicked", self._quick, factory)
            quick.add(button)
        box.add(quick)

        self.calendar = Gtk.Calendar()
        options = Gtk.CalendarDisplayOptions.SHOW_HEADING | Gtk.CalendarDisplayOptions.SHOW_DAY_NAMES
        self.calendar.set_display_options(options)
        box.add(self.calendar)

        time_row = Gtk.Box(spacing=6)
        time_label = Gtk.Label(label=t("time"))
        self.hour = Gtk.SpinButton.new_with_range(0, 23, 1)
        self.minute = Gtk.SpinButton.new_with_range(0, 59, 1)
        for spin, page in ((self.hour, 6), (self.minute, 10)):
            spin.set_numeric(True)
            spin.set_wrap(True)
            spin.set_increments(1, page)
        time_row.add(time_label)
        time_row.add(self.hour)
        time_row.add(Gtk.Label(label=":"))
        time_row.add(self.minute)
        box.add(time_row)

        actions = Gtk.Box(spacing=6)
        clear = Gtk.Button.new_with_label(t("clear"))
        confirm = Gtk.Button.new_with_label(t("ok"))
        confirm.get_style_context().add_class("suggested-action")
        clear.connect("clicked", lambda *_a: self._apply(None))
        confirm.connect("clicked", lambda *_a: self._confirm())
        actions.pack_end(confirm, False, False, 0)
        actions.pack_end(clear, False, False, 0)
        box.add(actions)
        self.add(box)

        if initial is not None:
            self.calendar.select_month(initial.month - 1, initial.year)
            self.calendar.select_day(initial.day)
            self.hour.set_value(initial.hour)
            self.minute.set_value(initial.minute)
        else:
            self.hour.set_value(18)
            self.minute.set_value(0)

    def _quick(self, _button, factory) -> None:
        self._apply(factory(datetime.now()))

    def _confirm(self) -> None:
        year, month, day = _calendar_ymd(self.calendar)
        moment = datetime(year, month, day, int(self.hour.get_value()), int(self.minute.get_value()))
        self._apply(moment)

    def _apply(self, moment: datetime | None) -> None:
        self.popdown()
        if moment is None:
            self.on_set(None)
        else:
            self.on_set(format_due_key(moment))


class PriorityPopover(Gtk.Popover):
    def __init__(self, relative, current: str, on_set):
        super().__init__(relative_to=relative)
        self.set_position(Gtk.PositionType.BOTTOM)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.set_border_width(6)
        for key in ("high", "medium", "low", "none"):
            if key not in PRIORITIES:
                continue
            button = Gtk.Button()
            button.set_relief(Gtk.ReliefStyle.NONE)
            row = Gtk.Box(spacing=8)
            dot = Gtk.Label(label="●")
            dot.get_style_context().add_class(f"prio-text-{key}")
            label = Gtk.Label(label=priority_label(key))
            label.set_xalign(0)
            row.add(dot)
            row.add(label)
            button.add(row)
            if key == current:
                button.get_style_context().add_class("suggested-action")
            button.connect("clicked", self._choose, key, on_set)
            box.add(button)
        self.add(box)

    def _choose(self, _button, key: str, on_set) -> None:
        self.popdown()
        on_set(key)
