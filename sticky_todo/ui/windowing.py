"""Small window-system helpers that stay on the portable GTK API."""

from __future__ import annotations

import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gdk


def is_x11_display() -> bool:
    """True when the current GDK backend is X11.

    Position restore and X11 popup stacking use this. Wayland compositors
    place toplevels themselves, so the app never calls X11-only APIs and
    does not move the window there.
    """
    display = Gdk.Display.get_default()
    if display is None:
        return False
    return type(display).__name__.startswith("X11")


def apply_keep_above(window, enabled: bool) -> None:
    """Ask GTK to keep a toplevel above other windows.

    On X11, GTK maps this to the EWMH above state. On Wayland, GTK asks the
    compositor through its own protocol and does not call X11 APIs. A
    compositor may ignore the request; the window stays mapped either way,
    and the caller can still present it.
    """
    if window is None:
        return
    setter = getattr(window, "set_keep_above", None)
    if setter is None:
        return
    try:
        setter(bool(enabled))
    except Exception:
        return


def place_popup_above(gdk_window, pinned: bool, *, x11: bool | None = None) -> None:
    """Stack a popup above a pinned note on X11 only.

    Wayland popups are placed by the compositor. ``Gdk.Window.raise_`` and
    ``Gdk.Window.set_keep_above`` are X11-style requests, so they are not
    called unless the backend is X11. The note itself uses
    ``apply_keep_above``, which goes through GTK.
    """
    if gdk_window is None:
        return
    on_x11 = is_x11_display() if x11 is None else bool(x11)
    if not on_x11:
        return
    try:
        gdk_window.raise_()
        if pinned:
            gdk_window.set_keep_above(True)
    except Exception:
        return


def style_popover(popover) -> None:
    """Mark a popover so the sticky-note CSS applies even when it is not
    a CSS descendant of the main window (common on Wayland)."""
    popover.get_style_context().add_class("sticky-todo")
    child = popover.get_child()
    if child is not None:
        child.show_all()
