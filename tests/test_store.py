import json
import os
import stat
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import unittest

from sticky_todo.model import TodoModel
from sticky_todo.store import CORRUPT_MESSAGE, Store


class StoreTests(unittest.TestCase):
    def test_roundtrip_and_permissions(self):
        root = Path(self.id().replace(".", "_"))
        # Keep the temp dir inside the system temp via unittest's default tmp.
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sticky-todo" / "data.json"
            store = Store(path)
            data, warning = store.load()
            self.assertIsNone(warning)
            model = TodoModel(data)
            model.add_task(model.active_list().id, "中文任务")
            store.save(model.data)
            self.assertFalse(path.with_name(path.name + ".tmp").exists())
            mode = stat.S_IMODE(path.stat().st_mode)
            self.assertEqual(mode, 0o600)
            parent_mode = stat.S_IMODE(path.parent.stat().st_mode)
            self.assertEqual(parent_mode, 0o700)
            loaded, warning = Store(path).load()
            self.assertIsNone(warning)
            self.assertEqual(loaded.lists[0].tasks[0].title, "中文任务")
            self.assertEqual(loaded.active_list_id, model.data.active_list_id)
        del root

    def test_corrupt_file_is_backed_up(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.json"
            path.write_text("{ this is not json", encoding="utf-8")
            data, warning = Store(path).load()
            self.assertEqual(warning, CORRUPT_MESSAGE)
            self.assertEqual([item.name for item in data.lists], ["工作", "个人"])
            backup = Path(tmp) / "data.json.bak"
            self.assertEqual(backup.read_text(encoding="utf-8"), "{ this is not json")
            self.assertFalse(path.exists())

    def test_does_not_chmod_existing_unrelated_parent(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp)
            os.chmod(parent, 0o755)
            path = parent / "notes.json"
            Store(path).save(TodoModel().data)
            self.assertEqual(stat.S_IMODE(parent.stat().st_mode), 0o755)

    def test_partial_json_keeps_good_tasks(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.json"
            payload = {
                "version": 1,
                "active_list_id": "list-1",
                "lists": [
                    {
                        "id": "list-1",
                        "name": "工作",
                        "order": 0,
                        "tasks": [
                            {"id": "t1", "title": "还在", "done": False, "order": 0, "subtasks": []},
                            {"id": "t2", "title": "", "done": False},
                        ],
                    }
                ],
                "window": {"width": 10, "height": 10, "pinned": False},
                "settings": {"theme": "nope", "remind_lead_minutes": -5},
            }
            path.write_text(json.dumps(payload), encoding="utf-8")
            data, warning = Store(path).load()
            self.assertIsNone(warning)
            self.assertEqual(data.lists[0].tasks[0].title, "还在")
            self.assertGreaterEqual(data.window.width, 320)
            self.assertGreaterEqual(data.window.height, 400)
            self.assertFalse(data.window.pinned)
            self.assertEqual(data.settings.theme, "auto")
            self.assertEqual(data.settings.remind_lead_minutes, 0)

    def test_manual_theme_survives_save(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sticky-todo" / "data.json"
            store = Store(path)
            data, warning = store.load()
            self.assertIsNone(warning)
            model = TodoModel(data)
            for choice in ("dark", "light", "auto"):
                model.data.settings.theme = choice
                store.save(model.data)
                loaded, warning = Store(path).load()
                self.assertIsNone(warning)
                self.assertEqual(loaded.settings.theme, choice)


if __name__ == "__main__":
    unittest.main()
