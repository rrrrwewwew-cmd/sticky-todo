import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import unittest

from sticky_todo.formatting import (
    format_due,
    format_due_key,
    next_monday,
    today_evening,
    tomorrow_evening,
)
from sticky_todo.model import TodoModel
from sticky_todo.reminders import collect_reminders, mark_reminded
from sticky_todo.theming import parse_freedesktop_color_scheme, resolve_dark


class FormattingTests(unittest.TestCase):
    def test_due_labels(self):
        now = datetime(2026, 12, 2, 9, 0)
        self.assertEqual(format_due(datetime(2026, 12, 2, 18, 30), now), "今天 18:30")
        self.assertEqual(format_due(datetime(2026, 12, 3, 9, 0), now), "明天 09:00")
        self.assertEqual(format_due(datetime(2026, 12, 1, 9, 0), now), "昨天 09:00")
        self.assertEqual(format_due(datetime(2026, 1, 5, 9, 0), now), "1月5日 09:00")
        self.assertEqual(format_due(datetime(2027, 1, 5, 9, 0), now), "2027年1月5日 09:00")

    def test_quick_dates(self):
        wednesday = datetime(2026, 12, 2, 15, 0)  # Wednesday
        self.assertEqual(wednesday.weekday(), 2)
        self.assertEqual(today_evening(wednesday), datetime(2026, 12, 2, 18, 0))
        self.assertEqual(tomorrow_evening(wednesday), datetime(2026, 12, 3, 18, 0))
        monday = next_monday(wednesday)
        self.assertEqual(monday, datetime(2026, 12, 7, 9, 0))
        self.assertEqual(next_monday(datetime(2026, 12, 7, 8, 0)), datetime(2026, 12, 14, 9, 0))
        self.assertEqual(format_due_key(monday), "2026-12-07T09:00")


class ReminderTests(unittest.TestCase):
    def _task(self, model, title, due, *, done=False, reminded=None):
        task = model.add_task(model.active_list().id, title)
        if due is not None:
            model.set_task_due(model.active_list().id, task.id, due)
        if reminded is not None:
            task.reminded_for = reminded
        if done:
            model.set_task_done(model.active_list().id, task.id, True)
        return task

    def test_lead_and_already_reminded(self):
        model = TodoModel()
        now = datetime(2026, 12, 2, 12, 0)
        soon = self._task(model, "十分钟后", "2026-12-02T12:10")
        later = self._task(model, "一小时后", "2026-12-02T13:00")
        done = self._task(model, "已完成", "2026-12-02T11:00", done=True)
        reminded = self._task(model, "已提醒", "2026-12-02T11:00", reminded="2026-12-02T11:00")
        self._task(model, "没有日期", None)
        due_now = collect_reminders(model.data, now, 0)
        self.assertEqual([item.title for item in due_now], [])
        early = collect_reminders(model.data, now, 15)
        self.assertEqual([item.title for item in early], ["十分钟后"])
        self.assertEqual(early[0].kind, "soon")
        self.assertNotIn(later.title, [item.title for item in early])
        overdue = collect_reminders(model.data, now, 0)
        # Move "soon" into the past by asking again at its due time.
        fired = collect_reminders(model.data, datetime(2026, 12, 2, 12, 10), 0)
        titles = [item.title for item in fired]
        self.assertIn(soon.title, titles)
        self.assertNotIn(done.title, titles)
        self.assertNotIn(reminded.title, titles)
        self.assertEqual(next(item.kind for item in fired if item.task_id == soon.id), "due")
        late = collect_reminders(model.data, datetime(2026, 12, 2, 12, 12), 0)
        self.assertEqual(next(item.kind for item in late if item.task_id == soon.id), "overdue")
        self.assertTrue(mark_reminded(model.data, soon.id, soon.due))
        self.assertEqual(collect_reminders(model.data, datetime(2026, 12, 2, 12, 12), 0), [])
        # Changing the due time arms another reminder.
        model.set_task_due(model.active_list().id, soon.id, "2026-12-02T12:20")
        again = collect_reminders(model.data, datetime(2026, 12, 2, 12, 20), 0)
        self.assertEqual([item.title for item in again], ["十分钟后"])
        # A stale due key must not mark the new time as already sent.
        self.assertFalse(mark_reminded(model.data, soon.id, "2026-12-02T12:10"))
        self.assertIsNone(soon.reminded_for)

    def test_negative_lead_is_treated_as_zero(self):
        model = TodoModel()
        self._task(model, "未来", "2026-12-02T12:05")
        now = datetime(2026, 12, 2, 12, 0)
        self.assertEqual(collect_reminders(model.data, now, -10), [])
        self.assertEqual(
            [item.title for item in collect_reminders(model.data, now + timedelta(minutes=5), -10)],
            ["未来"],
        )


class ThemeTests(unittest.TestCase):
    def test_resolve_dark(self):
        self.assertTrue(resolve_dark("dark", "prefer-light", "Adwaita", False))
        self.assertFalse(resolve_dark("light", "prefer-dark", "Adwaita-dark", True))
        self.assertTrue(resolve_dark("auto", "prefer-dark", "Adwaita", False))
        self.assertFalse(resolve_dark("auto", "prefer-light", "Adwaita-dark", True))
        self.assertTrue(resolve_dark("auto", "default", "Yaru-dark", False))
        self.assertFalse(resolve_dark("auto", "default", "Adwaita", False))
        self.assertTrue(resolve_dark("auto", None, "", True))
        self.assertEqual(resolve_dark("nope", "default", "Adwaita", False), False)
        # Freedesktop color-scheme: 1 dark, 2 light, 0 no preference.
        self.assertTrue(resolve_dark("auto", "default", "Adwaita", False, 1))
        self.assertFalse(resolve_dark("auto", "default", "Yaru-dark", True, 2))
        self.assertTrue(resolve_dark("auto", None, "Adwaita", False, 1))
        self.assertFalse(resolve_dark("auto", "", "Breeze-dark", True, 2))
        self.assertFalse(resolve_dark("auto", "default", "Adwaita", False, 0))
        self.assertTrue(resolve_dark("auto", None, "Breeze", True, 0))
        # An explicit GNOME preference still beats the portal and the theme name.
        self.assertTrue(resolve_dark("auto", "prefer-dark", "Adwaita", False, 2))
        self.assertFalse(resolve_dark("auto", "prefer-light", "Yaru-dark", True, 1))
        # Manual light or dark ignores the desktop until the user returns to auto.
        self.assertTrue(resolve_dark("dark", None, "Adwaita", False, 2))
        self.assertFalse(resolve_dark("light", "prefer-dark", "Adwaita-dark", True, 1))

    def test_parse_freedesktop_color_scheme(self):
        class Packed:
            def __init__(self, inner):
                self._inner = inner

            def unpack(self):
                return self._inner

        self.assertEqual(parse_freedesktop_color_scheme(1), 1)
        self.assertEqual(parse_freedesktop_color_scheme(2), 2)
        self.assertEqual(parse_freedesktop_color_scheme(0), 0)
        self.assertEqual(parse_freedesktop_color_scheme("prefer-dark"), 1)
        self.assertEqual(parse_freedesktop_color_scheme("prefer-light"), 2)
        self.assertEqual(parse_freedesktop_color_scheme((Packed(1),)), 1)
        self.assertIsNone(parse_freedesktop_color_scheme(None))
        self.assertIsNone(parse_freedesktop_color_scheme(9))
        self.assertIsNone(parse_freedesktop_color_scheme(True))


if __name__ == "__main__":
    unittest.main()
