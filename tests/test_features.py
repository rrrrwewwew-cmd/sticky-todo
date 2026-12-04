import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import unittest

from sticky_todo.i18n import get_language, normalize_language, set_language, t
from sticky_todo.ics_import import parse_vtodos
from sticky_todo.model import AppData, TodoModel, today_remaining
from sticky_todo.recurrence import advance_due


SAMPLE_ICS = """\
BEGIN:VCALENDAR
BEGIN:VTODO
UID:one
SUMMARY:买牛奶
DESCRIPTION:低脂\\n两瓶
DUE:20261203T180000
PRIORITY:1
RRULE:FREQ=DAILY
END:VTODO
BEGIN:VTODO
UID:two
SUMMARY:写周报
DUE;VALUE=DATE:20261205
STATUS:COMPLETED
PERCENT-COMPLETE:100
RRULE:FREQ=WEEKLY
END:VTODO
BEGIN:VTODO
SUMMARY:
DESCRIPTION:没有标题
END:VTODO
BEGIN:VTODO
SUMMARY:跨行
 标题
PRIORITY:5
END:VTODO
END:VCALENDAR
"""


class RecurrenceTests(unittest.TestCase):
    def test_advance_keeps_clock_and_skips_the_past(self):
        now = datetime(2026, 12, 2, 12, 0)
        self.assertEqual(advance_due("2026-12-03T18:00", "daily", now), "2026-12-04T18:00")
        self.assertEqual(advance_due("2026-12-01T09:00", "daily", now), "2026-12-03T09:00")
        self.assertEqual(advance_due("2026-12-02T18:00", "weekly", now), "2026-12-09T18:00")
        self.assertEqual(advance_due(None, "daily", now), "2026-12-03T12:00")

    def test_completing_a_recurring_task_rolls_forward(self):
        model = TodoModel()
        task = model.add_task(model.active_list().id, "浇花")
        model.set_task_due(model.active_list().id, task.id, "2026-12-02T18:00")
        model.set_task_recurrence(model.active_list().id, task.id, "daily")
        model.add_subtask(model.active_list().id, task.id, "检查土")
        model.set_subtask_done(model.active_list().id, task.id, task.subtasks[0].id, True)
        task.reminded_for = task.due
        rolled = model.set_task_done(
            model.active_list().id,
            task.id,
            True,
            now=datetime(2026, 12, 2, 19, 0),
        )
        self.assertEqual(rolled, "2026-12-03T18:00")
        self.assertFalse(task.done)
        self.assertIsNone(task.reminded_for)
        self.assertFalse(task.subtasks[0].done)
        # A normal task still just completes.
        other = model.add_task(model.active_list().id, "一次性")
        self.assertIsNone(model.set_task_done(model.active_list().id, other.id, True))
        self.assertTrue(other.done)


