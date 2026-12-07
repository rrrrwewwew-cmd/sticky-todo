"""Gtk application: single instance, tray, and due reminders."""

from __future__ import annotations

import logging
import os
import sys
from datetime import datetime

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk

from sticky_todo.formatting import format_due
from sticky_todo.i18n import set_language, t
from sticky_todo.model import TodoModel
from sticky_todo.notifier import Notifier
from sticky_todo.paths import APP_ID, data_file, icon_file
from sticky_todo.reminders import SUMMARY_LIMIT, collect_reminders, mark_reminded
from sticky_todo.store import Store
from sticky_todo.ui.resources import ensure_icons
from sticky_todo.session import should_warn_tray, status_notifier_host_present
from sticky_todo.ui.tray import tray_notice_text, try_create_tray
from sticky_todo.ui.window import Notice, StickyWindow

log = logging.getLogger(__name__)

def _kind_title(kind: str) -> str:
    return t({"soon": "notify_soon", "due": "notify_due", "overdue": "notify_overdue"}.get(kind, "notify_due"))


class StickyApplication(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.win: StickyWindow | None = None
        self.tray = None
        self.model: TodoModel | None = None
        self.store: Store | None = None
        self.notifier: Notifier | None = None
        self.load_warning: str | None = None
        self._quitting = False

    def do_startup(self):
        Gtk.Application.do_startup(self)
        GLib.set_application_name(t("app_name"))
        GLib.set_prgname("sticky-todo")
        ensure_icons()
        self.hold()
        self._load()
        self.notifier = Notifier()
        GLib.timeout_add_seconds(2, self._arm_reminders)

    def do_activate(self):
        if self.win is None:
            self._create_window()
            if self.model.data.settings.show_on_start or self.tray is None:
                self.win.reveal()
        else:
            self.win.reveal()

    def do_shutdown(self):
        self._quitting = True
        try:
            self._persist()
            if self.notifier is not None:
                self.notifier.close()
        finally:
            Gtk.Application.do_shutdown(self)

    def _load(self) -> None:
        self.store = Store(data_file())
        data, warning = self.store.load()
        self.model = TodoModel(data)
        set_language(self.model.data.settings.language)
        self.load_warning = warning
        if warning:
            try:
                self.store.save(self.model.data)
            except OSError:
                log.exception("无法写入新的数据文件")

    def _create_window(self) -> None:
        assert self.model is not None and self.store is not None
        notices = []
        if self.load_warning:
            notices.append(Notice(t("corrupt_data"), "corrupt"))
        self.win = StickyWindow(
            self.model,
            self.store,
            tray_available=False,
            notices=notices,
            on_quit=self.quit_app,
            on_retranslate=self._retranslate_tray,
        )
        self.add_window(self.win)
        self.win.connect("destroy", self._on_window_destroy)
        self.tray = try_create_tray(
            is_visible=lambda: self.win is not None and self.win.get_visible(),
            is_pinned=lambda: bool(self.model and self.model.data.window.pinned),
            on_toggle=self.toggle_visible,
            on_pin=self._toggle_pin,
            on_quit=self.quit_app,
        )
        host = status_notifier_host_present()
        self.win.tray_available = self.tray is not None
        if should_warn_tray(indicator_created=self.tray is not None, host_present=host):
            if not self.model.data.settings.dismissed_tray_warning:
                self.win.add_notice(Notice(tray_notice_text(library_missing=self.tray is None), "tray"))

    def _toggle_pin(self) -> None:
        if self.win is not None:
            self.win.toggle_pin()

    def toggle_visible(self) -> None:
        if self.win is None:
            return
        if self.win.get_visible() and self.win.is_active():
            self.win.request_hide()
        else:
            self.win.reveal()

    def _retranslate_tray(self) -> None:
        if self.tray is not None and hasattr(self.tray, "_sync"):
            self.tray._sync()

    def open_task(self, list_id: str, task_id: str) -> None:
        if self.win is None:
            self._create_window()
        assert self.win is not None
        # Expand a collapsed chip and show a hidden window, then focus the task.
        self.win.focus_task(list_id, task_id)
        self.win.reveal()

    def quit_app(self) -> None:
        if self._quitting:
            return
        self._quitting = True
        if self.win is not None:
            self.win.allow_close = True
            self.win.save_geometry()
        self._persist()
        if self.notifier is not None:
            self.notifier.close()
        self.release()
        self.quit()

    def _on_window_destroy(self, *_args) -> None:
        if self._quitting:
            return
        self._quitting = True
        self._persist()
        if self.notifier is not None:
            self.notifier.close()
        self.release()
        GLib.idle_add(self.quit)

    def _persist(self) -> None:
        if self.store is None or self.model is None:
            return
        try:
            if self.win is not None and not self._quitting:
                self.win.save_geometry()
            else:
                self.store.save(self.model.data)
        except OSError:
            log.exception("退出时保存失败")

    def _arm_reminders(self) -> bool:
        self._fire_reminders()
        GLib.timeout_add_seconds(20, self._reminder_loop)
        return False

    def _reminder_loop(self) -> bool:
        if self._quitting:
            return False
        self._fire_reminders()
        return True

    def _fire_reminders(self) -> None:
        if self.model is None or self.notifier is None or self.store is None:
            return
        now = datetime.now()
        items = collect_reminders(
            self.model.data,
            now,
            self.model.data.settings.remind_lead_minutes,
        )
        if not items:
            return
        changed = False
        if len(items) > SUMMARY_LIMIT:
            if self._notify_summary(items):
                changed = self._mark_all(items)
        else:
            for item in items:
                if self._notify_one(item) and mark_reminded(self.model.data, item.task_id, item.due_key):
                    changed = True
        if changed:
            try:
                self.store.save(self.model.data)
            except OSError:
                log.exception("保存提醒状态失败")

    def _mark_all(self, items) -> bool:
        assert self.model is not None
        changed = False
        for item in items:
            if mark_reminded(self.model.data, item.task_id, item.due_key):
                changed = True
        return changed

    def _notify_icon(self) -> str | None:
        icon = icon_file(48)
        if icon.exists():
            return str(icon)
        return None

    def _notify_one(self, item) -> bool:
        assert self.notifier is not None
        when = format_due(item.due, datetime.now())
        body = t("notify_body", list=item.list_name, title=item.title, when=when)
        return self.notifier.notify(
            _kind_title(item.kind),
            body,
            on_open=lambda item=item: self.open_task(item.list_id, item.task_id),
            icon=self._notify_icon(),
        )

    def _notify_summary(self, items) -> bool:
        assert self.notifier is not None
        lines = [f"· {item.list_name} / {item.title}" for item in items[:8]]
        extra = len(items) - len(lines)
        if extra > 0:
            lines.append(t("notify_more", n=extra))
        first = items[0]
        return self.notifier.notify(
            t("notify_summary", n=len(items)),
            "\n".join(lines),
            on_open=lambda: self.open_task(first.list_id, first.task_id),
            icon=self._notify_icon(),
        )


def run(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        print(
            "无法启动：没有可用的图形会话（需要 DISPLAY 或 WAYLAND_DISPLAY）。",
            file=sys.stderr,
        )
        return 1
    app = StickyApplication()
    try:
        return int(app.run(argv))
    except Exception as exc:
        print(f"无法启动便签待办：{exc}", file=sys.stderr)
        return 1
