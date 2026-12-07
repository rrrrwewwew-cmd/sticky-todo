"""Sticky-note window: lists, tasks, search, and shortcuts."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango

from sticky_todo.formatting import clean_text, format_due, parse_due, short_text
from sticky_todo.i18n import get_language, lead_label, priority_label, set_language, t, theme_label
from sticky_todo.ics_import import evolution_tasks_dir, load_evolution_tasks
from sticky_todo.model import LIST_COLORS, TITLE_MAX, Task, TodoModel, today_remaining
from sticky_todo.reminders import LEAD_PRESETS
from sticky_todo.shortcuts_data import SHORTCUTS
from sticky_todo.store import Store
from sticky_todo.theming import THEME_MODES
from sticky_todo.ui.list_popover import ListPopover
from sticky_todo.ui.reorder import ReorderController
from sticky_todo.ui.task_row import TaskRow
from sticky_todo.session import should_hide_to_tray, status_notifier_host_present
from sticky_todo.ui.theme import ThemeController
from sticky_todo.ui.tray import tray_notice_text
from sticky_todo.ui.widgets import icon_image, wrapped_label
from sticky_todo.ui.windowing import apply_keep_above, is_x11_display, place_popup_above, style_popover

log = logging.getLogger(__name__)


@dataclass
class Notice:
    text: str
    key: str | None = None


class StickyWindow(Gtk.Window):
    def __init__(
        self,
        model: TodoModel,
        store: Store,
        *,
        tray_available: bool = False,
        notices: list[Notice] | None = None,
        on_quit=None,
        on_retranslate=None,
    ):
        set_language(model.data.settings.language)
        super().__init__(title=t("app_name"))
        self.model = model
        self.store = store
        self.tray_available = tray_available
        self.on_quit = on_quit
        self.on_retranslate = on_retranslate
        self.allow_close = False
        self._dead = False
        self._placed = False
        self._refreshing = False
        self._refresh_again = False
        self._geom_id = None
        self._undo = None
        self._undo_timer = None
        self._notices = list(notices or [])
        self._syncing_search = False
        self._filter_syncing = False
        self._in_open_search = False
        self._in_close_search = False
        self.query = ""
        self.status_filter = "all"
        self.priority_filter = "all"
        self.reorder: ReorderController | None = None
        self._popover_holds = 0

        self.set_role("sticky-note")
        state = model.data.window
        if state.collapsed:
            self.set_default_size(240, 48)
            self.set_size_request(220, 36)
            self.get_style_context().add_class("collapsed")
        else:
            self.set_default_size(state.width, state.height)
            self.set_size_request(320, 400)
        self.get_style_context().add_class("sticky-note")
        self.theme = ThemeController(self, self._theme_mode)

        self._build()
        self._show_next_notice()
        self.refresh(restore_scroll=False)
        self.apply_pin()
        self.connect("delete-event", self._on_delete)
        self.connect("configure-event", self._on_configure)
        self.connect("key-press-event", self.on_key)
        self.connect("destroy", self._on_destroy)

    def _theme_mode(self) -> str:
        return self.model.data.settings.theme

    def _build(self) -> None:
        self.header = Gtk.HeaderBar()
        self.header.set_show_close_button(True)
        self.header.set_decoration_layout(":minimize,close")
        self._build_header_contents()
        self.set_titlebar(self.header)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        root.add(self._build_banner())
        root.add(self._build_search())
        root.add(self._build_filters())
        self.body_overlay = self._build_body()
        root.pack_start(self.body_overlay, True, True, 0)
        root.add(self._build_add_bar())
        self.add(root)
        if self.model.data.window.collapsed:
            self._apply_collapsed_widgets()

    def _build_header_contents(self) -> None:
        self.pin_btn = Gtk.ToggleButton()
        self.pin_btn.set_image(icon_image("view-pin-symbolic", "starred-symbolic"))
        self.pin_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.pin_btn.set_active(self.model.data.window.pinned)
        self._pin_handler = self.pin_btn.connect("toggled", self._on_pin_toggled)

        self.collapse_btn = Gtk.Button()
        self.collapse_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.collapse_btn.set_image(icon_image("pan-down-symbolic", "go-down-symbolic"))
        self.collapse_btn.connect("clicked", lambda *_a: self.toggle_collapsed())

        self.list_btn = Gtk.Button()
        self.list_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.list_btn.get_style_context().add_class("flat-title")
        title_box = Gtk.Box(spacing=4)
        self.list_mark = Gtk.EventBox()
        self.list_mark.set_size_request(8, 8)
        self.list_mark.set_valign(Gtk.Align.CENTER)
        self.list_mark.set_no_show_all(True)
        self.list_mark.get_style_context().add_class("list-mark")
        self.list_label = Gtk.Label()
        self.list_label.set_ellipsize(Pango.EllipsizeMode.END)
        self.list_label.set_max_width_chars(14)
        self.list_label.set_width_chars(2)
        self.count_label = Gtk.Label()
        self.count_label.get_style_context().add_class("count-pill")
        self.list_arrow = icon_image("pan-down-symbolic", "go-down-symbolic")
        title_box.add(self.list_mark)
        title_box.add(self.list_label)
        title_box.add(self.count_label)
        title_box.add(self.list_arrow)
        self.list_btn.add(title_box)
        self.list_popover = ListPopover(
            self.list_btn,
            self.model,
            on_switch=self.switch_list,
            on_add=self.add_list,
            on_rename=self.rename_list_dialog,
            on_delete=self.delete_list_dialog,
            on_color=self.cycle_list_color,
        )
        self.prepare_popover(self.list_popover)
        self.list_btn.connect("clicked", self._on_list_button)

        self.search_btn = Gtk.ToggleButton()
        self.search_btn.set_image(icon_image("edit-find-symbolic", "system-search-symbolic"))
        self.search_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.search_btn.set_tooltip_text(t("search_tip"))
        self.search_btn.connect("toggled", self._on_search_toggled)

        self.menu_btn = Gtk.MenuButton()
        self.menu_btn.set_image(icon_image("open-menu-symbolic", "view-more-symbolic"))
        self.menu_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.menu_btn.set_tooltip_text(t("menu"))
        self.menu_popover = self._build_menu()
        self.menu_btn.set_popover(self.menu_popover)

        self.header.pack_start(self.pin_btn)
        self.header.pack_start(self.collapse_btn)
        self.header.set_custom_title(self.list_btn)
        self.header.pack_end(self.menu_btn)
        self.header.pack_end(self.search_btn)

    def _build_menu(self) -> Gtk.Popover:
        popover = Gtk.Popover()
        popover.set_position(Gtk.PositionType.BOTTOM)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.set_border_width(8)
        box.set_size_request(240, -1)

        def item(label, callback):
            button = Gtk.Button.new_with_label(label)
            button.set_relief(Gtk.ReliefStyle.NONE)
            child = button.get_child()
            if isinstance(child, Gtk.Label):
                child.set_xalign(0)
            button.connect("clicked", callback)
            box.add(button)
            return button

        self._menu_new = item(t("new_list"), self._menu_new_list)
        self._menu_rename = item(t("rename_list"), self._menu_rename)
        self.delete_list_btn = item(t("delete_list_menu"), self._menu_delete)
        box.add(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

        self._lead_caption = Gtk.Label(label=t("lead"))
        self._lead_caption.set_xalign(0)
        self._lead_caption.get_style_context().add_class("muted")
        box.add(self._lead_caption)
        self.lead_combo = Gtk.ComboBoxText()
        current_lead = self.model.data.settings.remind_lead_minutes
        known = False
        for minutes, label in LEAD_PRESETS:
            self.lead_combo.append(str(minutes), lead_label(minutes))
            if minutes == current_lead:
                known = True
        if not known:
            self.lead_combo.append(str(current_lead), lead_label(current_lead))
        self.lead_combo.set_active_id(str(current_lead))
        self._lead_handler = self.lead_combo.connect("changed", self._on_lead_changed)
        box.add(self.lead_combo)

        self._theme_caption = Gtk.Label(label=t("appearance"))
        self._theme_caption.set_xalign(0)
        self._theme_caption.get_style_context().add_class("muted")
        box.add(self._theme_caption)
        self.theme_combo = Gtk.ComboBoxText()
        for mode in THEME_MODES:
            self.theme_combo.append(mode, theme_label(mode))
        self.theme_combo.set_active_id(self.model.data.settings.theme)
        self._theme_handler = self.theme_combo.connect("changed", self._on_theme_changed)
        box.add(self.theme_combo)

        self._lang_caption = Gtk.Label(label=t("language"))
        self._lang_caption.set_xalign(0)
        self._lang_caption.get_style_context().add_class("muted")
        box.add(self._lang_caption)
        self.lang_combo = Gtk.ComboBoxText()
        self.lang_combo.append("zh_CN", "简体中文")
        self.lang_combo.append("en", "English")
        self.lang_combo.set_active_id(get_language())
        self._lang_handler = self.lang_combo.connect("changed", self._on_language_changed)
        box.add(self.lang_combo)

        self.show_on_start_check = Gtk.CheckButton.new_with_label(t("show_on_start"))
        self.show_on_start_check.set_active(self.model.data.settings.show_on_start)
        self._start_handler = self.show_on_start_check.connect("toggled", self._on_show_on_start)
        box.add(self.show_on_start_check)
        box.add(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
        self._menu_import = item(t("import_gnome"), self._menu_import_gnome)
        self._menu_shortcuts_btn = item(t("shortcuts"), self._menu_shortcuts)
        self._menu_quit = item(t("quit"), self._menu_quit)
        popover.add(box)
        box.show_all()
        self.prepare_popover(popover)
        popover.connect("show", self._sync_menu)
        return popover

    def _build_banner(self) -> Gtk.Revealer:
        self.banner = Gtk.Revealer()
        box = Gtk.Box(spacing=6)
        box.set_margin_start(8)
        box.set_margin_end(8)
        box.set_margin_top(6)
        box.get_style_context().add_class("banner")
        self.banner_label = wrapped_label()
        self.banner_label.set_hexpand(True)
        close = Gtk.Button()
        close.set_image(icon_image("window-close-symbolic", "edit-delete-symbolic"))
        close.set_relief(Gtk.ReliefStyle.NONE)
        close.set_tooltip_text(t("close"))
        close.connect("clicked", self._dismiss_banner)
        box.add(self.banner_label)
        box.add(close)
        self.banner.add(box)
        return self.banner

    def _build_search(self) -> Gtk.Revealer:
        self.search_revealer = Gtk.Revealer()
        box = Gtk.Box()
        box.set_margin_start(8)
        box.set_margin_end(8)
        box.set_margin_top(6)
        self.search_entry = Gtk.Entry()
        self.search_entry.set_placeholder_text(t("search_placeholder"))
        self.search_entry.set_hexpand(True)
        self.search_entry.set_icon_from_icon_name(Gtk.EntryIconPosition.PRIMARY, "edit-find-symbolic")
        self.search_entry.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY, "edit-clear-symbolic")
        self.search_entry.connect("changed", self._on_search_changed)
        self.search_entry.connect("icon-press", self._on_search_icon)
        self.search_entry.connect("key-press-event", self._on_search_key)
        box.add(self.search_entry)
        self.search_revealer.add(box)
        return self.search_revealer

    def _build_filters(self) -> Gtk.Box:
        self.filter_box = Gtk.Box(spacing=4)
        self.filter_box.set_margin_start(8)
        self.filter_box.set_margin_end(8)
        self.filter_box.set_margin_top(6)
        self.filter_box.set_margin_bottom(2)
        self.filter_buttons = {}
        for key, label_key in (
            ("all", "filter_all"),
            ("active", "filter_active"),
            ("today", "filter_today"),
            ("scheduled", "filter_scheduled"),
            ("done", "filter_done"),
            ("overdue", "filter_overdue"),
        ):
            label = t(label_key)
            button = Gtk.ToggleButton(label=label)
            button._i18n_key = label_key
            button.get_style_context().add_class("chip")
            button.set_active(key == "all")
            button.connect("toggled", self._on_filter_toggled, key)
            self.filter_box.add(button)
            self.filter_buttons[key] = button
        self.priority_filter_btn = Gtk.Button.new_with_label(t("priority"))
        self.priority_filter_btn.get_style_context().add_class("chip")
        self.priority_filter_btn.set_tooltip_text(t("priority_tip"))
        self.priority_filter_btn.connect("clicked", self._open_priority_filter)
        self.filter_box.pack_end(self.priority_filter_btn, False, False, 0)
        return self.filter_box

    def _build_body(self) -> Gtk.Overlay:
        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.listbox.set_activate_on_single_click(False)
        self.scrolled = Gtk.ScrolledWindow()
        self.scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scrolled.set_hexpand(True)
        self.scrolled.set_vexpand(True)
        self.scrolled.add(self.listbox)

        self.empty_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.empty_box.set_valign(Gtk.Align.CENTER)
        self.empty_box.set_halign(Gtk.Align.CENTER)
        self.empty_box.set_margin_start(24)
        self.empty_box.set_margin_end(24)
        self.empty_title = Gtk.Label()
        self.empty_title.get_style_context().add_class("empty-title")
        self.empty_hint = wrapped_label()
        self.empty_hint.set_justify(Gtk.Justification.CENTER)
        self.empty_hint.set_xalign(0.5)
        self.empty_hint.set_max_width_chars(18)
        self.empty_hint.get_style_context().add_class("muted")
        self.empty_box.add(self.empty_title)
        self.empty_box.add(self.empty_hint)

        self.stack = Gtk.Stack()
        self.stack.set_hexpand(True)
        self.stack.set_vexpand(True)
        self.stack.add_named(self.scrolled, "list")
        self.stack.add_named(self.empty_box, "empty")

        self.toast = Gtk.Revealer()
        self.toast.set_transition_type(Gtk.RevealerTransitionType.SLIDE_UP)
        toast_box = Gtk.Box(spacing=8)
        toast_box.get_style_context().add_class("toast-box")
        self.toast_label = Gtk.Label()
        self.toast_label.set_xalign(0)
        self.undo_btn = Gtk.Button.new_with_label(t("undo"))
        self.undo_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.undo_btn.connect("clicked", self.do_undo)
        toast_box.add(self.toast_label)
        toast_box.add(self.undo_btn)
        self.toast.add(toast_box)
        self.toast.set_halign(Gtk.Align.CENTER)
        self.toast.set_valign(Gtk.Align.END)
        self.toast.set_margin_bottom(8)
        self.toast.set_margin_start(8)
        self.toast.set_margin_end(8)
        overlay = Gtk.Overlay()
        overlay.set_hexpand(True)
        overlay.set_vexpand(True)
        overlay.add(self.stack)
        overlay.add_overlay(self.toast)
        return overlay

    def _build_add_bar(self) -> Gtk.Box:
        self.add_bar = Gtk.Box(spacing=6)
        self.add_bar.get_style_context().add_class("add-bar")
        self.add_entry = Gtk.Entry()
        self.add_entry.set_placeholder_text(t("add_placeholder"))
        self.add_entry.set_hexpand(True)
        self.add_entry.set_max_length(TITLE_MAX)
        self.add_entry.connect("activate", lambda *_a: self.commit_new_task())
        self.add_button = Gtk.Button.new_with_label(t("add"))
        add_button = self.add_button
        add_button.get_style_context().add_class("suggested")
        add_button.connect("clicked", lambda *_a: self.commit_new_task())
        self.add_bar.add(self.add_entry)
        self.add_bar.add(add_button)
        return self.add_bar

    # --- presentation -------------------------------------------------

    def reveal(self) -> None:
        self.show_all()
        self._apply_collapsed_widgets()
        self._sync_header_mode()
        if not self._placed:
            self._placed = True
            self._place_initial()
        self.present()
        self.apply_pin()

    def apply_pin(self) -> None:
        pinned = bool(self.model.data.window.pinned)
        apply_keep_above(self, pinned)
        self.pin_btn.handler_block(self._pin_handler)
        self.pin_btn.set_active(pinned)
        self.pin_btn.handler_unblock(self._pin_handler)
        context = self.pin_btn.get_style_context()
        if pinned:
            context.add_class("pinned")
            self.pin_btn.set_tooltip_text(t("unpin"))
        else:
            context.remove_class("pinned")
            self.pin_btn.set_tooltip_text(t("pin_tip"))

    def toggle_pin(self) -> None:
        self.model.data.window.pinned = not self.model.data.window.pinned
        self.save()
        self.apply_pin()

    def _on_pin_toggled(self, button) -> None:
        self.model.data.window.pinned = button.get_active()
        self.save()
        self.apply_pin()

    def _place_initial(self) -> None:
        if not is_x11_display():
            return
        state = self.model.data.window
        if state.collapsed and state.chip_x is not None and state.chip_y is not None:
            self.move(int(state.chip_x), int(state.chip_y))
            return
        if state.x is not None and state.y is not None:
            self.move(int(state.x), int(state.y))
            return
        display = Gdk.Display.get_default()
        if display is None:
            return
        monitor = None
        getter = getattr(display, "get_primary_monitor", None)
        if getter is not None:
            try:
                monitor = getter()
            except Exception:
                monitor = None
        if monitor is None:
            try:
                if display.get_n_monitors() > 0:
                    monitor = display.get_monitor(0)
            except Exception:
                monitor = None
        if monitor is None:
            return
        geo = monitor.get_geometry()
        self.move(geo.x + max(0, geo.width - state.width - 36), geo.y + 48)

    def save(self) -> None:
        if self._dead:
            return
        try:
            self.store.save(self.model.data)
        except OSError as exc:
            log.error("保存失败: %s", exc)
            self.flash_message(t("save_failed"))

    def save_geometry(self) -> None:
        if self._dead or not self.get_realized():
            return
        state = self.model.data.window
        if state.collapsed:
            if is_x11_display():
                x, y = self.get_position()
                state.chip_x = int(x)
                state.chip_y = int(y)
            self.save()
            return
        width, height = self.get_size()
        if width < 100 or height < 100:
            return
        state.width = int(width)
        state.height = int(height)
        if is_x11_display():
            x, y = self.get_position()
            state.x = int(x)
            state.y = int(y)
        self.save()

    def request_quit(self) -> None:
        self.save_geometry()
        if self.on_quit is not None:
            self.on_quit()
        else:
            self.allow_close = True
            self.destroy()

    def _can_hide_to_tray(self) -> bool:
        if self.allow_close or not self.tray_available:
            return False
        return should_hide_to_tray(
            tray_available=True,
            allow_close=False,
            host_present=status_notifier_host_present(),
        )

    def request_hide(self) -> None:
        self.save_geometry()
        if self._can_hide_to_tray():
            self.hide()
        else:
            self.iconify()

    def _apply_collapsed_widgets(self) -> None:
        collapsed = bool(self.model.data.window.collapsed)
        for widget in (self.search_revealer, self.filter_box, self.body_overlay, self.add_bar, self.search_btn, self.menu_btn):
            widget.set_visible(not collapsed)
        if collapsed:
            self.banner.set_visible(False)
            self.get_style_context().add_class("collapsed")
            self.header.set_decoration_layout(":close")
        else:
            self.get_style_context().remove_class("collapsed")
            self.header.set_decoration_layout(":minimize,close")
            self.set_size_request(320, 400)
            if self._notices:
                self.banner.set_visible(True)

    def _sync_header_mode(self) -> None:
        collapsed = bool(self.model.data.window.collapsed)
        self.list_arrow.set_visible(not collapsed)
        self.count_label.set_visible(not collapsed)
        self.collapse_btn.set_tooltip_text(t("expand_chip") if collapsed else t("collapse_chip"))
        icon = "go-up-symbolic" if collapsed else "pan-down-symbolic"
        self.collapse_btn.set_image(icon_image(icon, "go-up-symbolic" if collapsed else "go-down-symbolic"))
        if collapsed:
            # Ask for enough width that “今天 12” / “Today 12” is not ellipsized away.
            self.list_label.set_width_chars(8)
            self.list_label.set_max_width_chars(16)
            self.list_label.set_ellipsize(Pango.EllipsizeMode.NONE)
        else:
            self.list_label.set_width_chars(2)
            self.list_label.set_max_width_chars(14)
            self.list_label.set_ellipsize(Pango.EllipsizeMode.END)
        self._sync_list_mark(self.model.active_list())

    def _sync_list_mark(self, todo) -> None:
        context = self.list_mark.get_style_context()
        for color in LIST_COLORS:
            context.remove_class(f"mark-{color}")
        context.remove_class("prio-none")
        if self.model.data.window.collapsed or not todo.color:
            self.list_mark.hide()
            return
        context.add_class(f"mark-{todo.color}")
        self.list_mark.show()

    def _on_list_button(self, *_args) -> None:
        if self.model.data.window.collapsed:
            self.expand()
            return
        self.list_popover.open_for(False)

    def toggle_collapsed(self) -> None:
        if self.model.data.window.collapsed:
            self.expand()
        else:
            self.collapse()

    def collapse(self) -> None:
        state = self.model.data.window
        if state.collapsed or self._dead:
            return
        if self.get_realized():
            width, height = self.get_size()
            if width >= 100 and height >= 100:
                state.width = int(width)
                state.height = int(height)
            if is_x11_display():
                x, y = self.get_position()
                state.x = int(x)
                state.y = int(y)
        state.collapsed = True
        self._apply_collapsed_widgets()
        self._sync_header_mode()
        self._sync_count(self.model.active_list())
        # Resize after the hidden rows drop out of the layout, so the header
        # buttons are not squeezed to a negative width.
        GLib.idle_add(self._finish_collapse)

    def _finish_collapse(self) -> bool:
        if self._dead or not self.model.data.window.collapsed:
            return False
        _minimum, header_height = self.header.get_preferred_height()
        label_width = self.list_label.get_preferred_width()[1]
        width = max(220, label_width + 150)
        height = max(int(header_height) + 2, 36)
        self.set_size_request(200, 36)
        self.resize(width, height)
        state = self.model.data.window
        if is_x11_display() and state.chip_x is not None and state.chip_y is not None:
            self.move(int(state.chip_x), int(state.chip_y))
        self.save()
        self.apply_pin()
        return False

    def expand(self) -> None:
        state = self.model.data.window
        if not state.collapsed or self._dead:
            return
        if self.get_realized() and is_x11_display():
            x, y = self.get_position()
            state.chip_x = int(x)
            state.chip_y = int(y)
        state.collapsed = False
        self.show_all()
        self._apply_collapsed_widgets()
        self._sync_header_mode()
        self.set_default_size(state.width, state.height)
        self.resize(state.width, state.height)
        if is_x11_display() and state.x is not None and state.y is not None:
            self.move(int(state.x), int(state.y))
        self.apply_pin()
        self.refresh(restore_scroll=False)
        GLib.idle_add(self._finish_expand)

    def _finish_expand(self) -> bool:
        if self._dead or self.model.data.window.collapsed:
            return False
        state = self.model.data.window
        self.set_default_size(state.width, state.height)
        self.resize(state.width, state.height)
        return False

    def cycle_list_color(self, list_id: str) -> None:
        try:
            self.model.cycle_list_color(list_id)
        except KeyError:
            return
        self.save()
        self._sync_list_mark(self.model.active_list())
        if self.list_popover.get_visible():
            self.list_popover._rebuild()
            self.list_popover.show_all()

    def on_set_notes(self, task_id: str, notes: str) -> None:
        from sticky_todo.model import clean_notes

        try:
            task = self.model.get_task(self.model.active_list().id, task_id)
        except KeyError:
            return
        cleaned = clean_notes(notes)
        if task.notes == cleaned:
            return
        task.notes = cleaned
        self.save()
        self.refresh()

    def on_set_recurrence(self, task_id: str, recurrence: str | None) -> None:
        try:
            self.model.set_task_recurrence(self.model.active_list().id, task_id, recurrence)
        except (KeyError, ValueError) as exc:
            if isinstance(exc, ValueError):
                self.flash_message(str(exc))
            return
        self.save()
        self.refresh()

    def _on_language_changed(self, combo) -> None:
        value = combo.get_active_id()
        if value not in ("zh_CN", "en"):
            return
        if value == self.model.data.settings.language and value == get_language():
            return
        self.model.data.settings.language = value
        set_language(value)
        self.save()
        self.retranslate()

    def retranslate(self) -> None:
        set_language(self.model.data.settings.language)
        self.set_title(t("app_name"))
        self.search_btn.set_tooltip_text(t("search_tip"))
        self.menu_btn.set_tooltip_text(t("menu"))
        self._menu_new.set_label(t("new_list"))
        self._menu_rename.set_label(t("rename_list"))
        self.delete_list_btn.set_label(t("delete_list_menu"))
        self._lead_caption.set_text(t("lead"))
        self._theme_caption.set_text(t("appearance"))
        self._lang_caption.set_text(t("language"))
        self.show_on_start_check.set_label(t("show_on_start"))
        self._menu_import.set_label(t("import_gnome"))
        self._menu_shortcuts_btn.set_label(t("shortcuts"))
        self._menu_quit.set_label(t("quit"))
        self.search_entry.set_placeholder_text(t("search_placeholder"))
        self.add_entry.set_placeholder_text(t("add_placeholder"))
        self.add_button.set_label(t("add"))
        self.undo_btn.set_label(t("undo"))
        self.priority_filter_btn.set_tooltip_text(t("priority_tip"))
        for key, button in self.filter_buttons.items():
            button.set_label(t(getattr(button, "_i18n_key", "filter_all")))
        self._refill_lead_combo()
        self.theme_combo.handler_block(self._theme_handler)
        try:
            theme_id = self.model.data.settings.theme
            self.theme_combo.remove_all()
            for mode in THEME_MODES:
                self.theme_combo.append(mode, theme_label(mode))
            self.theme_combo.set_active_id(theme_id)
        finally:
            self.theme_combo.handler_unblock(self._theme_handler)
        self.apply_pin()
        self._sync_header_mode()
        self._show_next_notice()
        self.refresh()
        if self.on_retranslate is not None:
            self.on_retranslate()

    def _refill_lead_combo(self) -> None:
        current = str(self.model.data.settings.remind_lead_minutes)
        self.lead_combo.handler_block(self._lead_handler)
        try:
            self.lead_combo.remove_all()
            known = False
            for minutes, _label in LEAD_PRESETS:
                self.lead_combo.append(str(minutes), lead_label(minutes))
                if str(minutes) == current:
                    known = True
            if not known:
                self.lead_combo.append(current, lead_label(int(current)))
            self.lead_combo.set_active_id(current)
        finally:
            self.lead_combo.handler_unblock(self._lead_handler)

    def _menu_import_gnome(self, *_args) -> None:
        self.menu_popover.popdown()
        self.import_gnome_tasks()

    def import_gnome_tasks(self) -> None:
        directory = evolution_tasks_dir()
        found = load_evolution_tasks(directory)
        if not found:
            self.inform(t("import_title"), t("import_none", path=str(directory)))
            return
        name = t("imported_list")
        count = self.model.import_external_tasks(name, found)
        self.save()
        self.refresh(restore_scroll=False)
        self.inform(t("import_title"), t("import_done", n=count, name=name))

    def inform(self, title: str, message: str) -> None:
        dialog = Gtk.MessageDialog(
            transient_for=self,
            modal=True,
            destroy_with_parent=True,
            message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.NONE,
            text=title,
        )
        dialog.format_secondary_text(message)
        dialog.add_button(t("ok"), Gtk.ResponseType.OK)
        dialog.run()
        dialog.destroy()

    # --- lists and tasks ----------------------------------------------

    def refresh(
        self,
        scroll_task_id: str | None = None,
        flash_id: str | None = None,
        focus_subtask: str | None = None,
        restore_scroll: bool = True,
    ) -> None:
        if self._dead:
            return
        if self._refreshing:
            self._refresh_again = True
            return
        self._refreshing = True
        try:
            while True:
                self._refresh_again = False
                self._refresh_impl(scroll_task_id, flash_id, focus_subtask, restore_scroll)
                if not self._refresh_again:
                    break
                scroll_task_id = None
                flash_id = None
                focus_subtask = None
        finally:
            self._refreshing = False

    def _refresh_impl(self, scroll_task_id, flash_id, focus_subtask, restore_scroll) -> None:
        self._close_row_popovers()
        todo = self.model.active_list()
        self.list_label.set_text(todo.name)
        self.list_btn.set_tooltip_text(t("list_tip", name=todo.name))
        self._sync_header_mode()
        self._sync_count(todo)
        self._sync_filter_buttons()
        self._sync_priority_button()
        self._sync_search_style()
        self._sync_menu()
        now = datetime.now()
        tasks = self.model.visible_tasks(
            todo.id,
            query=self.query,
            status=self.status_filter,
            priority=self.priority_filter,
            now=now,
        )
        adjustment = self.scrolled.get_vadjustment()
        previous = adjustment.get_value()
        for child in list(self.listbox.get_children()):
            self.listbox.remove(child)
            child.destroy()
        reorderable = not self.filters_active()
        self.reorder = ReorderController(self.listbox, self._on_task_reorder)
        if not tasks:
            self._set_empty_message()
            self.stack.set_visible_child_name("empty")
        else:
            self.stack.set_visible_child_name("list")
            needle = self.query.casefold().strip()
            for task in tasks:
                force = bool(needle) and needle not in task.title.casefold() and any(
                    needle in sub.title.casefold() for sub in task.subtasks
                )
                row = TaskRow(
                    task,
                    self,
                    reorderable=reorderable,
                    force_expand=force,
                    reorder=self.reorder,
                    now=now,
                )
                self.listbox.add(row)
            self.listbox.show_all()
        if flash_id:
            self._flash(flash_id)
        if scroll_task_id:
            GLib.timeout_add(30, self._scroll_to, scroll_task_id)
        elif restore_scroll:
            GLib.timeout_add(30, self._restore_scroll, previous)
        if focus_subtask:
            GLib.timeout_add(30, self._focus_subtask, focus_subtask)

    def _sync_count(self, todo) -> None:
        if self.model.data.window.collapsed:
            count = today_remaining(self.model.data, datetime.now())
            self.list_label.set_text(t("chip_today", n=count))
            self.count_label.set_text("")
            self.count_label.set_tooltip_text("")
            self.list_btn.set_tooltip_text(t("expand_chip"))
            return
        open_count = sum(1 for task in todo.tasks if not task.done)
        if not todo.tasks:
            self.count_label.set_text("")
            self.count_label.set_tooltip_text("")
        elif open_count:
            self.count_label.set_text(str(open_count))
            self.count_label.set_tooltip_text(t("open_count", n=open_count))
        else:
            self.count_label.set_text(t("all_done"))
            self.count_label.set_tooltip_text(t("all_done_tip"))

    def _set_empty_message(self) -> None:
        if self.filters_active():
            self.empty_title.set_text(t("empty_filter_title"))
            self.empty_hint.set_text(t("empty_filter_hint"))
        else:
            self.empty_title.set_text(t("empty_title"))
            self.empty_hint.set_text(t("empty_hint"))

    def _scroll_to(self, task_id: str) -> bool:
        if self._dead:
            return False
        for row in self.listbox.get_children():
            if getattr(row, "task_id", None) == task_id:
                y = row.get_allocation().y
                self.scrolled.get_vadjustment().set_value(max(0, y - 8))
                break
        return False

    def _restore_scroll(self, value: float) -> bool:
        if self._dead:
            return False
        adjustment = self.scrolled.get_vadjustment()
        limit = max(0, adjustment.get_upper() - adjustment.get_page_size())
        adjustment.set_value(min(value, limit))
        return False

    def _focus_subtask(self, task_id: str) -> bool:
        if self._dead:
            return False
        for row in self.listbox.get_children():
            if getattr(row, "task_id", None) == task_id and hasattr(row, "focus_sub_entry"):
                row.focus_sub_entry()
                break
        return False

    def _flash(self, task_id: str) -> None:
        for row in self.listbox.get_children():
            if getattr(row, "task_id", None) == task_id:
                row.get_style_context().add_class("flash")
                GLib.timeout_add_seconds(2, self._clear_flash, row)
                break

    def _clear_flash(self, row) -> bool:
        if row.get_parent() is not None:
            row.get_style_context().remove_class("flash")
        return False

    def filters_active(self) -> bool:
        return bool(self.query.strip()) or self.status_filter != "all" or self.priority_filter != "all"

    def commit_new_task(self) -> None:
        title = clean_text(self.add_entry.get_text(), TITLE_MAX)
        if not title:
            self.add_entry.grab_focus()
            return
        list_id = self.model.active_list().id
        try:
            task = self.model.add_task(list_id, title)
        except ValueError as exc:
            self.flash_message(str(exc))
            return
        self.add_entry.set_text("")
        self.save()
        visible = self.model.visible_tasks(
            list_id,
            query=self.query,
            status=self.status_filter,
            priority=self.priority_filter,
        )
        if not any(item.id == task.id for item in visible):
            self._reset_filters()
        self.refresh(scroll_task_id=task.id, restore_scroll=False)
        self.add_entry.grab_focus()

    def focus_new_task(self) -> None:
        self._popdown_floating()
        self.add_entry.grab_focus()
        self.add_entry.set_position(-1)

    def focus_task(self, list_id: str, task_id: str) -> None:
        if self.model.data.window.collapsed:
            self.expand()
        if any(item.id == list_id for item in self.model.data.lists):
            self.model.set_active(list_id)
        self._reset_filters()
        self.refresh(scroll_task_id=task_id, flash_id=task_id, restore_scroll=False)
        self.select_task(task_id)

    def select_task(self, task_id: str) -> None:
        for row in self.listbox.get_children():
            if getattr(row, "task_id", None) == task_id:
                self.listbox.select_row(row)
                return

    def selected_task_id(self) -> str | None:
        row = self.listbox.get_selected_row()
        if row is None:
            return None
        return getattr(row, "task_id", None)

    def on_select_task(self, task_id: str) -> None:
        self.select_task(task_id)

    def on_toggle_done(self, task_id: str, done: bool) -> None:
        try:
            rolled = self.model.set_task_done(self.model.active_list().id, task_id, done, now=datetime.now())
        except KeyError:
            return
        self.save()
        self.refresh()
        self.select_task(task_id)
        if rolled:
            self.flash_message(t("rolled_to", when=format_due(parse_due(rolled), datetime.now())))

    def on_edit_title(self, task_id: str, title: str) -> None:
        try:
            self.model.update_task_title(self.model.active_list().id, task_id, title)
        except ValueError as exc:
            self.flash_message(str(exc))
            self.refresh()
            return
        except KeyError:
            return
        self.save()
        self.refresh()

    def on_delete_task(self, task_id: str) -> None:
        list_id = self.model.active_list().id
        try:
            index = self.model.task_index(list_id, task_id)
            task = self.model.get_task(list_id, task_id)
        except KeyError:
            return
        snapshot = task.to_dict()
        title = task.title
        self.model.delete_task(list_id, task_id)
        self.save()
        self.refresh()
        tasks = self.model.active_list().tasks
        if tasks:
            self.select_task(tasks[min(index, len(tasks) - 1)].id)

        def restore(list_id=list_id, snapshot=snapshot, index=index):
            self.model.insert_task(list_id, Task.from_dict(snapshot), index)

        self.show_undo(t("deleted", title=short_text(title)), restore)

    def on_set_priority(self, task_id: str, priority: str) -> None:
        try:
            self.model.set_task_priority(self.model.active_list().id, task_id, priority)
        except ValueError as exc:
            self.flash_message(str(exc))
            return
        except KeyError:
            return
        self.save()
        self.refresh()

    def on_set_due(self, task_id: str, due: str | None) -> None:
        try:
            self.model.set_task_due(self.model.active_list().id, task_id, due)
        except ValueError as exc:
            self.flash_message(str(exc))
            return
        except KeyError:
            return
        self.save()
        self.refresh()

    def on_set_expanded(self, task_id: str, expanded: bool) -> None:
        try:
            self.model.set_task_expanded(self.model.active_list().id, task_id, expanded)
        except KeyError:
            return
        self.save()

    def on_add_subtask(self, task_id: str, title: str) -> None:
        try:
            self.model.add_subtask(self.model.active_list().id, task_id, title)
        except ValueError as exc:
            self.flash_message(str(exc))
            return
        except KeyError:
            return
        self.save()
        self.refresh(focus_subtask=task_id)

    def on_toggle_subtask(self, task_id: str, sub_id: str, done: bool) -> None:
        try:
            self.model.set_subtask_done(self.model.active_list().id, task_id, sub_id, done)
        except KeyError:
            return
        self.save()
        self.refresh()

    def on_edit_subtask(self, task_id: str, sub_id: str, title: str) -> None:
        try:
            self.model.update_subtask_title(self.model.active_list().id, task_id, sub_id, title)
        except ValueError as exc:
            self.flash_message(str(exc))
            self.refresh()
            return
        except KeyError:
            return
        self.save()
        self.refresh()

    def on_delete_subtask(self, task_id: str, sub_id: str) -> None:
        list_id = self.model.active_list().id
        try:
            index = self.model.subtask_index(list_id, task_id, sub_id)
            removed = self.model.delete_subtask(list_id, task_id, sub_id)
        except KeyError:
            return
        snapshot = removed.to_dict()
        title = removed.title
        self.save()
        self.refresh()

        def restore(list_id=list_id, task_id=task_id, snapshot=snapshot, index=index):
            from sticky_todo.model import Subtask

            self.model.insert_subtask(list_id, task_id, Subtask.from_dict(snapshot), index)

        self.show_undo(t("deleted_sub", title=short_text(title)), restore)

    def on_reorder_subtask(self, task_id: str, sub_id: str, insert_at: int) -> None:
        try:
            self.model.reorder_subtask(self.model.active_list().id, task_id, sub_id, insert_at)
        except (KeyError, ValueError):
            return
        self.save()
        self.refresh()

    def _on_task_reorder(self, row, insert_at: int) -> None:
        if self.filters_active():
            return
        task_id = getattr(row, "task_id", None)
        if not task_id:
            return
        try:
            self.model.reorder_task(self.model.active_list().id, task_id, insert_at)
        except (KeyError, ValueError):
            return
        self.save()
        self.refresh()
        self.select_task(task_id)

    def toggle_selected(self) -> None:
        task_id = self.selected_task_id()
        if not task_id:
            return
        task = self.model.get_task(self.model.active_list().id, task_id)
        self.on_toggle_done(task_id, not task.done)

    def delete_selected(self) -> None:
        task_id = self.selected_task_id()
        if task_id:
            self.on_delete_task(task_id)

    def edit_selected(self) -> None:
        task_id = self.selected_task_id()
        if not task_id:
            self.focus_new_task()
            return
        for row in self.listbox.get_children():
            if getattr(row, "task_id", None) == task_id and hasattr(row, "start_edit"):
                row.start_edit()
                return

    def move_selected(self, delta: int) -> None:
        if self.filters_active():
            self.flash_message(t("reorder_blocked"))
            return
        task_id = self.selected_task_id()
        if not task_id:
            return
        list_id = self.model.active_list().id
        if not self.model.move_task(list_id, task_id, delta):
            return
        self.save()
        self.refresh()
        self.select_task(task_id)

    def switch_list(self, list_id: str) -> None:
        if list_id == self.model.data.active_list_id:
            return
        try:
            self.model.set_active(list_id)
        except KeyError:
            return
        self.save()
        self.refresh(restore_scroll=False)

    def add_list(self, name: str) -> None:
        try:
            todo = self.model.add_list(name)
        except ValueError as exc:
            self.flash_message(str(exc))
            return
        self.model.set_active(todo.id)
        self.save()
        self.refresh(restore_scroll=False)

    def new_list(self, *_args) -> None:
        if self.menu_popover.get_visible():
            self.menu_popover.popdown()
        self.list_popover.open_for(focus_add=True)

    def rename_list_dialog(self, list_id: str) -> None:
        match = [item for item in self.model.data.lists if item.id == list_id]
        if not match:
            return
        current = match[0]

        def apply(text: str) -> None:
            try:
                self.model.rename_list(list_id, text)
            except ValueError as exc:
                self.flash_message(str(exc))
                return
            self.save()
            self.refresh()

        self.prompt(t("rename_title"), current.name, apply)

    def delete_list_dialog(self, list_id: str) -> None:
        match = [item for item in self.model.data.lists if item.id == list_id]
        if not match:
            return
        if len(self.model.data.lists) <= 1:
            self.flash_message(t("keep_one_list"))
            return
        todo = match[0]
        if todo.tasks:
            detail = t("delete_list_detail", n=len(todo.tasks))
        else:
            detail = t("delete_list_empty")
        if not self.confirm(t("delete_list_ask", name=todo.name), detail):
            return
        try:
            self.model.delete_list(list_id)
        except ValueError as exc:
            self.flash_message(str(exc))
            return
        self.save()
        self.refresh(restore_scroll=False)
    # --- search and filters -------------------------------------------

    def open_search(self) -> None:
        if self._in_open_search:
            return
        self._in_open_search = True
        try:
            self._popdown_floating()
            self.search_revealer.set_reveal_child(True)
            self._set_search_button(True)
            self.search_entry.grab_focus()
            self.search_entry.select_region(0, -1)
        finally:
            self._in_open_search = False

    def close_search(self) -> None:
        if self._in_close_search:
            return
        self._in_close_search = True
        try:
            self._set_search_button(False)
            self.search_revealer.set_reveal_child(False)
            if self.search_entry.get_text():
                self.search_entry.set_text("")
            else:
                self.query = ""
                self.refresh()
        finally:
            self._in_close_search = False

    def _set_search_button(self, active: bool) -> None:
        self._syncing_search = True
        try:
            if self.search_btn.get_active() != active:
                self.search_btn.set_active(active)
        finally:
            self._syncing_search = False

    def _on_search_toggled(self, button) -> None:
        if self._syncing_search:
            return
        if button.get_active():
            self.open_search()
        else:
            self.close_search()

    def _on_search_changed(self, entry) -> None:
        self.query = entry.get_text()
        if self._syncing_search:
            return
        self.refresh()

    def _on_search_icon(self, entry, position, _event) -> None:
        if position == Gtk.EntryIconPosition.SECONDARY:
            entry.set_text("")

    def _on_search_key(self, _entry, event) -> bool:
        if event.keyval == Gdk.KEY_Escape:
            self.close_search()
            self.add_entry.grab_focus()
            return True
        return False

    def _sync_search_style(self) -> None:
        context = self.search_btn.get_style_context()
        if self.query.strip():
            context.add_class("active-filter")
        else:
            context.remove_class("active-filter")

    def _on_filter_toggled(self, button, key: str) -> None:
        if self._filter_syncing:
            return
        if not button.get_active():
            if self.status_filter == key:
                self._filter_syncing = True
                button.set_active(True)
                self._filter_syncing = False
            return
        self.status_filter = key
        self._sync_filter_buttons()
        self.refresh()

    def _sync_filter_buttons(self) -> None:
        self._filter_syncing = True
        try:
            for key, button in self.filter_buttons.items():
                button.set_active(key == self.status_filter)
        finally:
            self._filter_syncing = False

    def _sync_priority_button(self) -> None:
        context = self.priority_filter_btn.get_style_context()
        if self.priority_filter == "all":
            self.priority_filter_btn.set_label(t("priority"))
            context.remove_class("active-filter")
        else:
            self.priority_filter_btn.set_label(priority_label(self.priority_filter))
            context.add_class("active-filter")

    def _open_priority_filter(self, button) -> None:
        popover = Gtk.Popover(relative_to=button)
        popover.set_position(Gtk.PositionType.BOTTOM)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.set_border_width(6)
        options = [("all", t("priority_all"))] + [(key, priority_label(key)) for key in ("high", "medium", "low", "none")]
        for key, label in options:
            choice = Gtk.Button.new_with_label(label)
            choice.set_relief(Gtk.ReliefStyle.NONE)
            child = choice.get_child()
            if isinstance(child, Gtk.Label):
                child.set_xalign(0)
            if key == self.priority_filter:
                choice.get_style_context().add_class("suggested-action")
            choice.connect("clicked", self._choose_priority_filter, key, popover)
            box.add(choice)
        popover.add(box)
        self.prepare_popover(popover)
        popover.show_all()
        popover.popup()

    def _choose_priority_filter(self, _button, key: str, popover) -> None:
        popover.popdown()
        self.priority_filter = key
        self.refresh()

    def _reset_filters(self) -> None:
        self._syncing_search = True
        self._filter_syncing = True
        try:
            self.search_entry.set_text("")
            if self.search_btn.get_active():
                self.search_btn.set_active(False)
            self.status_filter = "all"
            self.priority_filter = "all"
            for key, button in self.filter_buttons.items():
                button.set_active(key == "all")
        finally:
            self._syncing_search = False
            self._filter_syncing = False
        self.query = ""
        self.search_revealer.set_reveal_child(False)

    # --- menus, dialogs, toast ----------------------------------------

    def prepare_popover(self, popover) -> None:
        """Show popover children and keep them above a pinned window."""
        style_popover(popover)
        if getattr(popover, "_sticky_pin_hooked", False):
            return
        popover._sticky_pin_hooked = True

        def on_show(*_args) -> None:
            self._popover_holds += 1
            if self._popover_holds == 1 and self.model.data.window.pinned:
                apply_keep_above(self, False)

        def on_map(*_args) -> None:
            place_popup_above(popover.get_window(), self.model.data.window.pinned)

        def on_closed(*_args) -> None:
            self._popover_holds = max(0, self._popover_holds - 1)
            if self._popover_holds == 0 and self.model.data.window.pinned and not self._dead:
                apply_keep_above(self, True)

        popover.connect("show", on_show)
        popover.connect("map", on_map)
        popover.connect("closed", on_closed)

    def _sync_menu(self, *_args) -> None:
        only_one = len(self.model.data.lists) <= 1
        self.delete_list_btn.set_sensitive(not only_one)
        self.delete_list_btn.set_tooltip_text(t("keep_one_list") if only_one else "")
        self.lead_combo.handler_block(self._lead_handler)
        self.theme_combo.handler_block(self._theme_handler)
        self.show_on_start_check.handler_block(self._start_handler)
        try:
            lead = str(self.model.data.settings.remind_lead_minutes)
            if self.lead_combo.get_active_id() != lead:
                self.lead_combo.set_active_id(lead)
            theme = self.model.data.settings.theme
            if self.theme_combo.get_active_id() != theme:
                self.theme_combo.set_active_id(theme)
            self.show_on_start_check.set_active(self.model.data.settings.show_on_start)
        finally:
            self.lead_combo.handler_unblock(self._lead_handler)
            self.theme_combo.handler_unblock(self._theme_handler)
            self.show_on_start_check.handler_unblock(self._start_handler)

    def _on_lead_changed(self, combo) -> None:
        value = combo.get_active_id()
        if value is None:
            return
        try:
            minutes = int(value)
        except ValueError:
            return
        self.model.data.settings.remind_lead_minutes = max(0, min(minutes, 7 * 24 * 60))
        self.save()

    def _on_theme_changed(self, combo) -> None:
        value = combo.get_active_id()
        if value not in THEME_MODES or value == self.model.data.settings.theme:
            return
        self.model.data.settings.theme = value
        self.save()
        self.theme.apply()

    def _on_show_on_start(self, button) -> None:
        self.model.data.settings.show_on_start = button.get_active()
        self.save()

    def _menu_new_list(self, *_args) -> None:
        self.new_list()

    def _menu_rename(self, *_args) -> None:
        self.menu_popover.popdown()
        self.rename_list_dialog(self.model.active_list().id)

    def _menu_delete(self, *_args) -> None:
        self.menu_popover.popdown()
        self.delete_list_dialog(self.model.active_list().id)

    def _menu_shortcuts(self, *_args) -> None:
        self.menu_popover.popdown()
        self.show_shortcuts()

    def _menu_quit(self, *_args) -> None:
        self.menu_popover.popdown()
        self.request_quit()

    def prompt(self, title: str, initial: str, on_ok) -> None:
        dialog = Gtk.Dialog(title=title, transient_for=self, modal=True)
        dialog.set_resizable(False)
        dialog.add_button(t("cancel"), Gtk.ResponseType.CANCEL)
        ok = dialog.add_button(t("ok"), Gtk.ResponseType.OK)
        ok.get_style_context().add_class("suggested-action")
        dialog.set_default_response(Gtk.ResponseType.OK)
        entry = Gtk.Entry()
        entry.set_text(initial)
        entry.set_activates_default(True)
        entry.set_max_length(40)
        area = dialog.get_content_area()
        area.set_border_width(12)
        area.set_spacing(8)
        area.add(entry)
        dialog.show_all()
        entry.grab_focus()
        entry.select_region(0, -1)
        response = dialog.run()
        text = entry.get_text()
        dialog.destroy()
        if response == Gtk.ResponseType.OK:
            on_ok(text)

    def confirm(self, title: str, secondary: str) -> bool:
        dialog = Gtk.MessageDialog(
            transient_for=self,
            modal=True,
            destroy_with_parent=True,
            message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.NONE,
            text=title,
        )
        dialog.format_secondary_text(secondary)
        dialog.add_button(t("cancel"), Gtk.ResponseType.CANCEL)
        delete_button = dialog.add_button(t("delete"), Gtk.ResponseType.OK)
        delete_button.get_style_context().add_class("destructive-action")
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        response = dialog.run()
        dialog.destroy()
        return response == Gtk.ResponseType.OK

    def show_shortcuts(self) -> None:
        dialog = Gtk.Dialog(title=t("shortcuts_title"), transient_for=self, modal=True)
        dialog.add_button(t("close_dialog"), Gtk.ResponseType.CLOSE)
        dialog.set_default_size(420, 460)
        grid = Gtk.Grid(column_spacing=18, row_spacing=8)
        grid.set_border_width(16)
        for index, (keys, description) in enumerate(SHORTCUTS):
            key_label = Gtk.Label(label=keys)
            key_label.set_xalign(0)
            key_label.get_style_context().add_class("muted")
            desc = Gtk.Label(label=t(description))
            desc.set_xalign(0)
            grid.attach(key_label, 0, index, 1, 1)
            grid.attach(desc, 1, index, 1, 1)
        foot = Gtk.Label(label=t("shortcuts_foot"))
        foot.set_xalign(0)
        foot.get_style_context().add_class("muted")
        grid.attach(foot, 0, len(SHORTCUTS), 2, 1)
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_min_content_height(280)
        scrolled.set_min_content_width(360)
        scrolled.add(grid)
        dialog.get_content_area().add(scrolled)
        dialog.show_all()
        dialog.run()
        dialog.destroy()

    def show_undo(self, message: str, restore) -> None:
        self._undo = restore
        self.toast_label.set_text(message)
        self.undo_btn.set_visible(True)
        self._reveal_toast()

    def flash_message(self, message: str) -> None:
        if self._dead:
            return
        self._undo = None
        self.toast_label.set_text(message)
        self.undo_btn.set_visible(False)
        self._reveal_toast()

    def _reveal_toast(self) -> None:
        self.toast.set_reveal_child(True)
        if self._undo_timer:
            GLib.source_remove(self._undo_timer)
        self._undo_timer = GLib.timeout_add_seconds(6, self._hide_toast)

    def _hide_toast(self) -> bool:
        self._undo_timer = None
        self._undo = None
        if not self._dead:
            self.toast.set_reveal_child(False)
        return False

    def do_undo(self, *_args) -> None:
        restore = self._undo
        self._undo = None
        if self._undo_timer:
            GLib.source_remove(self._undo_timer)
            self._undo_timer = None
        self.toast.set_reveal_child(False)
        if restore is None:
            return
        restore()
        self.save()
        self.refresh()

    def add_notice(self, notice: Notice) -> None:
        self._notices.append(notice)
        if not self.banner.get_reveal_child():
            self._show_next_notice()

    def _show_next_notice(self) -> None:
        if not self._notices:
            self.banner.set_reveal_child(False)
            return
        notice = self._notices[0]
        if notice.key == "tray":
            text = tray_notice_text(library_missing=not self.tray_available)
        elif notice.key == "corrupt":
            text = t("corrupt_data")
        else:
            text = notice.text
        self.banner_label.set_text(text)
        self.banner.set_reveal_child(True)

    def _dismiss_banner(self, *_args) -> None:
        current = self._notices.pop(0) if self._notices else None
        if current is not None and current.key == "tray":
            self.model.data.settings.dismissed_tray_warning = True
            self.save()
        self._show_next_notice()

    def _close_row_popovers(self) -> None:
        for row in self.listbox.get_children():
            for attr in ("_due_popover", "_prio_popover", "_notes_popover", "_repeat_popover"):
                popover = getattr(row, attr, None)
                if popover is not None:
                    try:
                        popover.popdown()
                    except Exception:
                        pass

    def _popdown_floating(self) -> None:
        if self.menu_popover.get_visible():
            self.menu_popover.popdown()
        if self.list_popover.get_visible():
            self.list_popover.popdown()
        self._close_row_popovers()

    # --- keyboard -----------------------------------------------------

    def typing_focused(self) -> bool:
        widget = self.get_focus()
        while widget is not None:
            if isinstance(widget, (Gtk.Entry, Gtk.TextView)):
                return True
            if not hasattr(widget, "get_parent"):
                break
            widget = widget.get_parent()
        return False

    def floating_open(self) -> bool:
        if self.list_popover.get_visible() or self.menu_popover.get_visible():
            return True
        for row in self.listbox.get_children():
            for attr in ("_due_popover", "_prio_popover", "_notes_popover", "_repeat_popover"):
                popover = getattr(row, attr, None)
                if popover is not None and popover.get_visible():
                    return True
        return False

    def row_focus_is_task(self) -> bool:
        focus = self.get_focus()
        return isinstance(focus, Gtk.ListBoxRow) and getattr(focus, "task_id", None) is not None

    def on_key(self, _widget, event) -> bool:
        if self._dead:
            return False
        mask = int(Gtk.accelerator_get_default_mod_mask())
        state = int(event.state) & mask
        ctrl = bool(state & int(Gdk.ModifierType.CONTROL_MASK))
        shift = bool(state & int(Gdk.ModifierType.SHIFT_MASK))
        alt = bool(state & int(Gdk.ModifierType.MOD1_MASK))
        key = Gdk.keyval_to_lower(int(event.keyval))
        typing = self.typing_focused()
        floating = self.floating_open()

        if ctrl and not alt and key == Gdk.KEY_q:
            self.request_quit()
            return True
        if ctrl and not alt and not shift and key == Gdk.KEY_w:
            self.request_hide()
            return True
        if ctrl and shift and not alt and key == Gdk.KEY_n:
            self.new_list()
            return True
        if ctrl and not shift and not alt and key == Gdk.KEY_n:
            self.focus_new_task()
            return True
        if ctrl and not shift and not alt and key == Gdk.KEY_f:
            self.open_search()
            return True
        if ctrl and not shift and not alt and key == Gdk.KEY_p:
            self.toggle_pin()
            return True
        if ctrl and not shift and not alt and key == Gdk.KEY_m:
            self.toggle_collapsed()
            return True
        if floating or typing:
            return False
        if ctrl and not shift and key == Gdk.KEY_d:
            self.toggle_selected()
            return True
        if ctrl and not shift and key in (Gdk.KEY_Up, Gdk.KEY_Down):
            self.move_selected(-1 if key == Gdk.KEY_Up else 1)
            return True
        if key in (Gdk.KEY_Delete, Gdk.KEY_KP_Delete):
            self.delete_selected()
            return True
        if key == Gdk.KEY_F2:
            self.edit_selected()
            return True
        if key == Gdk.KEY_space and self.row_focus_is_task():
            self.toggle_selected()
            return True
        if key == Gdk.KEY_Escape and self.search_revealer.get_reveal_child():
            self.close_search()
            return True
        return False

    def _on_delete(self, *_args):
        self.save_geometry()
        if self._can_hide_to_tray():
            self.hide()
            return True
        return False

    def _on_configure(self, *_args):
        if self._dead:
            return False
        if self._geom_id:
            GLib.source_remove(self._geom_id)
        self._geom_id = GLib.timeout_add(400, self._debounced_geometry)
        return False

    def _debounced_geometry(self) -> bool:
        self._geom_id = None
        self.save_geometry()
        return False

    def _on_destroy(self, *_args) -> None:
        self._dead = True
        if self._geom_id:
            GLib.source_remove(self._geom_id)
            self._geom_id = None
        if self._undo_timer:
            GLib.source_remove(self._undo_timer)
            self._undo_timer = None
        self.theme.detach()
