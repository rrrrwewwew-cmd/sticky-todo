"""libnotify wrapper. Notifications are optional if the typelib is missing."""

from __future__ import annotations

import logging

log = logging.getLogger(__name__)


class Notifier:
    def __init__(self) -> None:
        self.available = False
        self._Notify = None
        self._alive: list = []
        self._logged_failure = False
        try:
            import gi

            gi.require_version("Notify", "0.7")
            from gi.repository import Notify
        except Exception as exc:
            log.warning("libnotify 不可用：%s", exc)
            return
        try:
            if not Notify.is_initted():
                from sticky_todo.i18n import t

                if not Notify.init(t("app_name")):
                    log.warning("通知服务初始化失败")
                    return
        except Exception as exc:
            log.warning("无法初始化通知：%s", exc)
            return
        self._Notify = Notify
        self.available = True

    def notify(self, title: str, body: str, on_open=None, icon: str | None = None) -> bool:
        if not self.available or self._Notify is None:
            return False
        icon_name = icon or "appointment-soon"
        try:
            note = self._Notify.Notification.new(title, body, icon_name)
            note.set_urgency(self._Notify.Urgency.NORMAL)
            note.set_timeout(self._Notify.EXPIRES_DEFAULT)
            try:
                note.set_hint_string("desktop-entry", "dev.stickytodo.StickyTodo")
            except Exception:
                pass
            if on_open is not None:
                def action(_notification, _action_name, *rest):
                    try:
                        on_open()
                    except Exception:
                        log.exception("打开通知对应的任务失败")

                try:
                    from sticky_todo.i18n import t

                    note.add_action("default", t("notify_open"), action, None)
                except TypeError:
                    from sticky_todo.i18n import t

                    note.add_action("default", t("notify_open"), action)
            result = note.show()
            if result is False:
                self._log_once("通知服务没有接受这条提醒")
                return False
            self._alive.append(note)
            note.connect("closed", self._on_closed)
            return True
        except Exception as exc:
            self._log_once(str(exc))
            return False

    def _on_closed(self, note, *_rest) -> None:
        if note in self._alive:
            self._alive.remove(note)

    def _log_once(self, message: str) -> None:
        if not self._logged_failure:
            self._logged_failure = True
            log.warning("桌面通知发送失败：%s", message)

    def close(self) -> None:
        if self._Notify is not None and self.available:
            try:
                self._Notify.uninit()
            except Exception:
                pass
        self.available = False
        self._alive.clear()
