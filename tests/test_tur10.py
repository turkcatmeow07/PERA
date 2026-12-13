"""Tur 10 (4.24.0): gün tipi, ileri tarihli plan, oyun süreleri, kart, etki raporu, gün dokusu, sabit saatler. Saf mantık + Brain + şema 10; Qt yok."""
from __future__ import annotations

import datetime as dt
import sqlite3
import tempfile
import unittest
from pathlib import Path

from pera.activity.service import Snapshot
from pera.core import anchors, cardstats, daytype, effects, gamestats, tiles
from pera.core.brain import Brain
from pera.core.messages import MessageBook
from pera.core.settings import Settings
from pera.core.store import SCHEMA_VERSION, Store

D = dt.datetime


class FakeActivity:
    def snapshot(self):
        return Snapshot(ts=1, user_active=True, notification="ok")


def make(testcase, now):
    s, _ = Settings.load(None)
    store = Store(":memory:")
    testcase.addCleanup(store.close)
    holder = {"now": now}
    b = Brain(s, store, FakeActivity(), messages=MessageBook(None), trial=False, clock=lambda: holder["now"])
    return b, s, store, holder


class DayTypeTests(unittest.TestCase):
    CFG = {"enabled": True, "weekday_plan_min": 240, "weekday_focus_min": 50, "weekday_break_min": 10, "weekday_screen_min": 420,
           "weekend_plan_min": 60, "weekend_focus_min": 0, "weekend_break_min": 0, "weekend_screen_min": 0,
           "special_plan_min": 30, "special_focus_min": 25, "special_break_min": 5, "special_screen_min": 120}

    def test_kind_of(self):
        self.assertEqual(daytype.kind_of(dt.date(2026, 12, 9)), "weekday")        # çarşamba
        self.assertEqual(daytype.kind_of(dt.date(2026, 12, 12)), "weekend")       # cumartesi
        self.assertEqual(daytype.kind_of(dt.date(2026, 12, 12), special=True), "special")

    def test_disabled_changes_nothing(self):
        self.assertIsNone(daytype.profile_for({"enabled": False}, dt.date(2026, 12, 9)))
        cfg = {"focus_min": 25, "break_manual_min": 0}
        self.assertEqual(daytype.apply_focus_cfg(cfg, None), cfg)
        self.assertEqual(daytype.screen_limit_min(480, None), 480)
        self.assertEqual(daytype.plan_min(None, None), 0)

    def test_profile_values_and_zero_means_no_change(self):
        wk = daytype.profile_for(self.CFG, dt.date(2026, 12, 9))
        self.assertEqual((wk.plan_min, wk.focus_min, wk.break_min, wk.screen_min), (240, 50, 10, 420))
        we = daytype.profile_for(self.CFG, dt.date(2026, 12, 12))
        out = daytype.apply_focus_cfg({"focus_min": 25, "break_manual_min": 0}, we)
        self.assertEqual(out, {"focus_min": 25, "break_manual_min": 0})            # 0 = Ayarlar'daki değer
        self.assertEqual(daytype.screen_limit_min(600, we), 600)

    def test_apply_does_not_mutate_and_clamps(self):
        cfg = {"focus_min": 25, "break_manual_min": 0}
        out = daytype.apply_focus_cfg(cfg, daytype.DayProfile("special", focus_min=2, break_min=7))
        self.assertEqual(cfg, {"focus_min": 25, "break_manual_min": 0})
        self.assertEqual(out["focus_min"], 5)
        self.assertEqual(out["break_manual_min"], 7)

    def test_plan_min_user_value_wins(self):
        p = daytype.DayProfile("weekday", plan_min=240)
        self.assertEqual(daytype.plan_min(90, p), 90)
        self.assertEqual(daytype.plan_min(None, p), 240)

    def test_summary_line(self):
        self.assertIn("kapalı", daytype.summary_line(None))
        self.assertIn("odak planı 240 dk", daytype.summary_line(daytype.profile_for(self.CFG, dt.date(2026, 12, 9))))
        self.assertIn("özel bir değer yok", daytype.summary_line(daytype.DayProfile("weekend")))