class FilterAndLoadTests(unittest.TestCase):
    def test_today_and_scheduled_filters(self):
        model = TodoModel()
        now = datetime(2026, 12, 2, 9, 0)
        today = model.add_task(model.active_list().id, "今天的")
        model.set_task_due(model.active_list().id, today.id, "2026-12-02T18:00")
        later = model.add_task(model.active_list().id, "以后")
        model.set_task_due(model.active_list().id, later.id, "2026-12-20T18:00")
        model.add_task(model.active_list().id, "没有日期")
        self.assertEqual(
            [task.title for task in model.visible_tasks(model.active_list().id, status="today", now=now)],
            ["今天的"],
        )
        scheduled = model.visible_tasks(model.active_list().id, status="scheduled", now=now)
        self.assertEqual([task.title for task in scheduled], ["今天的", "以后"])

    def test_today_remaining_counts_every_list(self):
        model = TodoModel()
        now = datetime(2026, 12, 2, 8, 0)
        first = model.add_task(model.data.lists[0].id, "工作今天")
        model.set_task_due(model.data.lists[0].id, first.id, "2026-12-02T10:00")
        second = model.add_task(model.data.lists[1].id, "个人今天")
        model.set_task_due(model.data.lists[1].id, second.id, "2026-12-02T21:00")
        done = model.add_task(model.data.lists[0].id, "已完成")
        model.set_task_due(model.data.lists[0].id, done.id, "2026-12-02T11:00")
        model.set_task_done(model.data.lists[0].id, done.id, True)
        self.assertEqual(today_remaining(model.data, now), 2)

    def test_old_json_still_loads(self):
        raw = {
            "version": 1,
            "active_list_id": "list-1",
            "lists": [
                {
                    "id": "list-1",
                    "name": "工作",
                    "order": 0,
                    "tasks": [
                        {
                            "id": "t1",
                            "title": "旧任务",
                            "done": False,
                            "priority": "high",
                            "due": "2026-12-02T18:00",
                            "order": 0,
                            "subtasks": [],
                        }
                    ],
                }
            ],
            "window": {"width": 400, "height": 600, "pinned": True},
            "settings": {"remind_lead_minutes": 15, "theme": "auto"},
        }
        data = AppData.from_dict(raw)
        task = data.lists[0].tasks[0]
        self.assertEqual(task.title, "旧任务")
        self.assertEqual(task.notes, "")
        self.assertIsNone(task.recurrence)
        self.assertIsNone(data.lists[0].color)
        self.assertFalse(data.window.collapsed)
        self.assertIsNone(data.window.chip_x)
        self.assertEqual(data.settings.language, "zh_CN")
        self.assertEqual(data.settings.remind_lead_minutes, 15)
        self.assertTrue(data.window.pinned)

    def test_notes_color_roundtrip(self):
        model = TodoModel()
        task = model.add_task(model.active_list().id, "带备注")
        model.set_task_notes(model.active_list().id, task.id, "  第一行\n第二行  ")
        self.assertEqual(task.notes, "第一行\n第二行")
        color = model.cycle_list_color(model.active_list().id)
        self.assertEqual(color, "red")
        loaded = AppData.from_dict(model.data.to_dict())
        self.assertEqual(loaded.lists[0].tasks[0].notes, "第一行\n第二行")
        self.assertEqual(loaded.lists[0].color, "red")


class ImportAndLanguageTests(unittest.TestCase):
    def tearDown(self):
        set_language("zh_CN")

    def test_parse_vtodos(self):
        tasks = parse_vtodos(SAMPLE_ICS)
        self.assertEqual([task.title for task in tasks], ["买牛奶", "写周报", "跨行标题"])
        self.assertEqual(tasks[0].notes, "低脂\n两瓶")
        self.assertEqual(tasks[0].due, "2026-12-03T18:00")
        self.assertEqual(tasks[0].priority, "high")
        self.assertEqual(tasks[0].recurrence, "daily")
        self.assertFalse(tasks[0].done)
        self.assertTrue(tasks[1].done)
        self.assertEqual(tasks[1].due, "2026-12-05T18:00")
        self.assertEqual(tasks[1].recurrence, "weekly")
        self.assertEqual(tasks[2].priority, "medium")

    def test_import_is_independent_copy(self):
        model = TodoModel()
        tasks = parse_vtodos(SAMPLE_ICS)
        count = model.import_external_tasks("GNOME 待办", tasks)
        self.assertEqual(count, 3)
        imported = next(item for item in model.data.lists if item.name == "GNOME 待办")
        self.assertEqual(model.data.active_list_id, imported.id)
        self.assertEqual(imported.tasks[0].title, "买牛奶")
        # Editing the imported task does not require the original objects.
        imported.tasks[0].title = "改过了"
        self.assertEqual(tasks[0].title, "买牛奶")

    def test_language_switch_covers_settings_strings(self):
        set_language("zh_CN")
        self.assertEqual(t("language"), "语言")
        self.assertEqual(t("import_gnome"), "从 GNOME 待办导入")
        self.assertEqual(normalize_language("en-US"), "en")
        set_language("en")
        self.assertEqual(get_language(), "en")
        self.assertEqual(t("language"), "Language")
        self.assertEqual(t("show_on_start"), "Show window on startup")
        self.assertEqual(t("filter_today"), "Today")
        self.assertEqual(t("filter_scheduled"), "Scheduled")
        self.assertEqual(t("chip_today", n=2), "Today 2")
        self.assertIn("No GNOME", t("import_none", path="/tmp"))
        # Unknown keys fall back to Chinese, then the key itself.
        self.assertEqual(t("empty_title"), "This note is empty")
        set_language("zh_CN")
        self.assertEqual(t("not-a-key"), "not-a-key")
        self.assertEqual(normalize_language("nope"), "zh_CN")


if __name__ == "__main__":
    unittest.main()
