"""Small window-system helpers that stay on the portable GDK API."""

from __future__ import annotations

import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gdk


def is_x11_display() -> bool:
    """True when the current GDK backend is X11.

    Position restore uses this. Wayland compositors place toplevels themselves,
    so the app never calls X11-only APIs and does not move the window there.
    """
    display = Gdk.Display.get_default()
    if display is None:
        return False
    return type(display).__name__.startswith("X11")


def style_popover(popover) -> None:
    """Mark a popover so the sticky-note CSS applies even when it is not
    a CSS descendant of the main window (common on Wayland)."""
    popover.get_style_context().add_class("sticky-todo")
    child = popover.get_child()
    if child is not None:
        child.show_all()