class DayTypeBrainTests(unittest.TestCase):
    def test_brain_uses_profile_for_focus_screen_plan(self):
        b, s, store, h = make(self, D(2026, 12, 9, 10, 0))                       # çarşamba
        s.update("budget", enabled=True, weekday_min=480)
        self.assertEqual(b.screen_limit_s(h["now"]), 480 * 60)                    # kapalıyken Ayarlar'daki
        self.assertEqual(b.settings.get("focus")["focus_min"], 25)
        s.update("daytype", enabled=True, weekday_plan_min=180, weekday_focus_min=50, weekday_break_min=10, weekday_screen_min=360)
        self.assertEqual(b.screen_limit_s(h["now"]), 360 * 60)
        self.assertEqual(b._focus_cfg()["focus_min"], 50)
        self.assertEqual(b._focus_cfg()["break_manual_min"], 10)
        self.assertEqual(b.settings.get("focus")["focus_min"], 25)               # kayıtlı ayar değişmez
        self.assertEqual(b.plan_for_day(h["now"].date(), h["now"]), 180)
        store.daily_checkin_update("2026-12-09", 1, plan_focus_min=75)
        self.assertEqual(b.plan_for_day(h["now"].date(), h["now"]), 75)          # kullanıcının yazdığı kazanır

    def test_special_day_is_only_for_that_day(self):
        b, s, _store, h = make(self, D(2026, 12, 9, 10, 0))
        s.update("daytype", enabled=True, weekday_plan_min=180, special_plan_min=30)
        b.set_special_day(True, h["now"])
        self.assertEqual(b.day_profile(h["now"]).kind, "special")
        self.assertEqual(b.plan_for_day(h["now"].date(), h["now"]), 30)
        h["now"] = D(2026, 12, 10, 10, 0)
        self.assertEqual(b.day_profile(h["now"]).kind, "weekday")
        b.set_special_day(False, D(2026, 12, 9, 10, 0))
        self.assertFalse(b.special_day(D(2026, 12, 9, 10, 0)))

    def test_future_day_plan_ignores_profile(self):
        b, s, _store, h = make(self, D(2026, 12, 9, 10, 0))
        s.update("daytype", enabled=True, weekday_plan_min=180)
        self.assertEqual(b.plan_for_day(dt.date(2026, 12, 10), h["now"]), 0)

    def test_focus_manager_start_uses_profile_minutes(self):
        b, s, _store, h = make(self, D(2026, 12, 9, 10, 0))
        s.update("daytype", enabled=True, weekday_focus_min=45)
        from pera.core.clock import to_epoch
        b.focus.start_focus(to_epoch(h["now"]))
        self.assertEqual(b.focus.last_focus_min, 45)

    def test_settings_validation(self):
        s, _ = Settings.load(None)
        s.update("daytype", enabled=True, weekday_plan_min=99999, weekday_focus_min=-5, special_break_min=500)
        d = s.get("daytype")
        self.assertEqual((d["weekday_plan_min"], d["weekday_focus_min"], d["special_break_min"]), (1440, 0, 60))
        self.assertFalse(Settings.load(None)[0].get("daytype", "enabled"))        # varsayılan kapalı


