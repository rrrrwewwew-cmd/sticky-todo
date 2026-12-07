"""Status icon via Ayatana AppIndicator, with the older AppIndicator as fallback.

Both speak StatusNotifierItem over D-Bus. KDE Plasma, Cinnamon, XFCE (with a
status-notifier plugin), and MATE can show that icon directly. GNOME shows it
when an AppIndicator extension is enabled. The window still runs without a
tray; closing it quits instead of hiding.
"""

from __future__ import annotations

import importlib
import logging

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from sticky_todo.i18n import t
from sticky_todo.paths import icon_file
from sticky_todo.session import is_gnome_session

log = logging.getLogger(__name__)

# Generic Chinese text. It must not assume a GNOME session. The window
# appends the GNOME-only hint when the session actually is GNOME.
TRAY_MISSING_TEXT = (
    "没有可用的系统托盘。关闭窗口会直接退出，到点提醒也会停止。"
    "请安装系统提供的 Ayatana AppIndicator 或 AppIndicator 状态图标组件。"
)


def tray_notice_text(gnome: bool | None = None, *, library_missing: bool = True) -> str:
    """User-facing tray warning.

    The extension sentence is added only for a GNOME session. When the
    AppIndicator library is already installed, the text does not ask the
    user to install it again.
    """
    if gnome is None:
        gnome = is_gnome_session()
    text = t("tray_missing") if library_missing else t("tray_host_missing")
    if gnome:
        extra = t("tray_missing_gnome")
        if extra:
            text = f"{text} {extra}"
    return text


def _indicator_module():
    errors = []
    for namespace, version in (("AyatanaAppIndicator3", "0.1"), ("AppIndicator3", "0.1")):
        try:
            gi.require_version(namespace, version)
            return importlib.import_module(f"gi.repository.{namespace}")
        except Exception as exc:
            errors.append(f"{namespace}: {exc}")
    raise RuntimeError("；".join(errors))


class TrayIcon:
    def __init__(self, is_visible, is_pinned, on_toggle, on_pin, on_quit):
        module = _indicator_module()
        icon = icon_file(22)
        if not icon.exists():
            icon = icon_file(64)
        icon_path = str(icon) if icon.exists() else "text-x-generic"
        self.indicator = module.Indicator.new(
            "sticky-todo",
            icon_path,
            module.IndicatorCategory.APPLICATION_STATUS,
        )
        self.indicator.set_icon_full(icon_path, t("app_name"))
        self.is_visible = is_visible
        self.is_pinned = is_pinned
        self.menu = Gtk.Menu()
        self.show_item = Gtk.MenuItem.new_with_label(t("show"))
        self.pin_item = Gtk.MenuItem.new_with_label(t("pin"))
        self.quit_item = Gtk.MenuItem.new_with_label(t("quit"))
        self.show_item.connect("activate", lambda *_a: on_toggle())
        self.pin_item.connect("activate", lambda *_a: on_pin())
        self.quit_item.connect("activate", lambda *_a: on_quit())
        self.menu.append(self.show_item)
        self.menu.append(self.pin_item)
        self.menu.append(Gtk.SeparatorMenuItem())
        self.menu.append(self.quit_item)
        self.menu.show_all()
        self.menu.connect("show", self._sync)
        self.indicator.set_menu(self.menu)
        self.indicator.set_status(module.IndicatorStatus.ACTIVE)

    def _sync(self, *_args) -> None:
        try:
            visible = bool(self.is_visible())
            pinned = bool(self.is_pinned())
        except Exception:
            return
        self.show_item.set_label(t("hide") if visible else t("show"))
        self.pin_item.set_label(t("unpin_short") if pinned else t("pin"))
        self.quit_item.set_label(t("quit"))

def try_create_tray(**kwargs) -> TrayIcon | None:
    try:
        return TrayIcon(**kwargs)
    except Exception:
        log.warning("托盘图标不可用", exc_info=True)
        return None

