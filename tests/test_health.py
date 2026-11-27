"""Sağlık kontrolü: Windows sorguları sahte probe ile."""
import datetime as dt
import json
import unittest

from pera.core import health
from pera.core.brain import Brain, MemoryKV
from pera.core.messages import MessageBook
from pera.core.settings import Settings
from pera.core.store import Store


class FakeActivity:
    def snapshot(self):
        return None


class FakeProbe(health.Probe):
    def __init__(self, windows=True, frozen=True, guard=True, autostart=True, notif=True, kv=None):
        self.is_windows, self.frozen = windows, frozen
        self._guard, self._auto, self._notif, self._kv = guard, autostart, notif, kv or {}

    def guard_exists(self): return self._guard
    def autostart_registered(self): return self._auto
    def notifications_supported(self): return self._notif
    def kv_get(self, key): return self._kv.get(key)


class HealthTests(unittest.TestCase):
    NOW = dt.datetime(2026, 11, 6, 14, 0)

    def setUp(self):
        self.settings, _ = Settings.load(None)
        self.store = Store(":memory:")
        self.addCleanup(self.store.close)
        self.brain = Brain(self.settings, self.store, FakeActivity(), messages=MessageBook(None), kv=MemoryKV(), trial=False)

    def by_name(self, probe=None):
        return {c.name: c for c in health.collect(self.brain, probe or FakeProbe(), self.NOW)}

    def test_everything_fine_on_a_healthy_windows_install(self):
        from pera.core import integrity
        snap = integrity.dump(integrity.snapshot(self.settings))
        self.store.set_meta(integrity.SNAPSHOT_KEY, snap)
        checks = self.by_name(FakeProbe(kv={integrity.SNAPSHOT_KEY: snap}))
        for name in ("Gözcü görevi", "Windows ile başlatma", "Windows bildirimleri", "Zorunlu kapanış", "Deneme haftası",
                     "Windows saati", "Korunan ayarların kopyası", "İzinsiz kapatma (7 gün)"):
            self.assertEqual(checks[name].status, health.OK, (name, checks[name].detail))

    def test_missing_guard_and_autostart_are_failures(self):
        checks = self.by_name(FakeProbe(guard=False, autostart=False))
        self.assertEqual(checks["Gözcü görevi"].status, health.FAIL)
        self.assertEqual(checks["Windows ile başlatma"].status, health.FAIL)

    def test_disabled_settings_are_warnings_not_failures(self):
        self.settings.update("guard", enabled=False)
        self.settings.update("startup", launch_on_login=False)
        self.settings.update("night", shutdown_enabled=False)
        checks = self.by_name()
        self.assertEqual(checks["Gözcü görevi"].status, health.WARN)
        self.assertEqual(checks["Windows ile başlatma"].status, health.WARN)
        self.assertEqual(checks["Zorunlu kapanış"].status, health.WARN)

    def test_development_environment_is_informational(self):
        checks = self.by_name(FakeProbe(windows=False, frozen=False))
        self.assertEqual(checks["Gözcü görevi"].status, health.INFO)

    def test_absurd_plan_is_flagged(self):
        self.settings.update("sleep", bedtime="23:00", wake="23:30")
        self.assertEqual(self.by_name()["Zorunlu kapanış"].status, health.FAIL)

    def test_shutdown_test_record_is_interpreted(self):
        ts = int(self.NOW.timestamp())
        self.assertEqual(self.by_name()["Kapanış komutu testi"].status, health.INFO)
        for record, status in (({"ts": ts, "start_ok": True, "cancel_ok": True}, health.OK),
                               ({"ts": ts, "start_ok": True, "cancel_ok": False}, health.WARN),
                               ({"ts": ts, "start_ok": False, "cancel_ok": False}, health.FAIL)):
            self.store.set_meta("shutdown_test", json.dumps(record))
            self.assertEqual(self.by_name()["Kapanış komutu testi"].status, status, record)

    def test_kills_and_tampered_clock_show_up(self):
        self.brain.record_kill(self.NOW - dt.timedelta(days=1), 200)

        class Tampered:
            tampered = True
        checks = {c.name: c for c in health.collect(self.brain, FakeProbe(), self.NOW, Tampered())}
        self.assertEqual(checks["İzinsiz kapatma (7 gün)"].status, health.WARN)
        self.assertEqual(checks["Windows saati"].status, health.WARN)

    def test_trial_status_is_reported(self):
        brain = Brain(self.settings, self.store, FakeActivity(), messages=MessageBook(None), kv=MemoryKV(), trial=True)
        checks = {c.name: c for c in health.collect(brain, FakeProbe(), self.NOW)}
        self.assertEqual(checks["Deneme haftası"].status, health.INFO)
        self.assertIn("3 gece kaldı", checks["Deneme haftası"].detail)

    def test_report_text_has_version_checks_and_log_tail(self):
        text = health.report_text(health.collect(self.brain, FakeProbe(), self.NOW), "4.11.0", ["satır 1", "satır 2"])
        self.assertIn("Pera 4.11.0 sağlık raporu", text)
        self.assertIn("[tamam]", text)
        self.assertIn("satır 2", text)


if __name__ == "__main__":
    unittest.main()