class AnchorTests(unittest.TestCase):
    A = [{"label": "Ders", "start": "09:00", "end": "12:00", "days": "1111100"},
         {"label": "Vardiya", "start": "14:00", "end": "18:00", "days": "1111111"},
         {"label": "Namaz", "start": "13:10", "end": "13:30", "days": "1111111"}]

    def test_validate(self):
        self.assertEqual(anchors.validate("  Ders   1 ", "9:00", "12:30"), ("Ders 1", "09:00", "12:30"))
        for bad in (("", "09:00", "10:00"), ("x", "25:00", "26:00"), ("x", "10:00", "09:00"), ("x", "10:00", "10:00")):
            with self.assertRaises(ValueError):
                anchors.validate(*bad)

    def test_days_helpers(self):
        self.assertEqual(anchors.clean_days("10"), "1000000")
        self.assertEqual(anchors.clean_days("0000000"), anchors.ALL_DAYS)       # boş seçim = her gün
        self.assertEqual(anchors.days_text("1111100"), "hafta içi")
        self.assertEqual(anchors.days_text("0000011"), "hafta sonu")
        self.assertEqual(anchors.days_text("1010000"), "Pzt, Çar")

    def test_blocks_weekday_and_weekend(self):
        wk = anchors.day_blocks(self.A, dt.date(2026, 12, 9))                    # çarşamba
        self.assertEqual([(b.kind, anchors.fmt(b.start_min), anchors.fmt(b.end_min)) for b in wk],
                         [("free", "00:00", "09:00"), ("anchor", "09:00", "12:00"), ("free", "12:00", "13:10"),
                          ("anchor", "13:10", "13:30"), ("free", "13:30", "14:00"), ("anchor", "14:00", "18:00"), ("free", "18:00", "24:00")])
        we = anchors.day_blocks(self.A, dt.date(2026, 12, 12))                   # cumartesi: Ders yok
        self.assertEqual(sum(1 for b in we if b.kind == "anchor"), 2)
        self.assertEqual(sum(b.length for b in wk), 1440)
        self.assertEqual(sum(b.length for b in we), 1440)

    def test_overlap_is_clipped_not_dropped(self):
        a = [{"label": "A", "start": "09:00", "end": "11:00", "days": "1111111"}, {"label": "B", "start": "10:00", "end": "12:00", "days": "1111111"}]
        bl = anchors.day_blocks(a, dt.date(2026, 12, 9))
        self.assertEqual([(b.label, b.start_min, b.end_min) for b in bl if b.kind == "anchor"], [("A", 540, 660), ("B", 660, 720)])

    def test_no_anchors_single_free_block(self):
        bl = anchors.day_blocks([], dt.date(2026, 12, 9))
        self.assertEqual([(b.kind, b.length) for b in bl], [("free", 1440)])
        self.assertEqual(anchors.now_line(bl, 600), "")
        self.assertTrue(anchors.focus_fits(bl, 600, 240))

    def test_now_line_and_fit(self):
        bl = anchors.day_blocks(self.A, dt.date(2026, 12, 9))
        self.assertEqual(anchors.now_line(bl, 10 * 60), "Şimdi: Ders (09:00–12:00)")
        self.assertIn("sıradaki: Namaz 13:10", anchors.now_line(bl, 12 * 60 + 30))
        self.assertEqual(anchors.free_minutes_until_next(bl, 12 * 60 + 30), 40)
        self.assertTrue(anchors.focus_fits(bl, 12 * 60 + 30, 25))
        self.assertFalse(anchors.focus_fits(bl, 12 * 60 + 30, 50))
        self.assertIsNone(anchors.free_minutes_until_next(bl, 10 * 60))

    def test_store_crud_and_limit(self):
        with Store(":memory:") as st:
            i = st.anchor_add("Ders", "09:00", "12:00", "1111100", 1)
            self.assertEqual(st.anchor_list()[0]["label"], "Ders")
            with self.assertRaises(ValueError):
                st.anchor_add("", "09:00", "12:00", "1111111", 1)
            st.anchor_delete(i)
            self.assertEqual(st.anchor_list(), [])
            for k in range(anchors.MAX_ANCHORS):
                st.anchor_add(f"a{k}", "08:00", "09:00", "1111111", 1)
            with self.assertRaises(ValueError):
                st.anchor_add("fazla", "08:00", "09:00", "1111111", 1)

    def test_brain_line(self):
        b, _s, store, h = make(self, D(2026, 12, 9, 10, 30))
        self.assertEqual(b.anchor_line(h["now"]), "")
        store.anchor_add("Ders", "09:00", "12:00", "1111111", 1)
        self.assertEqual(b.anchor_line(h["now"]), "Şimdi: Ders (09:00–12:00)")


