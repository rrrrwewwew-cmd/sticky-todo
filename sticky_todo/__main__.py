"""Entry point: ``python3 -m sticky_todo``."""

from __future__ import annotations

import logging
import sys

HELP = """\
便签待办

用法：
  sticky-todo           启动便签
  sticky-todo --check   检查界面模块能否加载
  sticky-todo --help    显示本说明

安装后也可以从应用菜单打开「便签待办」。
数据默认在 ~/.local/share/sticky-todo/data.json。
"""


def run_check() -> int:
    # Importing the UI pulls in GTK but does not need a window unless a
    # display is actually available.
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    from sticky_todo.ui import list_popover, popovers, reorder, task_row, theme, tray, window

    del list_popover, popovers, reorder, task_row, theme, tray, window
    result = Gtk.init_check([])
    ok = result[0] if isinstance(result, tuple) else bool(result)
    if ok:
        from sticky_todo.selftest import exercise

        exercise()
    print("sticky-todo check: ok")
    return 0


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv
    logging.basicConfig(
        level=logging.INFO if "--verbose" in argv else logging.WARNING,
        format="%(message)s",
    )
    args = argv[1:]
    if "--help" in args or "-h" in args:
        print(HELP)
        return 0
    if "--check" in args:
        try:
            return run_check()
        except Exception as exc:
            print(f"检查失败：{exc}", file=sys.stderr)
            return 1
    try:
        from sticky_todo.app import run
    except (ImportError, ValueError) as exc:
        text = str(exc)
        if "gi" in text or "Gtk" in text or "namespace" in text or "typelib" in text:
            try:
                from sticky_todo.linux_deps import dependency_help

                hint = dependency_help()
            except Exception:
                hint = "缺少 PyGObject / GTK 绑定。请安装 Python 3 的 GTK 3、libnotify 和 Ayatana AppIndicator 绑定。"
            print(hint, file=sys.stderr)
            return 1
        raise
    return run(argv)


if __name__ == "__main__":
    raise SystemExit(main())
