"""Install bundled icons into the process icon theme."""

from __future__ import annotations

import logging

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from sticky_todo.paths import icon_file, icons_root

log = logging.getLogger(__name__)

_INSTALLED = False


def ensure_icons() -> None:
    global _INSTALLED
    if _INSTALLED:
        return
    theme = Gtk.IconTheme.get_default()
    if theme is not None:
        theme.append_search_path(str(icons_root()))
    png = icon_file(64)
    if png.exists():
        try:
            if not Gtk.Window.set_default_icon_from_file(str(png)):
                log.warning("未能加载窗口图标 %s", png)
        except Exception:
            log.warning("未能加载窗口图标 %s", png, exc_info=True)
    _INSTALLED = True
