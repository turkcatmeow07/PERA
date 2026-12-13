"""Tur 8 (4.22.0): taban hedef, geri dönüş kartı, plan–gerçek, sınav/teslim geri sayımı, yatış öncesi geri sayım. Saf mantık + Brain + şema 9; Qt yok."""
from __future__ import annotations

import datetime as dt
import sqlite3
import tempfile
import unittest
from pathlib import Path

from pera.activity.service import Snapshot
from pera.core import bedcount, comeback, dayplan, deadlines, tasklist
from pera.core.brain import Brain
from pera.core.clock import to_epoch
from pera.core.messages import MessageBook
from pera.core.settings import Settings
from pera.core.store import DEADLINES_MAX, SCHEMA_VERSION, Store
from pera.core.weekly import build_weekly_summary

D = dt.datetime
V10_DROPS = ("DROP TABLE anchors", "ALTER TABLE tasks DROP COLUMN plan_day", "ALTER TABLE daily_checkins DROP COLUMN energy")


class FakeActivity:
    def __init__(self):
        self.snap = Snapshot(ts=1, user_active=True, notification="ok")

    def snapshot(self):
        return self.snap


def make(testcase, now, bed="23:00", wake="07:00"):
    s, _ = Settings.load(None)
    s.update("sleep", bedtime=bed, wake=wake)
    store = Store(":memory:")
    testcase.addCleanup(store.close)
    holder = {"now": now}
    b = Brain(s, store, FakeActivity(), messages=MessageBook(None), trial=False, clock=lambda: holder["now"])
    return b, s, store, holder


def toasts(effects, kind):
    return [e for e in effects if e.kind == "toast" and e.data.get("kind") == kind]


# ---- Şema 9 ve depo --------------------------------------------------------------------------------

