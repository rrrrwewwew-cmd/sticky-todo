import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import unittest

from sticky_todo.i18n import set_language, t
from sticky_todo.paths import icon_file
from sticky_todo.shortcuts_data import SHORTCUTS


class IconAndShortcutTests(unittest.TestCase):
    def test_icons_exist(self):
        for size in (22, 24, 32, 48, 64):
            path = icon_file(size)
            self.assertTrue(path.exists(), path)
            self.assertGreater(path.stat().st_size, 50)
        svg = icon_file(0).read_text(encoding="utf-8")
        self.assertIn("<svg", svg)

    def test_shortcuts_are_chinese(self):
        set_language("zh_CN")
        keys = {item[0] for item in SHORTCUTS}
        for required in ("Ctrl+N", "Ctrl+F", "Ctrl+P", "Ctrl+Q", "Ctrl+W", "Ctrl+M", "Delete", "F2"):
            self.assertIn(required, keys)
        for _keys, description in SHORTCUTS:
            text = t(description)
            self.assertTrue(any("\u4e00" <= char <= "\u9fff" for char in text), text)


def _gtk_available():
    try:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk
    except Exception:
        return False
    result = Gtk.init_check([])
    ok = result[0] if isinstance(result, tuple) else bool(result)
    return bool(ok)


@unittest.skipUnless(_gtk_available(), "GTK display is not available")
class UiTests(unittest.TestCase):
    def test_css_parses(self):
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk

        from sticky_todo.ui.theme import CSS_DARK, CSS_LIGHT

        for css in (CSS_LIGHT, CSS_DARK):
            errors = []
            provider = Gtk.CssProvider()
            provider.connect(
                "parsing-error",
                lambda _provider, _section, error, bucket=errors: bucket.append(error.message),
            )
            loaded = provider.load_from_data(css.encode("utf-8"))
            self.assertNotEqual(loaded, False)
            self.assertEqual(errors, [])

    def test_modules_import_and_window_exercises(self):
        from sticky_todo.ui import list_popover, popovers, reorder, task_row, theme, tray, window
        from sticky_todo.selftest import exercise

        del list_popover, popovers, reorder, task_row, theme, tray, window
        exercise()

    def test_tray_symbol_imports(self):
        from sticky_todo.ui.tray import TRAY_MISSING_TEXT, try_create_tray

        self.assertIn("托盘", TRAY_MISSING_TEXT)
        # Creating the indicator must not raise when the typelib is installed.
        # A missing panel is fine; the object can exist without one.
        tray = try_create_tray(
            is_visible=lambda: False,
            is_pinned=lambda: True,
            on_toggle=lambda: None,
            on_pin=lambda: None,
            on_quit=lambda: None,
        )
        self.assertIsNotNone(tray)


if __name__ == "__main__":
    unittest.main()