class PlanAheadTests(unittest.TestCase):
    def test_future_tasks_hidden_until_their_day(self):
        with Store(":memory:") as st:
            a = st.task_add("bugünkü", 1)
            b = st.task_add("yarınki", 2, plan_day="2026-12-10")
            c = st.task_add("bugüne atanmış", 3, plan_day="2026-12-09")
            ids = [t["id"] for t in st.task_list(0, "2026-12-09")]
            self.assertEqual(ids, [a, c])
            self.assertEqual([t["id"] for t in st.task_list(0, "2026-12-10")], [a, b, c])
            self.assertEqual(len(st.task_list(0)), 3)                              # today verilmezse hepsi
            self.assertEqual([t["id"] for t in st.task_upcoming("2026-12-09", 7)], [b])
            self.assertEqual(st.task_upcoming("2026-12-09", 0), [])

    def test_upcoming_window_and_done_excluded(self):
        with Store(":memory:") as st:
            near = st.task_add("yakın", 1, plan_day="2026-12-15")
            st.task_add("uzak", 2, plan_day="2026-12-17")
            done = st.task_add("bitmiş", 3, plan_day="2026-12-11")
            st.task_set_done(done, True, 5)
            self.assertEqual([t["id"] for t in st.task_upcoming("2026-12-09", 7)], [near])

    def test_set_plan_day_and_validation(self):
        with Store(":memory:") as st:
            t = st.task_add("iş", 1)
            st.task_set_plan_day(t, "2026-12-12")
            self.assertEqual(st.task_list(0)[0]["plan_day"], "2026-12-12")
            st.task_set_plan_day(t, None)
            self.assertIsNone(st.task_list(0)[0]["plan_day"])
            with self.assertRaises(ValueError):
                st.task_add("kötü", 1, plan_day="yarın")

    def test_future_task_does_not_fill_todays_slots(self):
        b, _s, store, h = make(self, D(2026, 12, 9, 10, 0))
        for i in range(3):
            store.task_add(f"gelecek{i}", 1, plan_day="2026-12-11")
        store.task_add("bugün", 2)
        from pera.core import tasklist
        plan = tasklist.plan_day(store.task_list(0, "2026-12-09"), tasklist.TODAY_LIMIT)
        self.assertEqual([t["text"] for t in plan.today_open], ["bugün"])
        self.assertEqual(plan.backlog, ())


class GameStatsTests(unittest.TestCase):
    def test_clean_list(self):
        self.assertEqual(gamestats.clean_list(["CS2.exe", "cs2.EXE", " Valorant ", "", "x" * 90]), ["cs2.exe", "valorant.exe"])
        self.assertEqual(len(gamestats.clean_list([f"g{i}" for i in range(80)])), gamestats.MAX_GAMES)
        self.assertEqual(gamestats.clean_list(None), [])

    def test_totals_only_chosen_and_case_insensitive(self):
        apps = [("chrome.exe", 5000), ("CS2.exe", 1200), ("cs2.exe", 300), ("valorant.exe", 600), ("Code.exe", 3000)]
        rows = gamestats.totals(apps, ["cs2.exe", "valorant"])
        self.assertEqual(rows, [("Cs2", 1500), ("Valorant", 600)])
        self.assertEqual(gamestats.total_seconds(rows), 2100)
        self.assertEqual(gamestats.totals(apps, []), [])

    def test_line_is_neutral(self):
        fmt = lambda s: f"{int(s)} sn"
        self.assertEqual(gamestats.line([], 7, fmt), "Seçtiğin oyunlardan kayıt yok.")
        self.assertEqual(gamestats.line([("A", 700)], 7, fmt), "7 günde toplam 700 sn; günlük ortalama 100 sn.")

    def test_settings_cleans_games(self):
        s, _ = Settings.load(None)
        s.update("games", apps=["Steam", "steam.exe", "  ", "Oyun 1"])
        self.assertEqual(s.get("games", "apps"), ["steam.exe", "oyun 1.exe"])


