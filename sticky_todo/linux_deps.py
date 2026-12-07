"""Distro package names for the user-local installer.

Stdlib plus the session helpers. Typelib probes import ``gi`` only when the
installer asks what is missing on this machine.
"""

from __future__ import annotations

import importlib
import os
import shlex
import shutil
import subprocess
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from sticky_todo.session import (
    extension_enabled,
    is_gnome_session,
    should_hint_gnome_relogin,
    should_recommend_gnome_extension,
    status_notifier_host_present,
)

_MISSING = object()


@dataclass(frozen=True)
class DistroFamily:
    ident: str
    gtk: tuple[str, ...]
    notify: tuple[str, ...]
    tray: tuple[str, ...]
    extension: tuple[str, ...]
    install_prefix: str
    update_command: str

    @property
    def required(self) -> tuple[str, ...]:
        return self.gtk + self.notify + self.tray

    def install_command(self, packages: Iterable[str]) -> str:
        names = [str(item) for item in packages if item]
        if not names or not self.install_prefix:
            return ""
        return self.install_prefix + " " + " ".join(names)


FAMILIES: dict[str, DistroFamily] = {
    "debian": DistroFamily(
        ident="debian",
        gtk=("python3-gi", "gir1.2-gtk-3.0"),
        notify=("gir1.2-notify-0.7",),
        tray=("gir1.2-ayatanaappindicator3-0.1",),
        extension=("gnome-shell-extension-appindicator",),
        install_prefix="sudo apt-get install -y",
        update_command="sudo apt-get update",
    ),
    "fedora": DistroFamily(
        ident="fedora",
        gtk=("python3-gobject", "gtk3"),
        notify=("libnotify",),
        tray=("libayatana-appindicator-gtk3",),
        extension=("gnome-shell-extension-appindicator",),
        install_prefix="sudo dnf install -y",
        update_command="",
    ),
    "arch": DistroFamily(
        ident="arch",
        gtk=("python-gobject", "gtk3"),
        notify=("libnotify",),
        tray=("libayatana-appindicator",),
        extension=("gnome-shell-extension-appindicator",),
        install_prefix="sudo pacman -S --needed --noconfirm",
        update_command="",
    ),
}

UNKNOWN = DistroFamily(
    ident="unknown",
    gtk=(),
    notify=(),
    tray=(),
    extension=(),
    install_prefix="",
    update_command="",
)

DEBIAN_IDS = {
    "debian",
    "ubuntu",
    "linuxmint",
    "pop",
    "elementary",
    "zorin",
    "kali",
    "raspbian",
    "neon",
    "deepin",
    "tuxedo",
}
FEDORA_IDS = {
    "fedora",
    "rhel",
    "centos",
    "nobara",
    "ol",
    "almalinux",
    "rocky",
    "amzn",
}
ARCH_IDS = {
    "arch",
    "archlinux",
    "manjaro",
    "endeavouros",
    "cachyos",
    "artix",
    "garuda",
}


@dataclass(frozen=True)
class DependencyReport:
    family: str
    gnome: bool
    recommend_extension: bool
    relogin_hint: bool
    required: tuple[str, ...]
    missing_required: tuple[str, ...]
    missing_tray: tuple[str, ...]
    install_required: str
    install_missing_required: str
    install_tray: str
    install_extension: str
    update_command: str


def parse_os_release(text: str) -> dict[str, str]:
    data: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        data[key.strip()] = value
    return data


def _words(value: str) -> set[str]:
    return {part for part in value.replace(":", " ").replace(",", " ").split() if part}


def detect_family(os_release: str, commands: Iterable[str] = ()) -> str:
    """Map os-release (or, failing that, the package manager) to a family.

    Families: ``debian`` (apt), ``fedora`` (dnf), ``arch`` (pacman), or
    ``unknown``.
    """
    parsed = parse_os_release(os_release)
    distro_id = parsed.get("ID", "").strip().lower()
    like = _words(parsed.get("ID_LIKE", "").lower())
    if distro_id in FEDORA_IDS or "fedora" in like or "rhel" in like:
        return "fedora"
    if distro_id in ARCH_IDS or "arch" in like or "archlinux" in like:
        return "arch"
    if distro_id in DEBIAN_IDS or "debian" in like or "ubuntu" in like:
        return "debian"
    available = set(commands)
    if "apt-get" in available or "dpkg" in available:
        return "debian"
    if "dnf" in available:
        return "fedora"
    if "pacman" in available:
        return "arch"
    return "unknown"


