"""Sticky-note CSS for light and dark, plus live theme watching."""

from __future__ import annotations

import logging

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gio, Gtk

from sticky_todo.theming import resolve_dark

log = logging.getLogger(__name__)


def build_css(
    *,
    bg: str,
    header: str,
    text: str,
    muted: str,
    accent: str,
    entry: str,
    chip_on: str,
    chip_on_text: str,
    toast_bg: str,
    toast_fg: str,
    toast_accent: str,
    line: str,
    overdue: str,
    selection: str,
    selection_text: str,
    tape: str,
    banner: str,
    high: str,
    medium: str,
    low: str,
    none: str,
) -> str:
    return f"""
    window.sticky-note {{
      background-color: {bg};
      background-image: none;
      color: {text};
      font-family: "Noto Sans CJK SC", "Noto Sans CJK", "Source Han Sans SC",
                   "WenQuanYi Micro Hei", "Droid Sans Fallback", sans-serif;
      font-size: 13px;
    }}
    window.sticky-note headerbar {{
      background-color: {header};
      background-image: none;
      color: {text};
      border: none;
      border-bottom: 3px solid {tape};
      box-shadow: none;
      padding: 2px 4px;
    }}
    window.sticky-note headerbar label,
    window.sticky-note headerbar button,
    window.sticky-note headerbar button label {{
      color: {text};
    }}
    window.sticky-note headerbar button {{
      background: transparent;
      background-image: none;
      border: none;
      box-shadow: none;
      border-radius: 8px;
      padding: 2px;
      min-width: 28px;
      min-height: 28px;
    }}
    window.sticky-note headerbar button:hover {{
      background-color: {line};
    }}
    window.sticky-note headerbar button.pinned,
    window.sticky-note headerbar button.active-filter,
    window.sticky-note headerbar button:checked {{
      background-color: {banner};
    }}
    window.sticky-note headerbar button.flat-title {{
      font-weight: 700;
    }}
    window.sticky-note headerbar button.flat-title label {{
      font-weight: 700;
      font-size: 14px;
    }}
    window.sticky-note viewport,
    window.sticky-note scrolledwindow,
    window.sticky-note list,
    window.sticky-note list row,
    window.sticky-note box {{
      background-color: transparent;
      background-image: none;
      color: {text};
    }}
    window.sticky-note list row {{
      border-bottom: 1px solid {line};
      padding: 1px 0;
    }}
    window.sticky-note list row:selected {{
      background-color: {banner};
    }}
    window.sticky-note list.subtasks,
    window.sticky-note list.subtasks row {{
      border-bottom: none;
      background-color: transparent;
    }}
    window.sticky-note label {{
      color: {text};
    }}
    window.sticky-note .muted {{
      color: {muted};
    }}
    window.sticky-note .count-pill {{
      color: {muted};
      font-size: 12px;
      padding-left: 4px;
    }}
    window.sticky-note entry {{
      background-color: {entry};
      background-image: none;
      color: {text};
      caret-color: {text};
      border-radius: 8px;
      border: 1px solid {line};
      box-shadow: none;
      min-height: 28px;
      padding: 2px 8px;
    }}
    window.sticky-note entry:focus {{
      border-color: {accent};
    }}
    window.sticky-note entry selection {{
      background-color: {selection};
      color: {selection_text};
    }}
    window.sticky-note entry placeholder {{
      color: {muted};
    }}
    window.sticky-note button.chip {{
      border-radius: 999px;
      border: 1px solid {line};
      background-color: transparent;
      background-image: none;
      box-shadow: none;
      padding: 0 8px;
      min-height: 26px;
    }}
    window.sticky-note button.chip label {{
      color: {text};
      font-size: 12px;
    }}
    window.sticky-note button.chip:checked,
    window.sticky-note button.chip.active-filter {{
      background-color: {chip_on};
      border-color: {chip_on};
    }}
    window.sticky-note button.chip:checked label,
    window.sticky-note button.chip.active-filter label {{
      color: {chip_on_text};
    }}
    window.sticky-note button.expander {{
      background-color: transparent;
      background-image: none;
      border: none;
      box-shadow: none;
      border-radius: 999px;
      padding: 0 6px;
    }}
    window.sticky-note button.expander:checked {{
      background-color: {banner};
      background-image: none;
    }}
    window.sticky-note button.expander label {{
      color: {text};
    }}
    window.sticky-note .add-bar {{
      background-color: {header};
      border-top: 1px solid {line};
      padding: 8px;
    }}
    window.sticky-note .add-bar button.suggested {{
      background-color: {accent};
      background-image: none;
      border: none;
      border-radius: 8px;
      box-shadow: none;
      padding: 0 12px;
    }}
    window.sticky-note .add-bar button.suggested label {{
      color: #fffaf0;
      font-weight: 700;
    }}
    window.sticky-note .empty-title {{
      font-size: 16px;
      font-weight: 700;
    }}
    window.sticky-note .overdue,
    window.sticky-note button.overdue label {{
      color: {overdue};
      font-weight: 700;
    }}
    window.sticky-note row.done {{
      opacity: 0.58;
    }}
    window.sticky-note row.dragging {{
      opacity: 0.45;
    }}
    window.sticky-note row.drop-target {{
      border-top: 2px solid {accent};
    }}
    window.sticky-note row.drop-end {{
      border-bottom: 2px solid {accent};
    }}
    window.sticky-note row.flash {{
      background-color: {banner};
    }}
    window.sticky-note .prio-high {{ background-color: {high}; border-radius: 3px; }}
    window.sticky-note .prio-medium {{ background-color: {medium}; border-radius: 3px; }}
    window.sticky-note .prio-low {{ background-color: {low}; border-radius: 3px; }}
    window.sticky-note .prio-none {{ background-color: {none}; border-radius: 3px; }}
    window.sticky-note .prio-text-high {{ color: {high}; }}
    window.sticky-note .prio-text-medium {{ color: {medium}; }}
    window.sticky-note .prio-text-low {{ color: {low}; }}
    window.sticky-note .prio-text-none {{ color: {muted}; }}
    window.sticky-note .drag-handle {{
      background-color: transparent;
    }}
    window.sticky-note .banner {{
      background-color: {banner};
      border-radius: 8px;
      padding: 6px 8px;
    }}
    window.sticky-note .toast-box {{
      background-color: {toast_bg};
      border-radius: 12px;
      padding: 6px 10px;
    }}
    window.sticky-note .toast-box label {{
      color: {toast_fg};
    }}
    window.sticky-note .toast-box button {{
      background: transparent;
      background-image: none;
      border: none;
      box-shadow: none;
    }}
    window.sticky-note .toast-box button label {{
      color: {toast_accent};
      font-weight: 700;
    }}
    window.sticky-note scrollbar slider {{
      background-color: {muted};
      border-radius: 8px;
      min-width: 6px;
      min-height: 24px;
    }}
    window.sticky-note scrollbar trough {{
      background-color: transparent;
    }}
    window.sticky-note popover,
    popover.sticky-todo {{
      background-color: {bg};
      color: {text};
    }}
    window.sticky-note popover label,
    popover.sticky-todo label {{
      color: {text};
    }}
    window.sticky-note popover button,
    popover.sticky-todo button {{
      background-color: transparent;
      background-image: none;
      border: none;
      box-shadow: none;
      border-radius: 8px;
    }}
    window.sticky-note popover button:hover,
    popover.sticky-todo button:hover {{
      background-color: {line};
    }}
    window.sticky-note popover button label,
    popover.sticky-todo button label {{
      color: {text};
    }}
    popover.sticky-todo textview,
    popover.sticky-todo textview text {{
      background-color: {entry};
      color: {text};
    }}
    .list-mark {{
      border-radius: 99px;
      min-width: 8px;
      min-height: 8px;
    }}
    .mark-red {{ background-color: alpha(#d64545, 0.8); }}
    .mark-orange {{ background-color: alpha(#e09a2b, 0.85); }}
    .mark-green {{ background-color: alpha(#3c9a62, 0.8); }}
    .mark-blue {{ background-color: alpha(#3b82c4, 0.8); }}
    .mark-purple {{ background-color: alpha(#8b6bb8, 0.85); }}
    .mark-pink {{ background-color: alpha(#d46a9a, 0.85); }}
    window.sticky-note button.has-notes,
    popover.sticky-todo button.has-notes {{
      background-color: {banner};
      background-image: none;
      border-radius: 8px;
    }}
    window.sticky-note.collapsed headerbar {{
      padding: 0 2px;
      min-height: 32px;
    }}
    """


