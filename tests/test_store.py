import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from pera.core.store import SCHEMA_VERSION, Store, _SCHEMA_V1, _SCHEMA_V2


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.s = Store(":memory:")
        self.addCleanup(self.s.close)

    def test_activity_extends_contiguous_same_state(self):
        self.s.add_activity("pera", "active", "code.exe", 0, 5)
        self.s.add_activity("pera", "active", "code.exe", 5, 10)
        self.assertEqual(self.s.activity_rows(0, 100), [(0, 10, "pera", "active", "code.exe")])

    def test_activity_new_row_when_app_changes(self):
        self.s.add_activity("pera", "active", "a.exe", 0, 5)
        self.s.add_activity("pera", "active", "b.exe", 5, 10)
        self.assertEqual(len(self.s.activity_rows(0, 100)), 2)

    def test_activity_overlap_trimmed(self):
        self.s.add_activity("pera", "active", "a.exe", 0, 10)
        self.s.add_activity("pera", "idle", None, 5, 15)
        rows = self.s.activity_rows(0, 100)
        self.assertEqual(rows[1][:2], (10, 15))

    def test_activity_gap_not_bridged(self):
        self.s.add_activity("pera", "active", "a.exe", 0, 5)
        self.s.add_activity("pera", "active", "a.exe", 60, 65)
        self.assertEqual(len(self.s.activity_rows(0, 100)), 2)

    def test_replace_range_is_idempotent(self):
        rows = [(0, 10, "active", "a.exe"), (10, 20, "idle", None)]
        for _ in range(3):
            self.s.replace_activity_range("aw", 0, 20, rows)
        self.assertEqual(len(self.s.activity_rows(0, 100)), 2)

    def test_pc_on_extends(self):
        self.s.add_pc_on(0, 5)
        self.s.add_pc_on(5, 10)
        self.assertEqual(self.s.pc_on_rows(0, 100), [(0, 10)])

    def test_snooze_active_and_end(self):
        sid = self.s.snooze_add(100, 200, "minutes", "gerekçe metni burada")
        self.assertIsNotNone(self.s.snooze_active(150))
        self.assertIsNone(self.s.snooze_active(250))
        self.s.snooze_end(sid, 160)
        self.assertIsNone(self.s.snooze_active(170))

    def test_tasks_roundtrip(self):
        tid = self.s.task_add("  rapor   yaz ", 10)
        self.assertEqual(self.s.task_list()[0]["text"], "rapor yaz")
        self.s.task_set_done(tid, True, 20)
        self.assertEqual(self.s.task_list(0)[0]["done_ts"], 20)
        with self.assertRaises(ValueError):
            self.s.task_add("   ", 1)

    def test_sql_injection_text_is_inert(self):
        self.s.task_add("x'); DROP TABLE tasks;--", 1)
        self.assertEqual(len(self.s.task_list()), 1)

    def test_delete_usage_and_purge(self):
        self.s.add_activity("pera", "active", "a.exe", 0, 100)
        self.s.add_activity("pera", "active", "b.exe", 1000, 1100)
        self.s.purge_older_than(500)
        self.assertEqual(len(self.s.activity_rows(0, 5000)), 1)
        self.s.delete_usage()
        self.assertEqual(self.s.activity_rows(0, 5000), [])

    def test_corrupt_file_is_quarantined(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.db"
            p.write_bytes(b"this is not a sqlite database" * 50)
            s = Store(p)
            self.assertTrue(s.recovered_from_corruption)
            s.set_meta("a", "b")
            self.assertEqual(s.get_meta("a"), "b")
            self.assertTrue(any(".corrupt-" in n for n in os.listdir(d)))
            s.close()

    def test_file_db_reopens_with_data(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.db"
            s = Store(p); s.set_meta("k", "v"); s.close()
            s2 = Store(p)
            self.assertEqual(s2.get_meta("k"), "v")
            s2.close()

    def test_v2_migration_removes_unused_protection_reports(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "legacy-v2.db"
            conn = sqlite3.connect(p)
            # Simulate a real v2 database, including the tables later migrations alter.
            conn.executescript(_SCHEMA_V1)
            conn.executescript(_SCHEMA_V2)
            conn.execute("CREATE TABLE protection_reports (id INTEGER PRIMARY KEY, ts INTEGER, rule TEXT, app TEXT, status TEXT)")
            conn.execute("PRAGMA user_version=2")
            conn.commit(); conn.close()
            # Close SQLite before TemporaryDirectory removes its files.
            # unittest.addCleanup runs after the context manager, which leaves
            # the database locked on Windows (WinError 32).
            with Store(p) as store:
                tables = {r[0] for r in store._all("SELECT name FROM sqlite_master WHERE type='table'")}
                self.assertNotIn("protection_reports", tables)
                self.assertEqual(store._one("PRAGMA user_version")[0], SCHEMA_VERSION)
                columns = {r[1] for r in store._all("PRAGMA table_info(focus_sessions)")}
                self.assertTrue({"purpose", "reflection"}.issubset(columns))

    def test_v1_legacy_database_migrates_and_preserves_data(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "legacy-v1.db"
            conn = sqlite3.connect(p)
            conn.executescript(_SCHEMA_V1)
            # 4.0.0'ın v1 şemasında bulunan ama 4.1'de kaldırılan tablo.
            conn.execute("CREATE TABLE protection_reports (id INTEGER PRIMARY KEY, ts INTEGER, rule TEXT, app TEXT, status TEXT)")
            conn.execute("INSERT INTO tasks(text,created_ts) VALUES(?,?)", ("Eski görev", 123))
            conn.execute("PRAGMA user_version=1")
            conn.commit(); conn.close()
            # Close SQLite before TemporaryDirectory removes its files.
            # unittest.addCleanup runs after the context manager, which leaves
            # the database locked on Windows (WinError 32).
            with Store(p) as store:
                self.assertEqual(store.task_list()[0]["text"], "Eski görev")
                self.assertEqual(store._one("PRAGMA user_version")[0], SCHEMA_VERSION)
                tables = {r[0] for r in store._all("SELECT name FROM sqlite_master WHERE type='table'")}
                self.assertNotIn("protection_reports", tables)
                columns = {r[1] for r in store._all("PRAGMA table_info(focus_sessions)")}
                self.assertTrue({"purpose", "reflection"}.issubset(columns))
                self.assertTrue(Path(str(p) + ".v1.bak").is_file())

    def test_focus_purpose_and_reflection_roundtrip(self):
        sid = self.s.focus_start("focus", 1500, 100, "  Raporu   bitir ")
        self.s.focus_end(sid, 1600, "completed")
        self.s.focus_set_reflection(sid, "  İlk bölümü tamamladım. ")
        row = self.s.focus_rows(0, 200)[0]
        self.assertEqual(row["purpose"], "Raporu bitir")
        self.assertEqual(row["reflection"], "İlk bölümü tamamladım.")

    def test_daily_checkin_roundtrip(self):
        day = "2026-11-08"
        first = self.s.daily_checkin_update(day, 100, wake_quality=3, morning_done=True)
        self.assertEqual(first["wake_quality"], 3)
        self.assertEqual(first["morning_done"], 1)
        second = self.s.daily_checkin_update(day, 200, evening_done=True)
        self.assertEqual(second["wake_quality"], 3)
        self.assertEqual(second["evening_done"], 1)
        self.assertEqual(self.s.daily_checkins(day, day)[0]["updated_ts"], 200)

    def test_wipe(self):
        self.s.task_add("a", 1)
        self.s.daily_checkin_update("2026-11-08", 1, wake_quality=2)
        self.s.wipe_everything()
        self.assertEqual(self.s.task_list(), [])
        self.assertIsNone(self.s.daily_checkin("2026-11-08")["wake_quality"])


class NotificationInboxTests(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.close)

    def test_unread_and_read_flow(self):
        a = self.store.notif_add(100, "eye", "Göze mola", "Uzağa bak")
        b = self.store.notif_add(200, "walk", "Yürüyüş", "Kısa tur")
        self.assertEqual(self.store.notif_unread_count(), 2)
        self.assertEqual([r["id"] for r in self.store.notif_list()], [b, a])        # yeniden eskiye
        self.store.notif_mark_read([a], 300)
        self.assertEqual(self.store.notif_unread_count(), 1)
        rows = {r["id"]: r for r in self.store.notif_list()}
        self.assertEqual(rows[a]["read_ts"], 300)
        self.assertIsNone(rows[b]["read_ts"])
        self.store.notif_mark_read(None, 400)                                        # tümü
        self.assertEqual(self.store.notif_unread_count(), 0)
        self.assertEqual({r["id"]: r for r in self.store.notif_list()}[a]["read_ts"], 300)   # eski okuma zamanı korunur

    def test_clear_wipe_and_cap(self):
        for i in range(320):
            self.store.notif_add(i, "eye", f"t{i}", "b")
        self.assertEqual(len(self.store.notif_list(1000)), 300)
        self.store.notif_clear()
        self.assertEqual(self.store.notif_list(), [])
        self.store.notif_add(1, "eye", "t", "b")
        self.store.wipe_everything()
        self.assertEqual(self.store.notif_list(), [])

    def test_purge_removes_old_notifications(self):
        self.store.notif_add(10, "eye", "eski", "b")
        self.store.notif_add(5000, "eye", "yeni", "b")
        self.store.purge_older_than(1000)
        self.assertEqual([r["title"] for r in self.store.notif_list()], ["yeni"])


if __name__ == "__main__":
    unittest.main()
