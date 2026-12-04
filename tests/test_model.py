import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import unittest

from sticky_todo.model import (
    PRIORITIES,
    AppData,
    TodoModel,
    insertion_index,
    reorder_ids,
)


class ReorderTests(unittest.TestCase):
    def test_reorder_ids_matches_final_index(self):
        self.assertEqual(reorder_ids(["a", "b", "c", "d"], "b", 2), ["a", "c", "b", "d"])
        self.assertEqual(reorder_ids(["a", "b", "c", "d"], "c", 1), ["a", "c", "b", "d"])
        self.assertEqual(reorder_ids(["a", "b", "c", "d"], "a", 3), ["b", "c", "d", "a"])
        self.assertEqual(reorder_ids(["a", "b", "c", "d"], "d", 0), ["d", "a", "b", "c"])

    def test_insertion_index_uses_row_midpoint(self):
        spans = [(0, 10), (10, 10), (20, 10)]
        # Pointer in the top half of the third row, source is the first row.
        self.assertEqual(insertion_index(spans, 0, 24), 1)
        # Pointer past the midpoint of the last other rows lands at the end.
        self.assertEqual(insertion_index(spans, 0, 25), 2)
        # Dragging the last row above the first inserts at 0.
        self.assertEqual(insertion_index(spans, 2, 4), 0)


class ModelTests(unittest.TestCase):
    def test_fresh_lists_are_chinese(self):
        model = TodoModel()
        names = [item.name for item in model.data.lists]
        self.assertEqual(names, ["工作", "个人"])
        self.assertEqual(model.active_list().name, "工作")

    def test_list_crud(self):
        model = TodoModel()
        added = model.add_list("  学习\n")
        self.assertEqual(added.name, "学习")
        model.rename_list(added.id, "读书")
        self.assertEqual(added.name, "读书")
        with self.assertRaises(ValueError):
            model.rename_list(added.id, "   ")
        with self.assertRaises(ValueError):
            model.delete_list(model.data.lists[0].id)
            model.delete_list(model.data.lists[0].id)
            model.delete_list(model.data.lists[0].id)
        # Still one list after refusing to delete the last one: the raises above
        # stopped at the third delete only if two succeeded. Restart cleanly.
        model = TodoModel()
        extra = model.add_list("临时")
        model.delete_list(extra.id)
        self.assertEqual([item.name for item in model.data.lists], ["工作", "个人"])
        only = model.data.lists[0]
        model.delete_list(model.data.lists[1].id)
        with self.assertRaises(ValueError):
            model.delete_list(only.id)

    def test_tasks_subtasks_and_reorder(self):
        model = TodoModel()
        todo = model.active_list()
        first = model.add_task(todo.id, " 写周报 ")
        second = model.add_task(todo.id, "回邮件")
        self.assertEqual([task.title for task in todo.tasks], ["写周报", "回邮件"])
        with self.assertRaises(ValueError):
            model.add_task(todo.id, "  \n")
        model.set_task_priority(todo.id, first.id, "high")
        with self.assertRaises(ValueError):
            model.set_task_priority(todo.id, first.id, "urgent")
        model.set_task_due(todo.id, first.id, "2026-12-03T18:00")
        first.reminded_for = first.due
        model.set_task_due(todo.id, first.id, "2026-12-04T09:30")
        self.assertIsNone(first.reminded_for)
        model.set_task_due(todo.id, first.id, None)
        self.assertIsNone(first.due)
        sub = model.add_subtask(todo.id, first.id, "列提纲")
        self.assertTrue(first.expanded)
        model.add_subtask(todo.id, first.id, "写正文")
        model.set_subtask_done(todo.id, first.id, sub.id, True)
        self.assertTrue(sub.done)
        model.reorder_subtask(todo.id, first.id, sub.id, 1)
        self.assertEqual([item.title for item in first.subtasks], ["写正文", "列提纲"])
        self.assertTrue(model.move_task(todo.id, second.id, -1))
        self.assertEqual([task.title for task in todo.tasks], ["回邮件", "写周报"])
        self.assertFalse(model.move_task(todo.id, second.id, -1))
        removed = model.delete_task(todo.id, second.id)
        model.insert_task(todo.id, removed, 0)
        self.assertEqual(todo.tasks[0].id, second.id)

    def test_filters_and_search(self):
        model = TodoModel()
        todo = model.active_list()
        now = datetime(2026, 12, 2, 12, 0)
        open_task = model.add_task(todo.id, "买牛奶")
        done = model.add_task(todo.id, "交电费")
        model.set_task_done(todo.id, done.id, True)
        overdue = model.add_task(todo.id, "还书")
        model.set_task_due(todo.id, overdue.id, "2026-12-01T09:00")
        model.set_task_priority(todo.id, open_task.id, "low")
        model.add_subtask(todo.id, open_task.id, "低脂")
        visible = model.visible_tasks(todo.id, status="active", now=now)
        self.assertEqual([task.title for task in visible], ["买牛奶", "还书"])
        self.assertEqual(
            [task.title for task in model.visible_tasks(todo.id, status="done", now=now)],
            ["交电费"],
        )
        self.assertEqual(
            [task.title for task in model.visible_tasks(todo.id, status="overdue", now=now)],
            ["还书"],
        )
        self.assertEqual(
            [task.title for task in model.visible_tasks(todo.id, query="低脂", now=now)],
            ["买牛奶"],
        )
        self.assertEqual(
            [task.title for task in model.visible_tasks(todo.id, priority="low", now=now)],
            ["买牛奶"],
        )
        # A completed overdue task is not overdue.
        model.set_task_done(todo.id, overdue.id, True)
        self.assertEqual(model.visible_tasks(todo.id, status="overdue", now=now), [])
        soon = now + timedelta(minutes=5)
        model.set_task_done(todo.id, overdue.id, False)
        model.set_task_due(todo.id, overdue.id, "2026-12-02T12:05")
        self.assertEqual(model.visible_tasks(todo.id, status="overdue", now=soon)[0].id, overdue.id)

    def test_roundtrip_keeps_unicode_and_drops_bad_rows(self):
        model = TodoModel()
        task = model.add_task(model.active_list().id, "复习")
        model.add_subtask(model.active_list().id, task.id, "第一章")
        raw = model.data.to_dict()
        raw["lists"][0]["tasks"].append({"title": "   ", "done": False})
        raw["lists"][0]["tasks"].append("not-a-task")
        raw["active_list_id"] = "missing"
        loaded = AppData.from_dict(raw)
        self.assertEqual(loaded.lists[0].tasks[0].title, "复习")
        self.assertEqual(loaded.lists[0].tasks[0].subtasks[0].title, "第一章")
        self.assertEqual(len(loaded.lists[0].tasks), 1)
        self.assertEqual(loaded.active_list_id, loaded.lists[0].id)
        self.assertTrue(all(item in PRIORITIES for item in ("none", "low", "medium", "high")))


if __name__ == "__main__":
    unittest.main()