def resolve_family(env: Mapping[str, str], os_release: str, commands: Iterable[str] = ()) -> str:
    forced = str(env.get("STICKY_TODO_FAMILY", "") or "").strip().lower()
    if forced in {"debian", "fedora", "arch", "unknown"}:
        return forced
    return detect_family(os_release, commands)


def family_info(ident: str) -> DistroFamily:
    return FAMILIES.get(ident, UNKNOWN)


def _typelib_ok(namespace: str, version: str) -> bool:
    try:
        import gi

        gi.require_version(namespace, version)
        importlib.import_module(f"gi.repository.{namespace}")
        return True
    except Exception:
        return False


def probe_runtime() -> dict[str, bool]:
    """Which runtime pieces import on this machine.

    Importing Gtk can open the display. The installer only needs the typelib,
    so the probe ignores a display that is set but not authorized.
    """
    saved = {key: os.environ.get(key) for key in ("DISPLAY", "WAYLAND_DISPLAY")}
    os.environ.pop("DISPLAY", None)
    os.environ.pop("WAYLAND_DISPLAY", None)
    try:
        gtk = _typelib_ok("Gtk", "3.0")
        notify = _typelib_ok("Notify", "0.7")
        tray = _typelib_ok("AyatanaAppIndicator3", "0.1") or _typelib_ok("AppIndicator3", "0.1")
        return {"gtk": gtk, "notify": notify, "tray": tray}
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def probe_enabled_extensions() -> list[str] | None:
    if shutil.which("gnome-extensions") is None:
        return None
    try:
        result = subprocess.run(
            ["gnome-extensions", "list", "--enabled"],
            check=False,
            capture_output=True,
            text=True,
            timeout=3,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def resolve_extension_ids(env: Mapping[str, str]) -> list[str] | None:
    """Enabled extension ids, or None when the list is unknown.

    ``STICKY_TODO_EXTENSIONS=none`` is an empty list. A comma-separated value
    is used as the list. Unset on a non-GNOME session skips the probe.
    """
    if "STICKY_TODO_EXTENSIONS" in env:
        raw = str(env.get("STICKY_TODO_EXTENSIONS", "")).strip()
        if raw.lower() in {"", "none"}:
            return []
        parts = []
        for chunk in raw.replace(" ", ",").split(","):
            item = chunk.strip()
            if item:
                parts.append(item)
        return parts
    if not is_gnome_session(env):
        return None
    return probe_enabled_extensions()


def missing_package_lists(family: DistroFamily, runtime: Mapping[str, bool]) -> tuple[list[str], list[str]]:
    required: list[str] = []
    tray: list[str] = []
    if not runtime.get("gtk", False):
        required.extend(family.gtk or ("PyGObject/GTK-3",))
    if not runtime.get("notify", False):
        required.extend(family.notify or ("libnotify",))
    if not runtime.get("tray", False):
        tray.extend(family.tray or ("Ayatana-AppIndicator",))
    return required, tray


def build_report(
    *,
    os_release: str,
    commands: Iterable[str] = (),
    env: Mapping[str, str] | None = None,
    runtime: Mapping[str, bool] | object = _MISSING,
    extension_ids: list[str] | None | object = _MISSING,
    tray_host: bool | None | object = _MISSING,
) -> DependencyReport:
    env = {} if env is None else env
    ident = resolve_family(env, os_release, commands)
    family = family_info(ident)
    gnome = is_gnome_session(env)
    probed = probe_runtime() if runtime is _MISSING else dict(runtime)  # type: ignore[arg-type]
    if extension_ids is _MISSING:
        extensions = resolve_extension_ids(env)
    else:
        extensions = extension_ids  # type: ignore[assignment]
    enabled = extension_enabled(extensions if isinstance(extensions, list) or extensions is None else None)
    host = status_notifier_host_present(env) if tray_host is _MISSING else tray_host  # type: ignore[arg-type]
    missing_required, missing_tray = missing_package_lists(family, probed)
    recommend = should_recommend_gnome_extension(
        gnome=gnome,
        extension_enabled=enabled,
        tray_host_present=host if isinstance(host, bool) or host is None else None,
    )
    relogin = should_hint_gnome_relogin(
        gnome=gnome,
        extension_enabled=enabled,
        tray_host_present=host if isinstance(host, bool) or host is None else None,
    )
    return DependencyReport(
        family=ident,
        gnome=gnome,
        recommend_extension=recommend,
        relogin_hint=relogin,
        required=family.required,
        missing_required=tuple(missing_required),
        missing_tray=tuple(missing_tray),
        install_required=family.install_command(family.required),
        install_missing_required=family.install_command(missing_required),
        install_tray=family.install_command(missing_tray),
        install_extension=family.install_command(family.extension),
        update_command=family.update_command,
    )


def format_shell(report: DependencyReport) -> str:
    """Shell assignments for install.sh. Values are single-quoted."""
    fields = {
        "family": report.family,
        "gnome": "yes" if report.gnome else "no",
        "recommend_extension": "yes" if report.recommend_extension else "no",
        "required": " ".join(report.required),
        "missing_required": " ".join(report.missing_required),
        "missing_tray": " ".join(report.missing_tray),
        "install_required": report.install_required,
        "update_command": report.update_command,
    }
    return "".join(f"{key}={shlex.quote(value)}\n" for key, value in fields.items())


def user_messages(report: DependencyReport) -> list[str]:
    """Installer notes. The GNOME extension is never described as required."""
    lines: list[str] = []
    if report.missing_required:
        lines.append("还缺少这些软件包：" + " ".join(report.missing_required))
        if report.install_required:
            lines.append("可以运行： ./install.sh --install-deps")
            if report.install_missing_required:
                lines.append("或： " + report.install_missing_required)
        else:
            lines.append("请安装 PyGObject、GTK 3 和 libnotify 的 typelib。")
        lines.append("缺这些库时窗口起不来。")
    if report.missing_tray:
        if report.install_tray:
            lines.append(
                "没有状态图标库。窗口仍可以使用；没有托盘时，关闭窗口会直接退出。"
                "可以安装： " + report.install_tray
            )
        else:
            lines.append(
                "没有状态图标库。窗口仍可以使用；没有托盘时，关闭窗口会直接退出。"
                "请安装 Ayatana AppIndicator 绑定。"
            )
    if report.recommend_extension and report.install_extension:
        lines.append(
            "当前会话是 GNOME，还没有可用的状态图标。这不影响打开窗口。"
            "可选：安装并启用 AppIndicator 扩展（不是运行所必需的）： "
            + report.install_extension
            + "。然后执行 gnome-extensions enable ubuntu-appindicators@ubuntu.com"
            " 或 gnome-extensions enable appindicatorsupport@rgcjonas.gmail.com，并重新登录。"
            "KDE Plasma、Cinnamon 和带状态图标插件的 XFCE 通常不需要这个扩展。"
        )
    elif report.recommend_extension:
        lines.append(
            "当前会话是 GNOME，还没有可用的状态图标。这不影响打开窗口。"
            "可选：安装并启用 AppIndicator 扩展（Ubuntu 上一般是 ubuntu-appindicators@ubuntu.com，"
            "其他 GNOME 上可能是 appindicatorsupport@rgcjonas.gmail.com）。"
            "KDE Plasma、Cinnamon 和带状态图标插件的 XFCE 通常不需要这个扩展。"
        )
    elif report.relogin_hint:
        lines.append("当前是 GNOME，AppIndicator 扩展已启用，但状态图标服务还没出现。如果托盘里没有图标，请重新登录一次。")
    return lines


def dependency_help() -> str:
    """Short hint when GTK itself cannot be imported."""
    report = current_report()
    if report.install_required:
        return "缺少 PyGObject / GTK 绑定。请安装：\n  " + report.install_required
    return "缺少 PyGObject / GTK 绑定。请安装 Python 3 的 GTK 3、libnotify 和 Ayatana AppIndicator 绑定。"


def current_report() -> DependencyReport:
    text = ""
    try:
        text = Path("/etc/os-release").read_text(encoding="utf-8")
    except OSError:
        text = ""
    commands = [name for name in ("apt-get", "dpkg", "dnf", "pacman") if shutil.which(name)]
    return build_report(os_release=text, commands=commands, env=os.environ)


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    command = argv[0] if argv else "shell"
    if command in {"-h", "--help"}:
        print("用法： python3 -m sticky_todo.linux_deps {shell|messages}")
        return 0
    report = current_report()
    if command == "shell":
        sys.stdout.write(format_shell(report))
        return 0
    if command == "messages":
        text = "\n".join(user_messages(report))
        if text:
            print(text)
        return 0
    print(f"未知命令：{command}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