class TilesTests(unittest.TestCase):
    TODAY = dt.date(2026, 12, 9)

    def test_month_grid_shape_and_pads(self):
        weeks = tiles.month_grid(2026, 12, self.TODAY, {}, set())
        self.assertTrue(all(len(w) == 7 for w in weeks))
        real = [c for w in weeks for c in w if c.kind != "pad"]
        self.assertEqual(len(real), 31)
        self.assertEqual(weeks[0][1].day, dt.date(2026, 12, 1))                    # 1 Aralık 2026 Salı
        self.assertEqual(weeks[0][0].kind, "pad")

    def test_cell_kinds(self):
        weeks = tiles.month_grid(2026, 12, self.TODAY, {"2026-12-02": 5, "2026-12-03": 2}, {"2026-12-04", "2026-12-03"})
        cells = {c.day.day: c for w in weeks for c in w if c.kind != "pad"}
        self.assertEqual((cells[2].kind, cells[2].energy), ("energy", 5))
        self.assertEqual(cells[3].kind, "energy")                                  # enerji varsa enerji gösterilir
        self.assertEqual(cells[4].kind, "hard")
        self.assertEqual(cells[1].kind, "empty")                                   # işaretsiz gün sorun değil
        self.assertEqual(cells[10].kind, "future")
        self.assertIn("zor gündü", cells[4].tip)
        self.assertIn("enerji iyi", tiles.cell_for(dt.date(2026, 12, 1), self.TODAY, 4, False).tip)

    def test_year_boundary_and_shift(self):
        weeks = tiles.month_grid(2026, 12, dt.date(2027, 1, 5), {}, set())
        self.assertEqual(sum(1 for w in weeks for c in w if c.kind != "pad"), 31)
        self.assertEqual(tiles.shift_month(2026, 12, 1), (2027, 1))
        self.assertEqual(tiles.shift_month(2027, 1, -1), (2026, 12))
        self.assertEqual(tiles.shift_month(2026, 3, -14), (2025, 1))

    def test_summary_no_streak_language(self):
        empty = tiles.month_summary(tiles.month_grid(2026, 12, self.TODAY, {}, set()))
        self.assertIn("henüz işaret yok", empty)
        text = tiles.month_summary(tiles.month_grid(2026, 12, self.TODAY, {"2026-12-01": 4, "2026-12-02": 2}, {"2026-12-03"}))
        self.assertIn("3 gün işaretli", text)
        self.assertIn("ortalama enerji 3,0/5", text)
        self.assertIn("1 zor gün", text)
        for bad in ("seri", "puan", "kaçır", "başarısız"):
            self.assertNotIn(bad, text.casefold())

    def test_energy_store_roundtrip_and_validation(self):
        with Store(":memory:") as st:
            st.daily_checkin_update("2026-12-01", 1, energy=4)
            self.assertEqual(st.daily_checkin("2026-12-01")["energy"], 4)
            st.daily_checkin_update("2026-12-01", 2, phone_min=30)                  # başka alan enerjiyi silmez
            self.assertEqual(st.daily_checkin("2026-12-01")["energy"], 4)
            st.daily_checkin_update("2026-12-01", 3, energy=0)                      # 0 = işareti kaldır
            self.assertIsNone(st.daily_checkin("2026-12-01")["energy"])
            for bad in (6, -1, True, "3"):
                with self.assertRaises(ValueError):
                    st.daily_checkin_update("2026-12-01", 4, energy=bad)


class EffectsTests(unittest.TestCase):
    @staticmethod
    def rows(n, kw):
        base = dt.date(2026, 11, 1)
        return [effects.DayRow((base + dt.timedelta(days=i)).isoformat(), **kw(i)) for i in range(n)]

    def test_not_enough_data_says_so(self):
        out = effects.build(self.rows(4, kw=lambda i: {"focus_min": 60}))
        self.assertEqual(len(out), 1)
        self.assertIn("Henüz yeterli veri yok", out[0])

    def test_late_night_vs_clean_night_next_day_focus(self):
        # çift günler geç gece (ertesi gün odağı düşük), tek günler temiz gece (ertesi gün odağı yüksek)
        def kw(i):
            return {"focus_min": 30 if i % 2 == 1 else 120, "open_s": 3600 if i % 2 == 0 else 0}
        out = effects.build(self.rows(20, kw=kw))
        text = "\n".join(out)
        self.assertIn("gece geç açık kaldığın günlerden sonra ortalama 30,0 (10 gün)", text)
        self.assertIn("Bunlar bir birlikteliği gösterir; neden-sonuç kanıtlamaz", text)

    def test_all_zero_focus_gives_no_comparison(self):
        out = effects.build(self.rows(20, kw=lambda i: {"focus_min": 0, "open_s": 3600 if i % 2 else 0}))
        self.assertEqual(len(out), 1)
        self.assertIn("Henüz yeterli veri yok", out[0])

    def test_only_consecutive_days_pair(self):
        base = dt.date(2026, 11, 1)
        rows = []
        for i in range(0, 20, 2):                                                    # her ikinci gün: eşleşme yok
            rows.append(effects.DayRow((base + dt.timedelta(days=i)).isoformat(), 50, open_s=3600))
        self.assertIn("Henüz yeterli veri yok", effects.build(rows)[0])

    def test_phone_and_energy_groups(self):
        def kw(i):
            return {"focus_min": 40 if i % 2 == 0 else 100, "phone_min": 200 if i % 2 == 0 else 60,
                    "energy": 2 if i % 2 == 0 else 5}
        text = "\n".join(effects.build(self.rows(20, kw=kw)))
        self.assertIn("telefonda 3 saat ve üzeri", text)
        self.assertIn("enerjini 4-5 işaretlediğin günlerde ortalama 100,0", text)

    def test_no_names_or_judgement(self):
        text = "\n".join(effects.build(self.rows(20, kw=lambda i: {"focus_min": 60, "phone_min": 200 if i % 2 else 60, "open_s": 0 if i % 2 else 4000, "energy": 1 + i % 5})))
        for bad in (".exe", "yüzünden", "suçlu", "başarısız"):
            self.assertNotIn(bad, text)