CSS_LIGHT = build_css(
    bg="#fff4c4",
    header="#f0d98a",
    text="#3a3120",
    muted="alpha(#3a3120, 0.58)",
    accent="#c45c26",
    entry="rgba(255, 253, 246, 0.92)",
    chip_on="#3a3120",
    chip_on_text="#fff8e4",
    toast_bg="#3a3120",
    toast_fg="#fff6d8",
    toast_accent="#ffd27a",
    line="alpha(#3a3120, 0.14)",
    overdue="#b42318",
    selection="#e7c56a",
    selection_text="#3a3120",
    tape="#e2b84a",
    banner="alpha(#c45c26, 0.16)",
    high="#d64545",
    medium="#e09a2b",
    low="#3b82c4",
    none="alpha(#3a3120, 0.22)",
)

CSS_DARK = build_css(
    bg="#2a241c",
    header="#3a3226",
    text="#f6edd8",
    muted="alpha(#f6edd8, 0.62)",
    accent="#e6b15a",
    entry="rgba(0, 0, 0, 0.28)",
    chip_on="#f6edd8",
    chip_on_text="#2a241c",
    toast_bg="#f6edd8",
    toast_fg="#2a241c",
    toast_accent="#8a4b12",
    line="alpha(#f6edd8, 0.14)",
    overdue="#ff8a80",
    selection="#e6b15a",
    selection_text="#2a241c",
    tape="#e6b15a",
    banner="alpha(#e6b15a, 0.18)",
    high="#ff7b72",
    medium="#f0b429",
    low="#7eb6ff",
    none="alpha(#f6edd8, 0.28)",
)


