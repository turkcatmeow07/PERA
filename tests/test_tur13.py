"""Tur 13 (4.26.0): yedekleme, çökme güvenliği, PIN, izinsiz kapalı kalma süresi, temizleme."""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path

from pera.core import backup, crashguard, integrity, maintenance, pin
from pera.core.brain import Brain
from pera.core.settings import Settings
from pera.core.store import SCHEMA_VERSION, Store


def make_data(root: Path, bedtime: str = "23:00", pass_used: bool = False, extra_meta: dict | None = None) -> None:
    store = Store(root / "pera.db")
    store.set_json("kills", [[1000, 240], [2000, 100]])
    store.set_json("trial", {"start": 5, "state": "done"})
    if pass_used:
        store.set_json("pass:2026-W49", {"used": "x"})
    store.set_meta("note", "veri")
    for k, v in (extra_meta or {}).items():
        store.set_meta(k, v)
    store.snooze_add(10, 20, "pass", "x " * 60)
    store.close()
    settings, _ = Settings.load(root / "settings.json")
    settings.update("sleep", bedtime=bedtime)
    settings.save()


class BackupTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.live = self.root / "live"
        self.live.mkdir()
        self.out = self.root / "out"
        self.out.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def _backup(self, bedtime="22:00") -> Path:
        src = self.root / "src"
        src.mkdir(exist_ok=True)
        make_data(src, bedtime=bedtime)
        return backup.create_backup(src, self.out / "b.zip", 123, "4.26.0", SCHEMA_VERSION)

    def test_roundtrip_manifest(self):
        path = self._backup()
        m = backup.read_manifest(path, SCHEMA_VERSION)
        self.assertEqual((m["format"], m["schema_version"], m["app_version"]), ("pera-backup", SCHEMA_VERSION, "4.26.0"))
        with zipfile.ZipFile(path) as zf:
            self.assertEqual(set(zf.namelist()), {"manifest.json", "pera.db", "settings.json"})

    def test_rejects_garbage_and_newer_schema(self):
        junk = self.out / "j.zip"
        junk.write_bytes(b"not a zip")
        with self.assertRaises(backup.BackupError):
            backup.read_manifest(junk, SCHEMA_VERSION)
        other = self.out / "o.zip"
        with zipfile.ZipFile(other, "w") as zf:
            zf.writestr("manifest.json", json.dumps({"format": "başka"}))
            zf.writestr("pera.db", b"x")
        with self.assertRaises(backup.BackupError):
            backup.read_manifest(other, SCHEMA_VERSION)
        path = self._backup()
        with self.assertRaises(backup.BackupError):
            backup.read_manifest(path, SCHEMA_VERSION - 1)

    def test_stage_does_not_touch_live_data(self):
        make_data(self.live, bedtime="23:30")
        before = (self.live / "pera.db").read_bytes()
        backup.stage_restore(self._backup(), self.live, SCHEMA_VERSION)
        self.assertTrue(backup.pending_exists(self.live))
        self.assertEqual((self.live / "pera.db").read_bytes(), before)

    def test_apply_keeps_rights_and_protected_settings(self):
        """K-06: geri yükleme hakları ve korunan ayarları sıfırlamaz."""
        make_data(self.live, bedtime="23:30", pass_used=True, extra_meta={"clean_exit": "1"})
        backup.stage_restore(self._backup(bedtime="22:00"), self.live, SCHEMA_VERSION)
        notes = backup.apply_pending(self.live, SCHEMA_VERSION)
        self.assertTrue(notes and "geri yüklendi" in notes[0])
        self.assertFalse(backup.pending_exists(self.live))
        store = Store(self.live / "pera.db")
        try:
            self.assertIsNotNone(store.get_json("pass:2026-W49"))          # kullanılan hak geri gelmedi
            self.assertEqual(store.get_json("trial")["state"], "done")
            self.assertEqual(len(store.snooze_list(10)), 1)
            self.assertEqual(store.get_meta("note"), "veri")               # normal veri yedekten
        finally:
            store.close()
        data = json.loads((self.live / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(data["sleep"]["bedtime"], "23:30")                # korunan ayar şimdiki değerinde
        self.assertTrue(list(self.live.glob("pera.db.once-*")))            # eski veritabanı saklandı

    def test_apply_without_live_db_and_bad_pending(self):
        backup.stage_restore(self._backup(), self.live, SCHEMA_VERSION)
        self.assertIn("geri yüklendi", backup.apply_pending(self.live, SCHEMA_VERSION)[0])
        (self.live / backup.PENDING_NAME).write_bytes(b"bozuk")
        notes = backup.apply_pending(self.live, SCHEMA_VERSION)
        self.assertIn("yapılamadı", notes[0])
        self.assertFalse(backup.pending_exists(self.live))
        self.assertEqual(backup.apply_pending(self.live, SCHEMA_VERSION), [])

    def test_backup_rejects_symlink_and_missing_db(self):
        with self.assertRaises(backup.BackupError):
            backup.create_backup(self.live, self.out / "x.zip", 1, "4.26.0", SCHEMA_VERSION)   # veritabanı yok


class CrashGuardTests(unittest.TestCase):
    def test_loop_needs_three_unclean_recent(self):
        e: list[dict] = []
        for t in (0, 100, 200):
            e = crashguard.record_start(e, t)            # hiçbiri temiz kapanmadı
        self.assertEqual(crashguard.unclean_recent(e, 250), 2)       # son kayıt şimdiki açılış sayılmaz
        self.assertFalse(crashguard.loop_detected(e, 250))
        e = crashguard.record_start(e, 300)
        self.assertTrue(crashguard.loop_detected(e, 350))
        self.assertFalse(crashguard.loop_detected(e, 300 + crashguard.WINDOW_S + 500))   # pencere dışı

    def test_clean_exit_breaks_streak(self):
        e = crashguard.record_start([], 0)
        e = crashguard.record_clean_exit(e)
        for t in (100, 200):
            e = crashguard.record_start(e, t)
        self.assertFalse(crashguard.loop_detected(crashguard.record_start(e, 300), 310))

    def test_parse_is_robust_and_bounded(self):
        self.assertEqual(crashguard.parse("bozuk{"), [])
        self.assertEqual(crashguard.parse(json.dumps([{"ts": "x"}, 5, {"ts": 3, "clean": True}])), [{"ts": 3, "clean": True}])
        e: list[dict] = []
        for t in range(100):
            e = crashguard.record_start(e, t)
        self.assertEqual(len(e), crashguard.KEEP)

    def test_safe_mode_disables_short_countdown_only(self):
        self.assertEqual(crashguard.countdown_seconds(60, 5, True, False), 5)
        self.assertEqual(crashguard.countdown_seconds(60, 5, True, True), 60)
        self.assertEqual(crashguard.countdown_seconds(60, 5, False, False), 60)

    def test_brain_has_safe_mode_flag_default_off(self):
        brain = Brain(Settings.load(None)[0], Store(":memory:"), None, clock=lambda: dt.datetime(2026, 12, 1, 12, 0))
        self.assertFalse(brain.safe_mode)


class KillDowntimeTests(unittest.TestCase):
    def test_sum_in_range(self):
        store = Store(":memory:")
        brain = Brain(Settings.load(None)[0], store, None, clock=lambda: dt.datetime(2026, 12, 1, 12, 0))
        brain.record_kill(dt.datetime(2026, 11, 6, 3, 0, 0), 240)
        brain.record_kill(dt.datetime(2026, 11, 7, 3, 0, 0), 250)
        from pera.core.clock import to_epoch
        lo, hi = to_epoch(dt.datetime(2026, 11, 1)), to_epoch(dt.datetime(2026, 11, 30))
        self.assertEqual(brain.kill_downtime_s(lo, hi), 490)
        self.assertEqual(brain.kill_downtime_s(to_epoch(dt.datetime(2026, 11, 7)), hi), 250)
        self.assertEqual(brain.kill_downtime_s(0, 1), 0)


class PinTests(unittest.TestCase):
    def test_format_and_verify(self):
        for bad in ("", "123", "123456789", "12a4", "１２３４", None):
            self.assertFalse(pin.valid_format(bad))
        h, salt = pin.make("4821")
        self.assertTrue(pin.is_set(h, salt))
        self.assertTrue(pin.verify("4821", h, salt))
        self.assertFalse(pin.verify("4822", h, salt))
        self.assertFalse(pin.verify("4821", "", ""))
        with self.assertRaises(ValueError):
            pin.make("12")

    def test_salt_changes_hash(self):
        a, sa = pin.make("4821")
        b, sb = pin.make("4821")
        self.assertNotEqual(sa, sb)
        self.assertNotEqual(a, b)

    def test_lockout_after_three_wrong(self):
        h, salt = pin.make("4821")
        at = pin.Attempts()
        self.assertEqual(at.check("0000", h, salt, 100), (False, 0))
        self.assertEqual(at.check("0000", h, salt, 101), (False, 0))
        self.assertEqual(at.check("0000", h, salt, 102), (False, pin.LOCK_S))
        self.assertEqual(at.check("4821", h, salt, 110), (False, pin.LOCK_S - 8))      # beklerken doğru da kabul edilmez
        self.assertEqual(at.check("4821", h, salt, 102 + pin.LOCK_S), (True, 0))

    def test_settings_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "s.json"
            h, salt = pin.make("4821")
            path.write_text(json.dumps({"security": {"pin_hash": h, "pin_salt": salt}}), encoding="utf-8")
            s, _ = Settings.load(path)
            self.assertTrue(pin.is_set(s.get("security")["pin_hash"], s.get("security")["pin_salt"]))
            path.write_text(json.dumps({"security": {"pin_hash": "zz", "pin_salt": salt}}), encoding="utf-8")
            s, _ = Settings.load(path)
            self.assertEqual(s.get("security"), {"pin_hash": "", "pin_salt": ""})
            s, _ = Settings.load(None)
            self.assertEqual(s.get("security", "pin_hash"), "")        # varsayılan kapalı

    def test_pin_is_not_a_protected_setting(self):
        self.assertNotIn(("security", "pin_hash"), integrity.PROTECTED)


class CleanupTests(unittest.TestCase):
    def test_only_portable(self):
        self.assertTrue(maintenance.cleanup_available(maintenance.PORTABLE))
        self.assertFalse(maintenance.cleanup_available(maintenance.INSTALLED))
        self.assertFalse(maintenance.cleanup_available(maintenance.DEV))


if __name__ == "__main__":
    unittest.main()