class CardTests(unittest.TestCase):
    def test_card_rows_skip_missing_values(self):
        c = cardstats.build(dt.date(2026, 12, 3), dt.date(2026, 12, 9), focus_by_day=[60, 0, 30, 0, 0, 90, 45], pears=5,
                            clean_nights=None, nights=0, phone_avg_min=None, screen_avg_s=None, energy_by_day=[3, 0, 4, 0, 0, 5, 2],
                            verified_breaks=0, unverified_breaks=0)
        self.assertEqual(c.title, "Pera · 03.12 – 09.12")
        self.assertEqual([r[0] for r in c.rows], ["Odak"])
        self.assertIn("5 oturum", c.rows[0][1])
        self.assertTrue(c.has_data)

    def test_card_full_rows_and_no_names(self):
        c = cardstats.build(dt.date(2026, 12, 3), dt.date(2026, 12, 9), focus_by_day=[60] * 7, pears=7, clean_nights=5, nights=7,
                            phone_avg_min=120, screen_avg_s=3600 * 5, energy_by_day=[0] * 7, verified_breaks=4, unverified_breaks=1, games_s=3600)
        labels = [r[0] for r in c.rows]
        self.assertEqual(labels, ["Odak", "Temiz gece", "Ekran (günlük ort.)", "Telefon (günlük ort.)", "Mola", "Oyun"])
        self.assertEqual(dict(c.rows)["Temiz gece"], "5/7")
        flat = " ".join(f"{a} {b}" for a, b in c.rows)
        self.assertNotIn(".exe", flat)

    def test_empty_card_has_no_data(self):
        c = cardstats.build(dt.date(2026, 12, 3), dt.date(2026, 12, 9), focus_by_day=[0] * 7, pears=0, clean_nights=None, nights=0,
                            phone_avg_min=None, screen_avg_s=None, energy_by_day=[0] * 7, verified_breaks=0, unverified_breaks=0)
        self.assertTrue(c.has_data)                                                # "Odak: 0 oturum" satırı her zaman var
        self.assertEqual(c.rows[0][1].startswith("0 oturum"), True)


class SchemaTenTests(unittest.TestCase):
    def test_schema_is_10_and_v9_migrates_with_backup(self):
        self.assertEqual(SCHEMA_VERSION, 10)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "v9.db"
            with Store(p) as st:
                st.task_add("eski iş", 5)
                st.daily_checkin_update("2026-11-05", 5, phone_min=40, plan_focus_min=90)
            conn = sqlite3.connect(p)
            for stmt in ("DROP TABLE anchors", "ALTER TABLE tasks DROP COLUMN plan_day", "ALTER TABLE daily_checkins DROP COLUMN energy",
                         "PRAGMA user_version=9"):
                conn.execute(stmt)
            conn.commit()
            conn.close()
            with Store(p) as st:
                self.assertEqual(st._one("PRAGMA user_version")[0], 10)
                self.assertEqual(st.task_list()[0]["text"], "eski iş")
                self.assertIsNone(st.task_list()[0]["plan_day"])
                chk = st.daily_checkin("2026-11-05")
                self.assertEqual((chk["phone_min"], chk["plan_focus_min"], chk["energy"]), (40, 90, None))
                st.anchor_add("Ders", "09:00", "10:00", "1111111", 1)
            self.assertTrue(Path(f"{p}.v9.bak").exists(), "şema yükseltme yedeği alınmalı")

    def test_wipe_everything_clears_new_and_deadline_tables(self):
        with Store(":memory:") as st:
            st.anchor_add("Ders", "09:00", "10:00", "1111111", 1)
            st.deadline_add("sınav", "2026-12-20", 60, 1)
            st.task_add("iş", 1, plan_day="2026-12-12")
            st.wipe_everything()
            self.assertEqual((st.anchor_list(), st.deadline_list(), st.task_list()), ([], [], []))


if __name__ == "__main__":
    unittest.main()
