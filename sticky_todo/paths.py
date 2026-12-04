"""Filesystem locations for data and bundled icons."""

from __future__ import annotations

import os
from pathlib import Path

APP_ID = "dev.stickytodo.StickyTodo"
APP_COMMAND = "sticky-todo"
DATA_DIR_NAME = "sticky-todo"


def package_dir() -> Path:
    return Path(__file__).resolve().parent


def icons_root() -> Path:
    return package_dir() / "icons"


def icon_file(size: int = 64) -> Path:
    """Return a bundled icon. ``size == 0`` is the scalable SVG."""
    if size <= 0:
        return icons_root() / "hicolor" / "scalable" / "apps" / "sticky-todo.svg"
    folder = f"{size}x{size}"
    return icons_root() / "hicolor" / folder / "apps" / "sticky-todo.png"


def data_file() -> Path:
    """JSON database under the XDG data dir, overridable for tests."""
    override = os.environ.get("STICKY_TODO_DATA")
    if override:
        return Path(override).expanduser()
    base = os.environ.get("XDG_DATA_HOME")
    root = Path(base).expanduser() if base else Path.home() / ".local" / "share"
    return root / DATA_DIR_NAME / "data.json"
