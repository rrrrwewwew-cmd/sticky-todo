"""Decide light or dark without touching GTK."""

from __future__ import annotations

ThemeMode = str  # "auto" | "light" | "dark"

THEME_MODES = ("auto", "light", "dark")
THEME_LABELS = {
    "auto": "跟随系统",
    "light": "浅色",
    "dark": "深色",
}


def normalize_theme(value: object) -> str:
    text = str(value or "").strip().lower()
    if text in THEME_MODES:
        return text
    return "auto"


def parse_freedesktop_color_scheme(value: object) -> int | None:
    """Normalize a Freedesktop color-scheme value.

    The xdg-desktop-portal setting ``org.freedesktop.appearance`` /
    ``color-scheme`` is an unsigned integer: ``0`` no preference, ``1``
    prefer dark, ``2`` prefer light. GSettings and the portal both surface
    that number, sometimes wrapped in a variant or a one-element tuple.
    """
    current = value
    for _ in range(5):
        unpack = getattr(current, "unpack", None)
        if callable(unpack):
            try:
                current = unpack()
            except Exception:
                return None
            continue
        if isinstance(current, (list, tuple)):
            if len(current) == 1:
                current = current[0]
                continue
            return None
        break
    if isinstance(current, bool) or current is None:
        return None
    if isinstance(current, str):
        text = current.strip().lower()
        if text in {"1", "prefer-dark", "dark"}:
            return 1
        if text in {"2", "prefer-light", "light"}:
            return 2
        if text in {"0", "default", "no-preference"}:
            return 0
        return None
    if isinstance(current, int) and not isinstance(current, bool) and current in (0, 1, 2):
        return current
    return None


def resolve_dark(
    mode: str,
    color_scheme: str | None,
    theme_name: str | None,
    prefer_dark_flag: bool,
    freedesktop_scheme: object = None,
) -> bool:
    """Resolve whether the sticky note should use the dark palette.

    Manual ``light`` and ``dark`` win over every system signal. ``auto``
    follows, in order:

    * GNOME ``org.gnome.desktop.interface color-scheme`` when it is
      ``prefer-dark`` or ``prefer-light`` (``default`` is not a choice)
    * Freedesktop ``color-scheme`` (portal or ``org.freedesktop.appearance``):
      ``1`` dark, ``2`` light, ``0`` no preference
    * a GTK theme name that contains ``dark``
    * GTK's ``gtk-application-prefer-dark-theme`` flag
    """
    chosen = normalize_theme(mode)
    if chosen == "dark":
        return True
    if chosen == "light":
        return False
    scheme = (color_scheme or "").strip().lower()
    if scheme == "prefer-dark":
        return True
    if scheme == "prefer-light":
        return False
    freedesktop = parse_freedesktop_color_scheme(freedesktop_scheme)
    if freedesktop == 1:
        return True
    if freedesktop == 2:
        return False
    if theme_name and "dark" in theme_name.lower():
        return True
    return bool(prefer_dark_flag)
