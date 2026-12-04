import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import unittest

ROOT = Path(__file__).resolve().parents[1]


class InstallTests(unittest.TestCase):
    def test_desktop_template_and_script_syntax(self):
        template = (ROOT / "packaging" / "sticky-todo.desktop.in").read_text(encoding="utf-8")
        self.assertIn("Name=便签待办", template)
        self.assertIn("Exec=@EXEC@", template)
        self.assertIn("Icon=@ICON@", template)
        self.assertIn("Type=Application", template)
        subprocess.run(["bash", "-n", str(ROOT / "install.sh")], check=True)
        subprocess.run(["bash", "-n", str(ROOT / "sticky-todo")], check=True)

    def test_install_and_uninstall_roundtrip(self):
        env = os.environ.copy()
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            home.mkdir()
            env["HOME"] = str(home)
            env["XDG_DATA_HOME"] = str(home / ".local" / "share")
            subprocess.run(["bash", str(ROOT / "install.sh")], cwd=ROOT, env=env, check=True)
            launcher = home / ".local" / "bin" / "sticky-todo"
            program = home / ".local" / "lib" / "sticky-todo" / "sticky-todo"
            desktop = home / ".local" / "share" / "applications" / "dev.stickytodo.StickyTodo.desktop"
            autostart = home / ".config" / "autostart" / "dev.stickytodo.StickyTodo.desktop"
            self.assertTrue(program.is_file())
            self.assertTrue(launcher.is_symlink())
            self.assertTrue(stat.S_IXUSR & program.stat().st_mode)
            text = desktop.read_text(encoding="utf-8")
            self.assertIn("Name=便签待办", text)
            self.assertIn(str(program), text)
            self.assertNotIn("@EXEC@", text)
            auto = autostart.read_text(encoding="utf-8")
            self.assertIn("X-GNOME-Autostart-enabled=true", auto)
            icon = home / ".local" / "share" / "icons" / "hicolor" / "48x48" / "apps" / "sticky-todo.png"
            self.assertTrue(icon.is_file())
            data = home / ".local" / "share" / "sticky-todo" / "data.json"
            data.parent.mkdir(parents=True, exist_ok=True)
            data.write_text("{}\n", encoding="utf-8")
            subprocess.run(
                ["bash", str(ROOT / "install.sh"), "--uninstall"],
                cwd=ROOT,
                env=env,
                check=True,
            )
            self.assertFalse(launcher.exists())
            self.assertFalse(program.exists())
            self.assertFalse(desktop.exists())
            self.assertFalse(autostart.exists())
            self.assertTrue(data.exists(), "uninstall must keep the user's notes")


if __name__ == "__main__":
    unittest.main()