class ThemeController:
    """Apply the sticky palette and follow GNOME color-scheme when mode is auto."""

    def __init__(self, window: Gtk.Window, get_mode):
        self.window = window
        self.get_mode = get_mode
        self.provider = Gtk.CssProvider()
        self.provider.connect("parsing-error", self._on_css_error)
        self._applying = False
        self._gnome = None
        screen = Gdk.Screen.get_default()
        if screen is not None:
            Gtk.StyleContext.add_provider_for_screen(
                screen,
                self.provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
            )
        try:
            settings = Gio.Settings.new("org.gnome.desktop.interface")
            settings.connect("changed::color-scheme", lambda *_a: self.apply())
            self._gnome = settings
        except Exception:
            self._gnome = None
        gtk_settings = Gtk.Settings.get_default()
        if gtk_settings is not None:
            gtk_settings.connect("notify::gtk-theme-name", lambda *_a: self.apply())
        self.apply()

    def apply(self) -> None:
        if self._applying:
            return
        self._applying = True
        try:
            dark = self.is_dark()
            css = CSS_DARK if dark else CSS_LIGHT
            loaded = self.provider.load_from_data(css.encode("utf-8"))
            if loaded is False:
                log.warning("便签样式未能加载")
            context = self.window.get_style_context()
            if dark:
                context.add_class("is-dark")
            else:
                context.remove_class("is-dark")
        finally:
            self._applying = False

    def is_dark(self) -> bool:
        scheme = None
        if self._gnome is not None:
            try:
                scheme = self._gnome.get_string("color-scheme")
            except Exception:
                scheme = None
        theme_name = ""
        prefer = False
        gtk_settings = Gtk.Settings.get_default()
        if gtk_settings is not None:
            theme_name = gtk_settings.get_property("gtk-theme-name") or ""
            prefer = bool(gtk_settings.get_property("gtk-application-prefer-dark-theme"))
        return resolve_dark(self.get_mode(), scheme, theme_name, prefer)

    def detach(self) -> None:
        screen = Gdk.Screen.get_default()
        if screen is not None:
            Gtk.StyleContext.remove_provider_for_screen(screen, self.provider)

    @staticmethod
    def _on_css_error(_provider, _section, error) -> None:
        message = getattr(error, "message", str(error))
        log.warning("CSS: %s", message)