class StoreTests(unittest.TestCase):
    def test_schema_version(self):
        self.assertEqual(SCHEMA_VERSION, 10)

    def test_task_floor_roundtrip_and_clear(self):
        with Store(":memory:") as st:
            tid = st.task_add("Raporu bitir", 10, floor="Yalnızca girişi yaz")
            self.assertEqual(st.task_list()[0]["floor_text"], "Yalnızca girişi yaz")
            st.task_set_floor(tid, "  ")
            self.assertIsNone(st.task_list()[0]["floor_text"])
            st.task_set_floor(tid, "x" * 500)
            self.assertEqual(len(st.task_list()[0]["floor_text"]), 140)

    def test_plan_focus_min(self):
        with Store(":memory:") as st:
            self.assertIsNone(st.daily_checkin("2026-11-06")["plan_focus_min"])
            self.assertEqual(st.daily_checkin_update("2026-11-06", 5, plan_focus_min=120)["plan_focus_min"], 120)
            self.assertIsNone(st.daily_checkin_update("2026-11-06", 6, plan_focus_min=0)["plan_focus_min"])     # 0 = plan yok
            for bad in (-1, 1441, True, "3"):
                with self.assertRaises(ValueError):
                    st.daily_checkin_update("2026-11-06", 7, plan_focus_min=bad)
            st.daily_checkin_update("2026-11-06", 8, plan_focus_min=90, phone_min=30)
            row = st.daily_checkins("2026-11-01", "2026-11-30")[0]
            self.assertEqual((row["plan_focus_min"], row["phone_min"]), (90, 30))                             # diğer alanlar korunur

    def test_deadlines_add_list_delete(self):
        with Store(":memory:") as st:
            a = st.deadline_add("Sınav", "2026-12-10", 600, 1)
            st.deadline_add("Teslim", "2026-11-20", 120, 2)
            self.assertEqual([d["name"] for d in st.deadline_list()], ["Teslim", "Sınav"])                    # tarihe göre
            st.deadline_delete(a)
            self.assertEqual(len(st.deadline_list()), 1)

    def test_deadline_validation_and_limit(self):
        with Store(":memory:") as st:
            for args in (("", "2026-12-01", 0), ("x", "bozuk", 0), ("x", "2026-12-01", -5), ("x", "2026-12-01", True)):
                with self.assertRaises(ValueError):
                    st.deadline_add(*args, 1)
            self.assertEqual(len(st.deadline_list()), 0)
            for i in range(DEADLINES_MAX):
                st.deadline_add(f"s{i}", "2026-12-01", 0, i)
            with self.assertRaises(ValueError):
                st.deadline_add("fazla", "2026-12-01", 0, 99)
            self.assertEqual(len(st.deadline_list()), DEADLINES_MAX)
            st.deadline_add("ad" * 40, "2026-12-01", 0, 99) if False else None
        with Store(":memory:") as st:
            st.deadline_add("a" * 100, "2026-12-01", 0, 1)
            self.assertEqual(len(st.deadline_list()[0]["name"]), 40)

    def test_archive_past_moves_and_caps(self):
        with Store(":memory:") as st:
            st.deadline_add("eski", "2026-11-01", 0, 1)
            st.deadline_add("bugün", "2026-11-06", 0, 1)
            st.deadline_add("yarın", "2026-11-07", 0, 1)
            self.assertEqual(st.deadline_archive_past("2026-11-06", 100), 1)
            self.assertEqual([d["name"] for d in st.deadline_list()], ["bugün", "yarın"])                     # bugün arşive girmez
            self.assertEqual([d["name"] for d in st.deadline_list(archived=True)], ["eski"])
            self.assertEqual(st.deadline_archive_past("2026-11-06", 101), 0)

    def test_archive_keeps_newest_only(self):
        with Store(":memory:") as st:
            for i in range(35):
                st.deadline_add(f"d{i}", (dt.date(2026, 1, 1) + dt.timedelta(days=i)).isoformat(), 0, 1)
                if (i + 1) % 15 == 0:
                    st.deadline_archive_past("2026-12-31", 5)
            st.deadline_archive_past("2026-12-31", 5)
            self.assertEqual(len(st.deadline_list(archived=True)), 30)

    def test_v8_database_migrates_with_backup_and_keeps_data(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "v8.db"
            with Store(p) as st:
                st.task_add("eski iş", 5)
                st.daily_checkin_update("2026-11-05", 5, phone_min=40)
            conn = sqlite3.connect(p)
            for stmt in (V10_DROPS + ("DROP TABLE deadlines", "ALTER TABLE tasks DROP COLUMN floor_text",
                         "ALTER TABLE daily_checkins DROP COLUMN plan_focus_min", "PRAGMA user_version=8")):
                conn.execute(stmt)
            conn.commit()
            conn.close()
            with Store(p) as st:
                self.assertEqual(st._one("PRAGMA user_version")[0], SCHEMA_VERSION)
                self.assertEqual(st.task_list()[0]["text"], "eski iş")
                self.assertIsNone(st.task_list()[0]["floor_text"])
                self.assertEqual(st.daily_checkin("2026-11-05")["phone_min"], 40)
                st.deadline_add("yeni", "2026-12-01", 60, 9)
            self.assertTrue(Path(f"{p}.v8.bak").exists(), "şema yükseltme yedeği alınmalı")

    def test_has_history_and_done_count(self):
        with Store(":memory:") as st:
            self.assertFalse(st.has_history_before(1000))
            tid = st.task_add("x", 500)
            self.assertTrue(st.has_history_before(1000))
            self.assertFalse(st.has_history_before(400))
            st.task_set_done(tid, True, 700)
            self.assertEqual(st.tasks_done_between(600, 800), 1)
            self.assertEqual(st.tasks_done_between(800, 900), 0)


# ---- T8.1 taban hedef ------------------------------------------------------------------------------

class FloorTests(unittest.TestCase):
    def test_shown_text(self):
        t = {"text": "Raporu bitir", "floor_text": "Yalnızca girişi yaz"}
        self.assertEqual(tasklist.shown_text(t, False), "Raporu bitir")
        self.assertEqual(tasklist.shown_text(t, True), "Yalnızca girişi yaz")                                  # zor günde taban
        self.assertEqual(tasklist.shown_text({"text": "A", "floor_text": None}, True), "A")                    # taban yoksa normal
        self.assertEqual(tasklist.shown_text({"text": "A", "floor_text": "  "}, True), "A")


# ---- T8.2 geri dönüş kartı ---------------------------------------------------------------------------

class ComebackLogicTests(unittest.TestCase):
    def test_needs_comeback_table(self):
        n = comeback.needs_comeback
        self.assertTrue(n(0, 0, 3600, True))
        self.assertFalse(n(25, 0, 3600, True))                      # dün odak vardı
        self.assertFalse(n(0, 1, 3600, True))                       # dün iş tamamlandı
        self.assertFalse(n(0, 0, 600, True))                        # bilgisayar neredeyse hiç açık değildi
        self.assertFalse(n(0, 0, 3600, False))                      # yeni kullanıcı

    def test_due_now_window(self):
        wake = dt.time(7, 0)
        self.assertFalse(comeback.due_now(D(2026, 11, 6, 6, 59), wake))
        self.assertTrue(comeback.due_now(D(2026, 11, 6, 7, 0), wake))
        self.assertTrue(comeback.due_now(D(2026, 11, 6, 20, 59), wake))
        self.assertFalse(comeback.due_now(D(2026, 11, 6, 21, 0), wake))

    def test_card_text_is_blameless(self):
        title, body = comeback.card_text("Yalnızca girişi yaz")
        self.assertIn("Dün aksadı, sistem bitmedi.", body)
        self.assertIn("taban hedefi: Yalnızca girişi yaz", body)
        _t, body2 = comeback.card_text(None)
        self.assertIn("tek küçük bir iş", body2)
        for text in (title, body, body2):
            for bad in ("seri", "puan", "başarısız", "ceza", "kaybettin"):
                self.assertNotIn(bad, text.lower())


class ComebackBrainTests(unittest.TestCase):
    NOW = D(2026, 11, 6, 9, 0)

    def setup_yesterday(self, store, pc_min=60):
        y = dt.date(2026, 11, 5)
        base = to_epoch(D(y.year, y.month, y.day, 10, 0))
        old = store.task_add("eski iş", base - 3 * 86400)
        store.task_set_done(old, True, base - 2 * 86400)                              # geçmiş var; ama dün iş tamamlanmadı
        store.add_pc_on(base, base + pc_min * 60)

    def test_card_once_per_day_with_floor_goal(self):
        b, s, store, _h = make(self, self.NOW)
        self.setup_yesterday(store)
        store.task_add("Raporu bitir", to_epoch(self.NOW) - 100, floor="Yalnızca girişi yaz")
        got = toasts(b.tick(self.NOW), "comeback")
        self.assertEqual(len(got), 1)
        self.assertIn("taban hedefi: Yalnızca girişi yaz", got[0].data["body"])
        self.assertEqual(toasts(b.tick(self.NOW + dt.timedelta(minutes=5)), "comeback"), [])                  # günde bir kez

    def test_no_card_when_yesterday_had_focus_or_done(self):
        b, s, store, _h = make(self, self.NOW)
        self.setup_yesterday(store)
        sid = store.focus_start("focus", 1500, to_epoch(D(2026, 11, 5, 11, 0)))
        store.focus_end(sid, to_epoch(D(2026, 11, 5, 11, 25)), "completed")
        self.assertEqual(toasts(b.tick(self.NOW), "comeback"), [])

    def test_no_card_for_new_user_or_pc_off_or_setting_off(self):
        b, s, store, _h = make(self, self.NOW)
        self.assertEqual(toasts(b.tick(self.NOW), "comeback"), [])                                            # hiç geçmiş yok
        b2, s2, store2, _h2 = make(self, self.NOW)
        self.setup_yesterday(store2, pc_min=5)
        self.assertEqual(toasts(b2.tick(self.NOW), "comeback"), [])                                           # bilgisayar kapalıydı
        b3, s3, store3, _h3 = make(self, self.NOW)
        self.setup_yesterday(store3)
        s3.update("daily", comeback=False)
        self.assertEqual(toasts(b3.tick(self.NOW), "comeback"), [])

    def test_no_card_during_focus_or_before_wake(self):
        b, s, store, _h = make(self, self.NOW)
        self.setup_yesterday(store)
        self.assertEqual(toasts(b.tick(D(2026, 11, 6, 6, 30)), "comeback"), [])                               # uyanmadan önce
        b.focus.start_focus(to_epoch(self.NOW), 25, "x")
        self.assertEqual(toasts(b.tick(self.NOW), "comeback"), [])                                            # odakta

    def test_goal_prefers_floor_of_first_open_task(self):
        b, s, store, _h = make(self, self.NOW)
        self.assertIsNone(b.comeback_goal(self.NOW))
        store.task_add("A", to_epoch(self.NOW) - 50)
        self.assertEqual(b.comeback_goal(self.NOW), "A")
        store.task_set_floor(store.task_list()[0]["id"], "A'nın küçüğü")
        self.assertEqual(b.comeback_goal(self.NOW), "A'nın küçüğü")


# ---- T8.3 plan ve gerçek ---------------------------------------------------------------------------

class DayPlanTests(unittest.TestCase):
    def test_percent_and_lines(self):
        self.assertEqual(dayplan.percent(120, 96), 80)
        self.assertEqual(dayplan.percent(120, 180), 150)
        self.assertIsNone(dayplan.percent(0, 30))
        self.assertIn("planın %80'i", dayplan.today_line(120, 96))
        self.assertIn("henüz yok", dayplan.today_line(120, 0))
        self.assertNotIn("%", dayplan.today_line(None, 30))

    def test_weekly_line_neutral(self):
        self.assertIsNone(dayplan.weekly_line([]))
        line = dayplan.weekly_line([(120, 60), (60, 60), (0, 40)])                                            # planı olmayan gün sayılmaz
        self.assertIn("planlı 2 günde", line)
        self.assertIn("%75", line)
        for bad in ("başar", "kötü", "seri", "ceza"):
            self.assertNotIn(bad, line.lower())

    def test_weekly_summary_has_plan_line_without_deadline_names(self):
        now = D(2026, 11, 6, 20, 0)
        b, s, store, _h = make(self, now)
        store.daily_checkin_update("2026-11-06", to_epoch(now), plan_focus_min=60)
        sid = store.focus_start("focus", 1800, to_epoch(D(2026, 11, 6, 10, 0)))
        store.focus_end(sid, to_epoch(D(2026, 11, 6, 10, 30)), "completed")
        store.deadline_add("GizliSinavAdi", "2026-11-20", 600, 1)
        text = build_weekly_summary(b, now)
        self.assertIn("Odak planı: planlı 1 günde gerçek ortalama planın %50'i", text)
        self.assertNotIn("GizliSinavAdi", text)


# ---- T8.4 sınav ve teslim ----------------------------------------------------------------------------

class DeadlineLogicTests(unittest.TestCase):
    TODAY = dt.date(2026, 11, 6)

    def test_days_and_share(self):
        self.assertEqual(deadlines.days_left("2026-11-18", self.TODAY), 12)
        self.assertEqual(deadlines.daily_share_min(1800, 12), 150)                       # 30 sa / 12 gün
        self.assertEqual(deadlines.daily_share_min(100, 3), 34)                          # yukarı yuvarlanır
        self.assertEqual(deadlines.daily_share_min(240, 0), 240)                         # bugün: tamamı bugünün payı
        self.assertEqual(deadlines.daily_share_min(0, 5), 0)

    def test_when_text(self):
        self.assertEqual(deadlines.when_text(0), "bugün")
        self.assertEqual(deadlines.when_text(1), "yarın")
        self.assertEqual(deadlines.when_text(12), "12 gün kaldı")
        self.assertEqual(deadlines.when_text(-1), "tarihi geçti")

    def test_line_and_totals(self):
        d1 = {"id": 1, "name": "Fizik", "due_day": "2026-11-18", "target_min": 1800}
        d2 = {"id": 2, "name": "Proje", "due_day": "2026-11-07", "target_min": 240}
        d3 = {"id": 3, "name": "Eski", "due_day": "2026-11-01", "target_min": 600}
        self.assertEqual(deadlines.line(d1, self.TODAY), "Fizik: 12 gün kaldı · günde yaklaşık 2 sa 30 dk")
        self.assertNotIn("günde", deadlines.line({"id": 4, "name": "Hedefsiz", "due_day": "2026-11-18", "target_min": 0}, self.TODAY))
        active, past = deadlines.split_active([d1, d2, d3], self.TODAY)
        self.assertEqual([d["name"] for d in active], ["Proje", "Fizik"])
        self.assertEqual([d["name"] for d in past], ["Eski"])
        self.assertEqual(deadlines.today_share_total([d1, d2, d3], self.TODAY), 150 + 240)

    def test_brain_archives_past_and_totals(self):
        b, s, store, _h = make(self, D(2026, 11, 6, 12, 0))
        store.deadline_add("Eski", "2026-11-01", 600, 1)
        store.deadline_add("Yarın", "2026-11-07", 120, 1)
        rows, share = b.deadlines_today(D(2026, 11, 6, 12, 0))
        self.assertEqual([r["name"] for r in rows], ["Yarın"])
        self.assertEqual(share, 120)
        self.assertEqual(len(store.deadline_list(archived=True)), 1)


# ---- T8.5 yatış öncesi geri sayım ----------------------------------------------------------------------

class BedCountLogicTests(unittest.TestCase):
    BED = D(2026, 11, 6, 23, 0)

    def test_due_before_and_clock(self):
        self.assertEqual(bedcount.due_at("before", 360, "15:00", self.BED), D(2026, 11, 6, 17, 0))
        self.assertEqual(bedcount.due_at("clock", 0, "15:00", self.BED), D(2026, 11, 6, 15, 0))
        late_bed = D(2026, 11, 7, 0, 30)                                                  # gece yarısından sonra yatış: saat önceki akşamdır
        self.assertEqual(bedcount.due_at("clock", 0, "22:00", late_bed), D(2026, 11, 6, 22, 0))
        self.assertEqual(bedcount.due_at("clock", 0, "15:00", late_bed), D(2026, 11, 6, 15, 0))

    def cfg(self, **kw):
        base = {f"{n}_{k}": v for n in bedcount.ITEMS for k, v in (("on", False), ("mode", "before"), ("min", bedcount.DEFAULT_MIN[n]),
                                                                    ("at", bedcount.DEFAULT_AT[n]))}
        base.update(kw)
        return base

    def test_window_and_fired(self):
        cfg = self.cfg(caffeine_on=True)
        self.assertEqual(bedcount.due_items(cfg, D(2026, 11, 6, 16, 59), self.BED, set()), [])
        self.assertEqual(bedcount.due_items(cfg, D(2026, 11, 6, 17, 0), self.BED, set()), ["caffeine"])
        self.assertEqual(bedcount.due_items(cfg, D(2026, 11, 6, 17, 9), self.BED, set()), ["caffeine"])
        self.assertEqual(bedcount.due_items(cfg, D(2026, 11, 6, 17, 10), self.BED, set()), [])         # pencere kaçtı: eski kart gelmez
        self.assertEqual(bedcount.due_items(cfg, D(2026, 11, 6, 17, 1), self.BED, {"caffeine"}), [])  # bir kez

    def test_off_by_default(self):
        self.assertEqual(bedcount.due_items(self.cfg(), D(2026, 11, 6, 17, 0), self.BED, set()), [])

    def test_texts_make_no_claims(self):
        for item in bedcount.ITEMS:
            title, body = bedcount.card_text(item, D(2026, 11, 6, 17, 0), self.BED)
            self.assertIn("Yatışına 6 sa", body)
            for bad in ("yaptın", "içtin", "yedin", "sağlık", "uyku kalitesi", "zararlı"):
                self.assertNotIn(bad, (title + body).lower())


class CountdownBrainTests(unittest.TestCase):
    def test_card_once_per_night_at_user_time(self):
        now = D(2026, 11, 6, 17, 0, 30)
        b, s, store, h = make(self, now)
        s.update("countdown", caffeine_on=True, screen_on=True, screen_mode="clock", screen_at="22:15")
        self.assertEqual(len(toasts(b.tick(D(2026, 11, 6, 16, 59, 40)), "countdown")), 0)
        got = toasts(b.tick(now), "countdown")
        self.assertEqual(len(got), 1)
        self.assertIn("Kafein", got[0].data["title"])
        self.assertEqual(toasts(b.tick(now + dt.timedelta(minutes=1)), "countdown"), [])                  # aynı gece tekrar yok
        late = D(2026, 11, 6, 22, 15, 0)                       # başka bir kart (gece hatırlatması) araya girse bile pencere içinde bir kez gelir
        got = []
        for k in range(0, 360, 30):
            got += toasts(b.tick(late + dt.timedelta(seconds=k)), "countdown")
        self.assertEqual(len(got), 1)
        self.assertIn("Ekranı kısma", got[0].data["title"])

    def test_silent_when_off_in_focus_or_missed(self):
        now = D(2026, 11, 6, 17, 2)
        b, s, store, _h = make(self, now)
        self.assertEqual(toasts(b.tick(now), "countdown"), [])                                            # varsayılan kapalı
        s.update("countdown", caffeine_on=True)
        b.focus.start_focus(to_epoch(now), 25, "x")
        self.assertEqual(toasts(b.tick(now), "countdown"), [])                                            # odakta susar
        b2, s2, _st, _h2 = make(self, now)
        s2.update("countdown", caffeine_on=True)
        self.assertEqual(toasts(b2.tick(D(2026, 11, 6, 18, 0)), "countdown"), [])                         # pencere kaçtı

    def test_silent_in_sleep_zone(self):
        now = D(2026, 11, 7, 2, 0)
        b, s, store, _h = make(self, now)
        s.update("countdown", screen_on=True, screen_mode="clock", screen_at="02:00")
        self.assertEqual(toasts(b.tick(now), "countdown"), [])


class ExportPrivacyTests(unittest.TestCase):
    def test_default_export_has_no_deadline_names_or_floor_text(self):
        from pera.core.exportdata import export_json
        with tempfile.TemporaryDirectory() as d, Store(":memory:") as st:
            st.deadline_add("GizliSinavAdi", "2026-11-20", 600, 1)
            st.task_add("GizliGorev", 1, floor="GizliTaban")
            path = Path(d) / "x.json"
            export_json(st, path, dt.date(2026, 11, 6), 7)
            text = path.read_text(encoding="utf-8")
            for secret in ("GizliSinavAdi", "GizliGorev", "GizliTaban"):
                self.assertNotIn(secret, text)


# ---- Ayarlar ---------------------------------------------------------------------------------------------

class SettingsTests(unittest.TestCase):
    def test_defaults_off_and_old_file_compat(self):
        s, _ = Settings.load(None)
        self.assertTrue(s.get("daily", "comeback"))
        for n in bedcount.ITEMS:
            self.assertFalse(s.get("countdown", f"{n}_on"))
        self.assertEqual((s.get("countdown", "caffeine_min"), s.get("countdown", "meal_min"), s.get("countdown", "drink_min"),
                          s.get("countdown", "screen_min")), (360, 180, 120, 60))                          # 6-3-2-1

    def test_normalizes_bad_values(self):
        s, _ = Settings.load(None)
        s.update("countdown", caffeine_min=99999, caffeine_mode="zz", screen_at="bozuk", meal_on="evet")
        self.assertEqual(s.get("countdown", "caffeine_min"), 720)
        self.assertEqual(s.get("countdown", "caffeine_mode"), "before")
        self.assertEqual(s.get("countdown", "screen_at"), bedcount.DEFAULT_AT["screen"])
        self.assertFalse(s.get("countdown", "meal_on"))
        s.update("countdown", caffeine_min=1)
        self.assertEqual(s.get("countdown", "caffeine_min"), 15)


if __name__ == "__main__":
    unittest.main()
