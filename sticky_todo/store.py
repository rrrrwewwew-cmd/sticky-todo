"""Atomic JSON persistence under the user's data directory."""

from __future__ import annotations

import json
import os
from pathlib import Path

from sticky_todo.model import AppData
from sticky_todo.paths import DATA_DIR_NAME

CORRUPT_MESSAGE = "原来的数据文件无法读取，已备份为 data.json.bak，并新建了空白便签。"


class Store:
    def __init__(self, path: Path):
        self.path = Path(path)

    def load(self) -> tuple[AppData, str | None]:
        """Return data and an optional user-facing warning.

        A missing file starts a fresh notebook. A file that is not JSON is
        copied to ``data.json.bak`` and replaced conceptually by fresh data;
        the caller should save that fresh data.
        """
        if not self.path.exists():
            return AppData.fresh(), None
        try:
            text = self.path.read_text(encoding="utf-8")
            raw = json.loads(text)
            if not isinstance(raw, dict):
                raise ValueError("根节点不是对象")
            return AppData.from_dict(raw), None
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError, TypeError):
            self._backup_corrupt()
            return AppData.fresh(), CORRUPT_MESSAGE

    def save(self, data: AppData) -> None:
        parent = self.path.parent
        parent_existed = parent.exists()
        parent.mkdir(parents=True, exist_ok=True)
        # Only tighten a directory we own: the app data folder, or one this
        # save just created. Never chmod an existing parent like $HOME.
        if (not parent_existed) or parent.name == DATA_DIR_NAME:
            try:
                os.chmod(parent, 0o700)
            except OSError:
                pass
        payload = json.dumps(data.to_dict(), ensure_ascii=False, indent=2) + "\n"
        temporary = self.path.parent / (self.path.name + ".tmp")
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self.path)
        except Exception:
            try:
                if temporary.exists():
                    temporary.unlink()
            except OSError:
                pass
            raise
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    def _backup_corrupt(self) -> None:
        backup = self.path.parent / (self.path.name + ".bak")
        try:
            os.replace(self.path, backup)
        except OSError:
            return
