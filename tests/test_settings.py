import json
import tempfile
import unittest
from pathlib import Path

from pera.core import settings as st


class SettingsTests(unittest.TestCase):
    def test_garbage_values_fall_back(self):
        d = st.normalize({"sleep": {"bedtime": "99:99", "wake": 5, "weekdays": "x"},
                          "tracking": {"aw_host": "evil.example.com", "aw_port": 999999}})
        self.assertEqual(d["sleep"]["bedtime"], "23:00")
        self.assertEqual(d["tracking"]["aw_host"], "127.0.0.1")
        self.assertEqual(d["tracking"]["aw_port"], 65535)

    def test_dark_is_first_run_default_and_budget_is_bounded(self):
        d = st.normalize({})
        self.assertEqual(d["theme"], "dark")
        self.assertEqual(d["reminders"]["daily_budget"], 8)
        self.assertEqual(st.normalize({"reminders": {"daily_budget": 999}})["reminders"]["daily_budget"], 30)

    def test_new_install_enables_autostart_for_the_night_lock(self):
        d = st.normalize({})
        self.assertTrue(d["startup"]["launch_on_login"])

    def test_legacy_settings_migrate_autostart_on_and_preserve_preferences(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "settings.json"
            path.write_text(json.dumps({
                "schema": 1,
                "setup_done": True,
                "sleep": {"bedtime": "21:30", "wake": "05:00"},
                "night": {"shutdown_enabled": True, "countdown_s": 5},
                "startup": {"launch_on_login": False, "start_minimized": True},
                "safety_migration": 1,
                "theme": "dark",
            }), encoding="utf-8")
            settings, notes = st.Settings.load(path)
            self.assertTrue(settings.get("startup", "launch_on_login"))
            self.assertEqual(settings.get("sleep", "bedtime"), "21:30")
            self.assertEqual(settings.get("sleep", "wake"), "05:00")
            self.assertTrue(settings.get("night", "shutdown_enabled"))  # reminders remain enabled
            self.assertTrue(any("otomatik başlaması açıldı" in note for note in notes))
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(saved["safety_migration"], 2)
            self.assertTrue(saved["startup"]["launch_on_login"])

    def test_only_loopback_hosts(self):
        for bad in ("192.168.1.5", "example.com", "0.0.0.0", 5):
            self.assertEqual(st.normalize({"tracking": {"aw_host": bad}})["tracking"]["aw_host"], "127.0.0.1")

    def test_save_load_roundtrip_and_atomic(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "settings.json"
            s, _ = st.Settings.load(path)
            s.set("sleep", "bedtime", "22:15")
            self.assertTrue(s.save())
            s2, notes = st.Settings.load(path)
            self.assertEqual(s2.get("sleep", "bedtime"), "22:15")
            self.assertEqual(notes, [])
            self.assertEqual([p.name for p in Path(d).iterdir()], ["settings.json"])  # artık geçici dosya yok

    def test_corrupt_file_is_preserved_aside(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "settings.json"
            path.write_text("{bozuk", encoding="utf-8")
            s, notes = st.Settings.load(path)
            self.assertTrue(notes)
            self.assertTrue(any("corrupt" in p.name for p in Path(d).iterdir()))
            self.assertEqual(s.get("sleep", "bedtime"), "23:00")

    def test_legacy_import_keeps_user_values(self):
        with tempfile.TemporaryDirectory() as d:
            legacy = Path(d) / "old.json"
            legacy.write_text(json.dumps({
                "times": {"bedtime": "21:30", "night_end": "05:00"}, "wake_time": "06:15",
                "wind_down_tasks": ["Su iç"], "theme": "dark", "pear_enabled": True, "pear_scale": 1.2,
                "password_hash": "x", "launch_on_startup": False}), encoding="utf-8")
            s, notes = st.Settings.load(Path(d) / "new.json", legacy_path=legacy)
            self.assertEqual(s.get("sleep", "bedtime"), "21:30")
            self.assertEqual(s.get("sleep", "wake"), "06:15")
            self.assertEqual(s.get("night", "checklist"), ["Su iç"])
            self.assertTrue(s.get("mascot", "enabled"))
            self.assertEqual(s.get("theme"), "dark")
            self.assertTrue(s.get("startup", "launch_on_login"))
            self.assertTrue(notes)
            self.assertNotIn("password", json.dumps(s.data))

    def test_excluded_apps_sanitized(self):
        d = st.normalize({"tracking": {"excluded_apps": ["C:\\x\\Chrome.EXE", "", 5, "a b;rm -rf"]}})
        self.assertEqual(d["tracking"]["excluded_apps"], ["chrome.exe"])


if __name__ == "__main__":
    unittest.main()
