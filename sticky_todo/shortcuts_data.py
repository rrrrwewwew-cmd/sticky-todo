"""Keyboard shortcut descriptions shown in the help dialog and README."""

from __future__ import annotations

# (keys, catalog key). The dialog translates the key for the active language.
SHORTCUTS: tuple[tuple[str, str], ...] = (
    ("Ctrl+N", "sc_new_task"),
    ("Ctrl+Shift+N", "sc_new_list"),
    ("Ctrl+F", "sc_search"),
    ("Ctrl+D", "sc_toggle"),
    ("Space", "sc_space"),
    ("F2", "sc_edit"),
    ("Delete", "sc_delete"),
    ("Ctrl+↑ / Ctrl+↓", "sc_move"),
    ("Ctrl+P", "sc_pin"),
    ("Ctrl+M", "sc_collapse"),
    ("Ctrl+W", "sc_hide"),
    ("Ctrl+Q", "sc_quit"),
    ("Esc", "sc_escape"),
    ("Enter", "sc_enter"),
)
