"""Tur 7 (4.16.0): odak ölçümleri. Şema 8 geçişi, başlama gecikmesi, "Dağıldım" beyanı, kaldığın yer notu, özet/dışa aktarma gizliliği."""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from pera.activity.service import Snapshot
from pera.core import exportdata, focusstats
from pera.core import settings as st
from pera.core.brain import Brain
from pera.core.clock import to_epoch
from pera.core.focus import FocusManager
from pera.core.messages import MessageBook
from pera.core.settings import Settings
from pera.core.store import SCHEMA_VERSION, Store
from pera.core.weekly import build_weekly_summary

D = dt.datetime


def focus_cfg(**over) -> dict:
    cfg = st.normalize({})["focus"]
    cfg["auto_break"] = False
    cfg.update(over)
    return cfg


class SchemaEightTests(unittest.TestCase):
    def test_v7_database_migrates_with_backup_and_keeps_focus_data(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "v7.db"
            with Store(p) as store:
                sid = store.focus_start("focus", 1500, 1000, purpose="Rapor")
                store.focus_end(sid, 2500, "completed")
                store.focus_set_reflection(sid, "kaldığım yer")
            conn = sqlite3.connect(p)
            for column in ("start_delay_s", "distract_count", "first_distract_s"):      # v7 görünümü
                conn.execute(f"ALTER TABLE focus_sessions DROP COLUMN {column}")
            for stmt in ("DROP TABLE deadlines", "ALTER TABLE tasks DROP COLUMN floor_text", "ALTER TABLE daily_checkins DROP COLUMN plan_focus_min",
                         "DROP TABLE anchors", "ALTER TABLE tasks DROP COLUMN plan_day", "ALTER TABLE daily_checkins DROP COLUMN energy"):
                conn.execute(stmt)                                                      # şema 9 eklentileri de yokmuş gibi
            conn.execute("PRAGMA user_version=7")
            conn.commit()
            conn.close()
            with Store(p) as store:
                self.assertEqual(store._one("PRAGMA user_version")[0], SCHEMA_VERSION)
                row = store.focus_rows(0, 5000)[0]
                self.assertEqual((row["purpose"], row["reflection"], row["actual_s"]), ("Rapor", "kaldığım yer", 1500))
                self.assertEqual((row["start_delay_s"], row["distract_count"], row["first_distract_s"]), (None, 0, None))
            self.assertTrue(Path(f"{p}.v7.bak").exists(), "şema yükseltme yedeği alınmalı")

    def test_fresh_database_has_new_columns(self):
        with Store(":memory:") as store:
            sid = store.focus_start("focus", 60, 10, start_delay_s=42)
            row = store.focus_rows(0, 100)[0]
            self.assertEqual((row["id"], row["start_delay_s"], row["distract_count"]), (sid, 42, 0))

    def test_negative_delay_clamped_and_none_kept(self):
        with Store(":memory:") as store:
            a = store.focus_start("focus", 60, 10, start_delay_s=-5)
            b = store.focus_start("focus", 60, 20)
            rows = {r["id"]: r for r in store.focus_rows(0, 100)}
            self.assertEqual(rows[a]["start_delay_s"], 0)
            self.assertIsNone(rows[b]["start_delay_s"])

    def test_distraction_counts_and_first_moment_written_once(self):
        with Store(":memory:") as store:
            sid = store.focus_start("focus", 1500, 100)
            self.assertEqual(store.focus_distraction(sid, 300), 1)
            self.assertEqual(store.focus_distraction(sid, 900), 2)
            row = store.focus_rows(0, 1000)[0]
            self.assertEqual((row["distract_count"], row["first_distract_s"]), (2, 300))
            self.assertEqual(store.focus_distraction(999, 10), 0)               # olmayan satır: sessizce 0


class StartTimerTests(unittest.TestCase):
    def test_measures_first_typing_to_start(self):
        t = focusstats.StartTimer()
        t.text_changed(1000, "R")
        t.text_changed(1010, "Ra")                                                # ilk yazma esas
        self.assertEqual(t.started(1075, "Rapor"), 75)

    def test_empty_purpose_is_not_measured(self):
        t = focusstats.StartTimer()
        t.text_changed(1000, "R")
        self.assertIsNone(t.started(1050, ""))
        self.assertIsNone(t.started(1050, "   "))
        self.assertIsNone(focusstats.StartTimer().started(1050, "Rapor"))          # hiç yazılmadı (önceden doldurulmuş)

    def test_clearing_the_field_resets(self):
        t = focusstats.StartTimer()
        t.text_changed(1000, "abc")
        t.text_changed(2000, "")
        t.text_changed(2500, "x")
        self.assertEqual(t.started(2530, "x"), 30)

    def test_too_long_or_negative_is_not_measured_and_resets(self):
        t = focusstats.StartTimer()
        t.text_changed(0, "a")
        self.assertIsNone(t.started(focusstats.MAX_START_DELAY_S + 1, "a"))
        self.assertIsNone(t.started(10, "a"))                                       # ölçüm sıfırlandı
        t.text_changed(100, "a")
        self.assertIsNone(t.started(50, "a"))                                       # saat geri alındı

    def test_measurement_is_consumed_by_start(self):
        t = focusstats.StartTimer()
        t.text_changed(0, "a")
        self.assertEqual(t.started(20, "a"), 20)
        self.assertIsNone(t.started(40, "a"))


class SummaryTests(unittest.TestCase):
    def row(self, kind="focus", status="completed", actual=1500, delay=None, count=0, first=None):
        return {"kind": kind, "status": status, "actual_s": actual, "start_delay_s": delay,
                "distract_count": count, "first_distract_s": first}

    def test_planning_average(self):
        rows = [self.row(delay=60), self.row(delay=120), self.row(delay=None)]
        self.assertEqual(focusstats.planning_avg_s(rows), 90)
        self.assertIsNone(focusstats.planning_avg_s([self.row()]))
        self.assertIsNone(focusstats.planning_avg_s([]))

    def test_uninterrupted_uses_first_tap_or_whole_block(self):
        rows = [self.row(actual=1500, count=2, first=600), self.row(actual=1200)]
        s = focusstats.uninterrupted_summary(rows)
        self.assertEqual((s["avg_s"], s["taps"], s["blocks"], s["with_taps"]), ((600 + 1200) // 2, 2, 2, 1))

    def test_tap_after_block_end_is_capped_and_breaks_ignored(self):
        rows = [self.row(actual=900, count=1, first=5000), self.row(kind="break", actual=300),
                self.row(status="running", actual=100), self.row(actual=0)]
        s = focusstats.uninterrupted_summary(rows)
        self.assertEqual((s["avg_s"], s["blocks"]), (900, 1))

    def test_split_session_blocks_count_separately(self):
        rows = [self.row(kind="focus_part", actual=1800), self.row(kind="focus", actual=1800, count=1, first=300)]
        self.assertEqual(focusstats.uninterrupted_summary(rows)["avg_s"], (1800 + 300) // 2)

    def test_empty_summary_and_lines(self):
        s = focusstats.uninterrupted_summary([])
        self.assertIsNone(s["avg_s"])
        self.assertEqual(focusstats.uninterrupted_line(s), "")
        self.assertEqual(focusstats.planning_line(None), "")

    def test_lines_are_neutral_and_say_declared(self):
        line = focusstats.uninterrupted_line({"avg_s": 600, "taps": 3, "blocks": 2, "with_taps": 2})
        self.assertIn("3 kez", line)
        self.assertIn("dağıldım", line)
        self.assertIn("Planlama süresi", focusstats.planning_line(90))
        for word in ("başarısız", "kötü", "ceza", "puan", "seri"):
            self.assertNotIn(word, (line + focusstats.planning_line(90) + focusstats.distract_ack(2)).lower())


class DistractionFlowTests(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.close)
        self.cfg = focus_cfg()
        self.fm = FocusManager(self.store, lambda: self.cfg)

    def test_only_during_focus(self):
        self.assertIsNone(self.fm.record_distraction(100))                          # odakta değil
        self.fm.start_break(0, minutes=5)
        self.assertIsNone(self.fm.record_distraction(10))                           # molada geçersiz

    def test_counts_and_first_moment_relative_to_block_start(self):
        self.fm.start_focus(1000, minutes=25)
        self.assertEqual(self.fm.record_distraction(1000 + 300), 1)
        self.assertEqual(self.fm.record_distraction(1000 + 900), 2)
        row = self.store.focus_rows(0, 5000)[0]
        self.assertEqual((row["distract_count"], row["first_distract_s"]), (2, 300))

    def test_double_tap_within_five_seconds_counts_once(self):
        self.fm.start_focus(0, minutes=25)
        self.assertEqual(self.fm.record_distraction(100), 1)
        self.assertIsNone(self.fm.record_distraction(103))
        self.assertEqual(self.fm.record_distraction(106), 2)

    def test_split_session_records_on_current_block_row(self):
        self.fm.start_focus(0, minutes=90)
        self.fm.record_distraction(60)
        self.fm.tick(1800)                                                           # hareket molası
        self.assertIsNone(self.fm.record_distraction(1900))                          # hareket molasında geçersiz
        self.fm.tick(2100)                                                           # blok 2
        self.fm.record_distraction(2100 + 240)
        rows = [r for r in self.store.focus_rows(0, 9999) if r["kind"] != "break"]
        self.assertEqual([(r["distract_count"], r["first_distract_s"]) for r in rows], [(1, 60), (1, 240)])

    def test_start_delay_goes_to_first_block_only(self):
        self.fm.start_focus(0, minutes=90, purpose="Rapor", start_delay_s=75)
        self.fm.tick(1800)
        self.fm.tick(2100)
        rows = [r for r in self.store.focus_rows(0, 9999) if r["kind"] != "break"]
        self.assertEqual([r["start_delay_s"] for r in rows], [75, None])

    def test_single_block_start_delay(self):
        self.fm.start_focus(0, minutes=25, purpose="x", start_delay_s=33)
        self.assertEqual(self.store.focus_rows(0, 100)[0]["start_delay_s"], 33)

    def test_distraction_does_not_touch_session_state_or_pear_count(self):
        from pera.core import garden
        self.fm.start_focus(to_epoch(D(2026, 11, 27, 10, 0)), minutes=25)
        self.fm.record_distraction(to_epoch(D(2026, 11, 27, 10, 5)))
        self.assertTrue(self.fm.running)
        self.fm.tick(to_epoch(D(2026, 11, 27, 10, 25)))
        self.assertEqual(garden.pears_for_day(self.store, D(2026, 11, 27).date()), 1)      # beyan armutu etkilemez


class ResumeNoteTests(unittest.TestCase):
    NOTE = {"id": 5, "text": "  2. bölümün sonundayım  ", "ts": 10_000}

    def test_shows_recent_note_trimmed(self):
        self.assertEqual(focusstats.resume_note(self.NOTE, 10_000 + 3600), "2. bölümün sonundayım")

    def test_hides_old_note(self):
        self.assertIsNone(focusstats.resume_note(self.NOTE, 10_000 + focusstats.RESUME_NOTE_MAX_AGE_S + 1))
        self.assertEqual(focusstats.resume_note(self.NOTE, 10_000 + focusstats.RESUME_NOTE_MAX_AGE_S), "2. bölümün sonundayım")

    def test_hides_after_a_newer_focus_started(self):
        later = [{"id": 6, "kind": "focus_part"}]
        self.assertIsNone(focusstats.resume_note(self.NOTE, 11_000, later))
        self.assertEqual(focusstats.resume_note(self.NOTE, 11_000, [{"id": 6, "kind": "break"}, {"id": 5, "kind": "focus"}]),
                         "2. bölümün sonundayım")                                   # mola ve kendisi sayılmaz

    def test_none_and_blank(self):
        self.assertIsNone(focusstats.resume_note(None, 1))
        self.assertIsNone(focusstats.resume_note({"id": 1, "text": "  ", "ts": 1}, 2))

    def test_store_latest_reflection(self):
        with Store(":memory:") as store:
            a = store.focus_start("focus", 60, 100)
            store.focus_end(a, 200, "completed")
            store.focus_set_reflection(a, "birinci")
            b = store.focus_start("focus", 60, 300)
            store.focus_end(b, 400, "completed")
            store.focus_set_reflection(b, "ikinci")
            c = store.focus_start("focus_part", 60, 500)
            store.focus_end(c, 600, "completed")
            self.assertEqual(store.latest_reflection(0), {"id": b, "text": "ikinci", "ts": 400})
            self.assertIsNone(store.latest_reflection(401))
            store.focus_set_reflection(b, "")
            self.assertEqual(store.latest_reflection(0)["text"], "birinci")


class FakeActivity:
    def __init__(self):
        self.snap = Snapshot(ts=1, user_active=True, notification="ok")

    def snapshot(self):
        return self.snap


class PrivacyAndSummaryTests(unittest.TestCase):
    def make(self):
        s, _ = Settings.load(None)
        s.update("sleep", bedtime="23:00", wake="07:00")
        store = Store(":memory:")
        self.addCleanup(store.close)
        return Brain(s, store, FakeActivity(), messages=MessageBook(None)), store

    def seed(self, store, today):
        base = to_epoch(D(today.year, today.month, today.day, 10, 0)) - 86400
        sid = store.focus_start("focus", 1500, base, purpose="GİZLİ-AMAÇ-METNİ", start_delay_s=90)
        store.focus_end(sid, base + 1500, "completed")
        store.focus_distraction(sid, 600)
        store.focus_set_reflection(sid, "GİZLİ-NOT-METNİ")

    def test_weekly_summary_has_numbers_but_no_text(self):
        brain, store = self.make()
        now = D(2026, 11, 27, 12, 0)
        self.seed(store, now.date())
        text = build_weekly_summary(brain, now)
        self.assertIn("Planlama süresi", text)
        self.assertIn("kesintisiz odak", text)
        self.assertNotIn("GİZLİ", text)

    def test_weekly_summary_without_measures_has_no_lines(self):
        brain, _store = self.make()
        text = build_weekly_summary(brain, D(2026, 11, 27, 12, 0))
        self.assertNotIn("Planlama süresi", text)
        self.assertNotIn("kesintisiz", text)

    def test_default_export_has_numbers_but_never_purpose_or_reflection(self):
        brain, store = self.make()
        now = D(2026, 11, 27, 12, 0)
        self.seed(store, now.date())
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "out.json"
            exportdata.export_json(store, path, now.date(), 7)
            raw = path.read_text(encoding="utf-8-sig")
        sessions = json.loads(raw)["odak_oturumlari"]
        self.assertEqual((sessions[0]["baslama_gecikmesi_sn"], sessions[0]["dagildim_sayisi"], sessions[0]["ilk_dagildim_sn"]), (90, 1, 600))
        self.assertNotIn("GİZLİ", raw)
        self.assertNotIn("Rapor", raw)


if __name__ == "__main__":
    unittest.main()
