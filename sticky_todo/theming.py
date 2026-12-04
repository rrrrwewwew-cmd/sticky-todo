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


def resolve_dark(
    mode: str,
    color_scheme: str | None,
    theme_name: str | None,
    prefer_dark_flag: bool,
) -> bool:
    """Resolve whether the sticky note should use the dark palette.

    ``color_scheme`` is the GNOME ``org.gnome.desktop.interface color-scheme``
    value (``prefer-dark``, ``prefer-light``, or ``default``). Theme name is
    the GTK theme, used when the color-scheme key is absent or ``default``.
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
    if theme_name and "dark" in theme_name.lower():
        return True
    return bool(prefer_dark_flag)
