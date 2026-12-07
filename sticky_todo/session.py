"""Desktop session checks that do not assume a particular environment.

Tray icons use the StatusNotifierItem protocol. KDE Plasma, Cinnamon, and
XFCE (with a status-notifier plugin) already host that protocol. GNOME shows
the icon only when an AppIndicator extension is running. The library this
app uses looks up ``org.kde.StatusNotifierWatcher`` on the session bus.
"""

from __future__ import annotations

import os
from collections.abc import Mapping

GNOME_EXTENSION_IDS = (
    "ubuntu-appindicators@ubuntu.com",
    "appindicatorsupport@rgcjonas.gmail.com",
)

# libayatana-appindicator registers with this well-known name. Desktops that
# display the icon own it; a missing name means the icon would not be shown.
TRAY_HOST_NAMES = ("org.kde.StatusNotifierWatcher",)

_DESKTOP_ENV_KEYS = ("XDG_CURRENT_DESKTOP", "XDG_SESSION_DESKTOP", "DESKTOP_SESSION")


def desktop_tokens(env: Mapping[str, str] | None = None) -> set[str]:
    source = os.environ if env is None else env
    raw = " ".join(str(source.get(key, "") or "") for key in _DESKTOP_ENV_KEYS)
    tokens: set[str] = set()
    for part in raw.replace(":", " ").replace(";", " ").replace(",", " ").split():
        token = part.strip().lower()
        if token:
            tokens.add(token)
    return tokens


def is_gnome_session(env: Mapping[str, str] | None = None) -> bool:
    """True when the current session identifies itself as GNOME.

    ``ubuntu:GNOME`` counts. KDE, Plasma, XFCE, Cinnamon, and MATE do not,
    even on an Ubuntu-based distribution.
    """
    for token in desktop_tokens(env):
        if token == "gnome" or token.startswith("gnome-") or token.startswith("gnome_"):
            return True
    return False


def extension_enabled(extension_ids: list[str] | None) -> bool | None:
    """Whether a known GNOME AppIndicator extension is enabled.

    ``None`` means the caller could not list extensions.
    """
    if extension_ids is None:
        return None
    known = set(GNOME_EXTENSION_IDS)
    return any(item in known for item in extension_ids)


def should_recommend_gnome_extension(
    *,
    gnome: bool,
    extension_enabled: bool | None,
    tray_host_present: bool | None,
) -> bool:
    """Suggest the shell extension only on GNOME, and only if the tray is missing.

    Other desktops usually host StatusNotifier items themselves. An enabled
    extension or a live watcher means there is nothing to recommend.
    """
    if not gnome:
        return False
    if extension_enabled is True or tray_host_present is True:
        return False
    return True


def should_hint_gnome_relogin(
    *,
    gnome: bool,
    extension_enabled: bool | None,
    tray_host_present: bool | None,
) -> bool:
    """The extension is on, but no status-notifier host is registered yet."""
    return bool(gnome and extension_enabled is True and tray_host_present is False)


def should_hide_to_tray(*, tray_available: bool, allow_close: bool, host_present: bool | None) -> bool:
    """Close hides the window only when a tray can bring it back.

    ``host_present is None`` means the session bus could not be checked.
    Keep the previous behavior in that case so a working tray is not turned
    into a quit button because the probe failed.
    """
    if allow_close or not tray_available:
        return False
    return host_present is not False


def should_warn_tray(*, indicator_created: bool, host_present: bool | None) -> bool:
    """Warn when the icon cannot be shown.

    A created indicator with an unknown host is not a warning: the icon may
    still appear, and closing re-checks the host before hiding the window.
    """
    if not indicator_created:
        return True
    return host_present is False


def parse_tri_state(value: object) -> bool | None:
    text = str(value or "").strip().lower()
    if text in {"1", "true", "yes", "on"}:
        return True
    if text in {"0", "false", "no", "off"}:
        return False
    return None


def status_notifier_host_present(env: Mapping[str, str] | None = None) -> bool | None:
    """True, False, or None when the session bus cannot be asked.

    ``STICKY_TODO_TRAY_HOST`` overrides the probe (``1``, ``0``, or ``unknown``).
    """
    source = os.environ if env is None else env
    if "STICKY_TODO_TRAY_HOST" in source:
        return parse_tri_state(source.get("STICKY_TODO_TRAY_HOST"))
    return probe_tray_host()


def probe_tray_host() -> bool | None:
    try:
        import gi

        gi.require_version("Gio", "2.0")
        from gi.repository import Gio, GLib
    except Exception:
        return None
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        result = bus.call_sync(
            "org.freedesktop.DBus",
            "/org/freedesktop/DBus",
            "org.freedesktop.DBus",
            "ListNames",
            None,
            GLib.VariantType.new("(as)"),
            Gio.DBusCallFlags.NONE,
            400,
            None,
        )
        names = set(result.unpack()[0])
    except Exception:
        return None
    return any(name in names for name in TRAY_HOST_NAMES)
