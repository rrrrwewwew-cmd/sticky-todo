import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import unittest

from sticky_todo.i18n import set_language, t
from sticky_todo.linux_deps import (
    FAMILIES,
    build_report,
    detect_family,
    user_messages,
)
from sticky_todo.session import (
    is_gnome_session,
    should_hide_to_tray,
    should_hint_gnome_relogin,
    should_recommend_gnome_extension,
    should_warn_tray,
)


class SessionTests(unittest.TestCase):
    def test_gnome_detection_ignores_other_desktops(self):
        self.assertTrue(is_gnome_session({"XDG_CURRENT_DESKTOP": "ubuntu:GNOME"}))
        self.assertTrue(is_gnome_session({"XDG_CURRENT_DESKTOP": "GNOME-Classic:GNOME"}))
        self.assertFalse(is_gnome_session({"XDG_CURRENT_DESKTOP": "KDE"}))
        self.assertFalse(is_gnome_session({"XDG_CURRENT_DESKTOP": "XFCE", "DESKTOP_SESSION": "xfce"}))
        self.assertFalse(is_gnome_session({"XDG_CURRENT_DESKTOP": "X-Cinnamon"}))
        self.assertFalse(is_gnome_session({"XDG_CURRENT_DESKTOP": "Unity"}))
        self.assertFalse(is_gnome_session({}))

    def test_extension_is_recommended_only_for_gnome_without_a_tray(self):
        self.assertFalse(
            should_recommend_gnome_extension(gnome=False, extension_enabled=False, tray_host_present=False)
        )
        self.assertFalse(
            should_recommend_gnome_extension(gnome=True, extension_enabled=True, tray_host_present=False)
        )
        self.assertFalse(
            should_recommend_gnome_extension(gnome=True, extension_enabled=False, tray_host_present=True)
        )
        self.assertTrue(
            should_recommend_gnome_extension(gnome=True, extension_enabled=False, tray_host_present=False)
        )
        self.assertTrue(
            should_recommend_gnome_extension(gnome=True, extension_enabled=None, tray_host_present=None)
        )
        self.assertTrue(
            should_hint_gnome_relogin(gnome=True, extension_enabled=True, tray_host_present=False)
        )
        self.assertFalse(
            should_hint_gnome_relogin(gnome=False, extension_enabled=True, tray_host_present=False)
        )

    def test_close_hides_only_when_a_tray_can_restore_the_window(self):
        self.assertFalse(should_hide_to_tray(tray_available=False, allow_close=False, host_present=True))
        self.assertFalse(should_hide_to_tray(tray_available=True, allow_close=True, host_present=True))
        self.assertFalse(should_hide_to_tray(tray_available=True, allow_close=False, host_present=False))
        self.assertTrue(should_hide_to_tray(tray_available=True, allow_close=False, host_present=True))
        # An unknown host keeps the previous behavior instead of quitting a working tray.
        self.assertTrue(should_hide_to_tray(tray_available=True, allow_close=False, host_present=None))

    def test_tray_warning(self):
        self.assertTrue(should_warn_tray(indicator_created=False, host_present=True))
        self.assertTrue(should_warn_tray(indicator_created=True, host_present=False))
        self.assertFalse(should_warn_tray(indicator_created=True, host_present=True))
        self.assertFalse(should_warn_tray(indicator_created=True, host_present=None))


class DependencyTests(unittest.TestCase):
    def test_family_detection(self):
        self.assertEqual(detect_family("ID=ubuntu\nID_LIKE=debian\n"), "debian")
        self.assertEqual(detect_family('ID=neon\nID_LIKE="ubuntu debian"\n'), "debian")
        self.assertEqual(detect_family("ID=linuxmint\nID_LIKE=ubuntu\n"), "debian")
        self.assertEqual(detect_family("ID=fedora\n"), "fedora")
        self.assertEqual(detect_family("ID=nobara\nID_LIKE=fedora\n"), "fedora")
        self.assertEqual(detect_family("ID=arch\n"), "arch")
        self.assertEqual(detect_family("ID=manjaro\nID_LIKE=arch\n"), "arch")
        self.assertEqual(detect_family("ID=opensuse-tumbleweed\nID_LIKE=opensuse\n"), "unknown")
        self.assertEqual(detect_family("", ["dnf"]), "fedora")
        self.assertEqual(detect_family("", ["pacman"]), "arch")
        self.assertEqual(detect_family("", ["apt-get"]), "debian")

    def test_debian_runtime_packages_match_the_ubuntu_install(self):
        debian = FAMILIES["debian"]
        self.assertEqual(
            list(debian.required),
            [
                "python3-gi",
                "gir1.2-gtk-3.0",
                "gir1.2-notify-0.7",
                "gir1.2-ayatanaappindicator3-0.1",
            ],
        )
        self.assertNotIn("gnome-shell-extension-appindicator", debian.required)
        self.assertIn("gnome-shell-extension-appindicator", debian.extension)
        self.assertIn("libayatana-appindicator-gtk3", FAMILIES["fedora"].required)
        self.assertIn("libayatana-appindicator", FAMILIES["arch"].required)
        self.assertNotIn("libayatana-appindicator-gtk3", FAMILIES["arch"].required)

    def test_kde_report_does_not_mention_the_extension(self):
        report = build_report(
            os_release="ID=fedora\n",
            commands=["dnf"],
            env={"XDG_CURRENT_DESKTOP": "KDE", "STICKY_TODO_TRAY_HOST": "0", "STICKY_TODO_EXTENSIONS": "none"},
            runtime={"gtk": False, "notify": True, "tray": False},
            tray_host=False,
            extension_ids=[],
        )
        self.assertEqual(report.family, "fedora")
        self.assertFalse(report.gnome)
        self.assertFalse(report.recommend_extension)
        self.assertIn("python3-gobject", report.missing_required)
        self.assertIn("gtk3", report.missing_required)
        self.assertIn("libayatana-appindicator-gtk3", report.missing_tray)
        text = "\n".join(user_messages(report))
        self.assertNotIn("gnome-shell-extension", text)
        self.assertNotIn("GNOME", text)
        self.assertIn("dnf install", report.install_required)

    def test_gnome_without_a_tray_recommends_the_extension_as_optional(self):
        report = build_report(
            os_release="ID=ubuntu\nID_LIKE=debian\n",
            env={
                "XDG_CURRENT_DESKTOP": "ubuntu:GNOME",
                "STICKY_TODO_TRAY_HOST": "0",
                "STICKY_TODO_EXTENSIONS": "none",
            },
            runtime={"gtk": True, "notify": True, "tray": True},
            tray_host=False,
            extension_ids=[],
        )
        self.assertTrue(report.recommend_extension)
        self.assertNotIn("gnome-shell-extension-appindicator", report.required)
        text = "\n".join(user_messages(report))
        self.assertIn("可选", text)
        self.assertIn("不是运行所必需的", text)
        self.assertIn("gnome-shell-extension-appindicator", text)

    def test_gnome_with_a_tray_host_stays_quiet(self):
        report = build_report(
            os_release="ID=ubuntu\n",
            env={"XDG_CURRENT_DESKTOP": "GNOME", "STICKY_TODO_EXTENSIONS": "none"},
            runtime={"gtk": True, "notify": True, "tray": True},
            tray_host=True,
            extension_ids=[],
        )
        self.assertFalse(report.recommend_extension)
        self.assertEqual(user_messages(report), [])


class TrayMessageTests(unittest.TestCase):
    def tearDown(self):
        set_language("zh_CN")

    def test_messages_do_not_assume_gnome(self):
        try:
            from sticky_todo.ui.tray import TRAY_MISSING_TEXT, tray_notice_text
        except Exception as exc:
            self.skipTest(f"tray module unavailable: {exc}")
        set_language("zh_CN")
        self.assertEqual(TRAY_MISSING_TEXT, t("tray_missing"))
        generic = tray_notice_text(gnome=False, library_missing=True)
        self.assertNotIn("GNOME", generic)
        self.assertNotIn("扩展", generic)
        self.assertIn("Ayatana", generic)
        host_only = tray_notice_text(gnome=False, library_missing=False)
        self.assertNotIn("GNOME", host_only)
        self.assertNotIn("扩展", host_only)
        self.assertNotIn("Ayatana", host_only)
        gnome = tray_notice_text(gnome=True, library_missing=False)
        self.assertIn("GNOME", gnome)
        self.assertIn("扩展", gnome)
        self.assertNotIn("Ayatana", gnome)
        set_language("en")
        generic_en = tray_notice_text(gnome=False, library_missing=True)
        self.assertNotIn("GNOME", generic_en)
        self.assertNotIn("extension", generic_en.lower())
        gnome_en = tray_notice_text(gnome=True, library_missing=False)
        self.assertIn("GNOME", gnome_en)
        self.assertIn("extension", gnome_en.lower())
        self.assertNotIn("Ayatana", gnome_en)


class KeepAboveTests(unittest.TestCase):
    def test_popup_stacking_stays_off_wayland_and_keep_above_is_best_effort(self):
        try:
            from sticky_todo.ui.windowing import apply_keep_above, place_popup_above
        except Exception as exc:
            self.skipTest(f"windowing module unavailable: {exc}")

        class Popup:
            def __init__(self):
                self.calls = []

            def raise_(self):
                self.calls.append("raise")

            def set_keep_above(self, value):
                self.calls.append(("above", value))

        popup = Popup()
        place_popup_above(popup, True, x11=False)
        self.assertEqual(popup.calls, [])
        place_popup_above(popup, True, x11=True)
        self.assertEqual(popup.calls, ["raise", ("above", True)])
        place_popup_above(None, True, x11=True)

        class Note:
            def __init__(self):
                self.above = None

            def set_keep_above(self, value):
                self.above = value

        note = Note()
        apply_keep_above(note, True)
        self.assertTrue(note.above)
        apply_keep_above(note, False)
        self.assertFalse(note.above)

        class Rejected:
            def set_keep_above(self, _value):
                raise RuntimeError("compositor ignored keep-above")

        apply_keep_above(Rejected(), True)
        apply_keep_above(None, True)


if __name__ == "__main__":
    unittest.main()
