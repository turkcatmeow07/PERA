import csv
import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path

from pera.core import exportdata, garden
from pera.core.clock import day_bounds
from pera.core.reminders import AwarenessWatcher, BreakAdvisor, ReminderGate
from pera.core.store import Store
from pera.core.messages import MessageBook, POOLS, backoff_minutes
from pera.core.focus import FocusManager
from pera.core.settings import DEFAULTS, normalize


class ExportTests(unittest.TestCase):
    def test_csv_formula_injection_neutralised(self):
        self.assertEqual(exportdata.csv_safe("=HYPERLINK(1)"), "'=HYPERLINK(1)")
        self.assertEqual(exportdata.csv_safe("@x"), "'@x")
        self.assertEqual(exportdata.csv_safe("normal"), "normal")

    def test_exports_roundtrip_without_reasons_by_default(self):
        s = Store(":memory:")
        self.addCleanup(s.close)
        day = dt.date(2026, 11, 6)
        lo, _ = day_bounds(day)
        s.add_activity("pera", "active", "code.exe", lo, lo + 600)
        s.snooze_add(lo, lo + 10, "minutes", "çok özel gerekçe metni burada")
        with tempfile.TemporaryDirectory() as d:
            exportdata.export_json(s, Path(d) / "a.json", day, 2)
            data = json.loads((Path(d) / "a.json").read_text(encoding="utf-8-sig"))
            self.assertEqual(data["gunler"][1]["aktif_sn"], 600)
            self.assertNotIn("özel gerekçe", json.dumps(data, ensure_ascii=False))
            exportdata.export_json(s, Path(d) / "b.json", day, 2, include_reasons=True)
            self.assertIn("özel gerekçe", (Path(d) / "b.json").read_text(encoding="utf-8-sig"))
            exportdata.export_days_csv(s, Path(d) / "c.csv", day, 2)
            with (Path(d) / "c.csv").open(encoding="utf-8-sig") as fh:
                rows = list(csv.reader(fh))
            self.assertEqual(len(rows), 3)
            self.assertEqual([p.name for p in Path(d).iterdir() if p.name.startswith(".")], [])


class LegacyProtectionSettingsTests(unittest.TestCase):
    def test_removed_feature_is_ignored_when_old_settings_are_loaded(self):
        cfg = normalize({"protection": {"enabled": True, "rules": ["example"]}})
        self.assertNotIn("protection", cfg)
        self.assertNotIn("protection", DEFAULTS)


class GateTests(unittest.TestCase):
    def test_gate_rules(self):
        g = ReminderGate()
        kw = dict(snoozed=False, notification="ok", toast_visible=False)
        self.assertTrue(g.allow("smart_break", 1000, **kw))
        g.shown(1000)
        self.assertFalse(g.allow("water", 1030, **kw))                 # 90 sn aralığı
        self.assertTrue(g.allow("pre", 1030, **kw))                    # gece bildirimi bekletilmez
        self.assertFalse(g.allow("pre", 1030, snoozed=True, notification="ok", toast_visible=False))
        self.assertTrue(g.allow("deadline", 1030, snoozed=True, notification="presentation", toast_visible=True))
        self.assertFalse(g.allow("smart_break", 9000, snoozed=False, notification="fullscreen", toast_visible=False))
        self.assertTrue(g.allow("nag", 9000, snoozed=False, notification="fullscreen", toast_visible=False))

    def test_advisor_backoff(self):
        a = BreakAdvisor()
        a.observe(0, True)
        self.assertTrue(a.due("water", 5400, 5400))
        a.shown("water", 5400); a.result("water", False)
        self.assertFalse(a.due("water", 5400 + 5400, 5400))            # 1,5 kat
        self.assertTrue(a.due("water", 5400 + 8200, 5400))

    def test_awareness_requires_app_change(self):
        w = AwarenessWatcher()
        self.assertEqual(w.observe(0, "steam.exe", ["steam.exe"], 30), "steam.exe")
        self.assertIsNone(w.observe(10, "steam.exe", ["steam.exe"], 30))


class MessageTests(unittest.TestCase):
    def test_no_immediate_repeat_and_all_pools_format(self):
        b = MessageBook(None)
        now = dt.datetime(2026, 11, 6, 22, 0)
        for ctx in POOLS:
            seen = []
            for _ in range(len(POOLS[ctx]) * 2):
                t, body = b.pick(ctx, now, left="15 dakika", shutdown="22:30", minutes=50, app="Steam", yesterday="5 sa", tasks=2,
                           open="1 sa 05 dk", active="40 dk", last="01:20",
                           used="5 sa", limit="8 sa", over="30 dk", goal="Rapor", latest="01:00")
                self.assertNotIn("{", t + body)
                seen.append((t, body))
            for a, c in zip(seen, seen[1:]):
                if len(POOLS[ctx]) > 1:
                    self.assertNotEqual(a, c)

    def test_backoff_caps(self):
        self.assertEqual(backoff_minutes(10, 0), 10)
        self.assertEqual(backoff_minutes(10, 100), 30)
        self.assertEqual(backoff_minutes(10, 0, "low"), 15)


class FocusTests(unittest.TestCase):
    def test_resume_and_complete(self):
        s = Store(":memory:")
        self.addCleanup(s.close)
        cfg = dict(DEFAULTS["focus"])
        f = FocusManager(s, lambda: cfg)
        f.start_focus(1000, 25)
        f2 = FocusManager(s, lambda: cfg)
        self.assertEqual(f2.resume(1000 + 600), "focus")
        self.assertEqual(f2.remaining(1000 + 600), 900)
        f3 = FocusManager(s, lambda: cfg)
        self.assertIsNone(f3.resume(1000 + 4000))                        # süre dolmuş: tamamlandı sayılır
        self.assertEqual(garden.pears_for_day(s, dt.date.fromtimestamp(1000)), 1)

    def test_long_break_after_cycles(self):
        s = Store(":memory:")
        self.addCleanup(s.close)
        cfg = dict(DEFAULTS["focus"], cycles=2)
        f = FocusManager(s, lambda: cfg)
        t = 0
        for _ in range(2):
            f.start_focus(t, 25); t += 25 * 60 + 1
            self.assertEqual(f.tick(t), "focus_done")
        f.start_break(t)
        self.assertTrue(f.state.long_break)
        self.assertEqual(f.state.planned_s, cfg["long_break_min"] * 60)

    def test_short_session_does_not_count_for_garden(self):
        s = Store(":memory:")
        self.addCleanup(s.close)
        cfg = dict(DEFAULTS["focus"])
        f = FocusManager(s, lambda: cfg)
        f.start_focus(5000, 5); f.tick(5000 + 301)
        self.assertEqual(garden.pears_for_day(s, dt.date.fromtimestamp(5000)), 0)



class WellbeingContentTests(unittest.TestCase):
    """4.4.0: göz kırpma yönergesi, mola egzersizleri ve telefon yatış listesi."""

    def test_eye_pool_teaches_full_slow_blinks(self):
        from pera.core.messages import POOLS
        text = " ".join(title + " " + body for title, body in POOLS["eye"]).lower()
        self.assertIn("on kez", text)
        self.assertIn("göz kır", text)
        self.assertIn("20", text)

    def test_break_pool_has_concrete_exercises(self):
        from pera.core.messages import POOLS
        titles = [t for t, _ in POOLS["smart_break"]]
        for wanted in ("Omuzlarını çevir", "Bilek molası", "Ayağa kalk", "Boynunu dinlendir"):
            self.assertIn(wanted, titles)

    def test_no_medical_claims_in_wellbeing_messages(self):
        from pera.core.messages import POOLS
        banned = ("tedavi", "iyileştir", "hastalık", "garanti", "kesin")
        for pool in ("eye", "smart_break", "water"):
            for title, body in POOLS[pool]:
                for word in banned:
                    self.assertNotIn(word, (title + " " + body).lower(), (pool, title))

    def test_new_default_checklist_covers_the_phone(self):
        from pera.core import settings as st
        joined = " ".join(st.DEFAULT_CHECKLIST).lower()
        self.assertIn("telefon", joined)
        self.assertIn("rahatsız etme", joined)
        self.assertTrue(all(len(item) <= 90 for item in st.DEFAULT_CHECKLIST))

    def test_untouched_old_checklist_is_upgraded_but_custom_is_kept(self):
        from pera.core import settings as st
        old = st.normalize({"night": {"checklist": st.OLD_DEFAULT_CHECKLIST}})
        self.assertEqual(old["night"]["checklist"], st.DEFAULT_CHECKLIST)
        custom = st.normalize({"night": {"checklist": ["Su iç"]}})
        self.assertEqual(custom["night"]["checklist"], ["Su iç"])
        edited = st.normalize({"night": {"checklist": st.OLD_DEFAULT_CHECKLIST + ["Kitap oku"]}})
        self.assertEqual(edited["night"]["checklist"][-1], "Kitap oku")


class EscalationAndNotificationSettingsTests(unittest.TestCase):
    def test_smart_break_escalates_when_ignored(self):
        a = BreakAdvisor()
        a.observe(0, True)
        self.assertEqual(a.tier("smart_break"), 0)
        a.result("smart_break", False); a.result("smart_break", False)
        self.assertEqual(a.tier("smart_break"), 1)
        a.result("smart_break", False); a.result("smart_break", False)
        self.assertEqual(a.tier("smart_break"), 2)
        a.result("smart_break", True)
        self.assertEqual(a.tier("smart_break"), 0)
        self.assertEqual(a.tier("water"), 0)                   # su/göz seyrekleşmeye devam eder

    def test_escalated_break_comes_sooner_not_later(self):
        a = BreakAdvisor()
        a.observe(0, True)
        a.shown("smart_break", 0)
        a.result("smart_break", False); a.result("smart_break", False)       # tier 1: aralık x0,8
        self.assertFalse(a.due("smart_break", 2399, 3000))
        self.assertTrue(a.due("smart_break", 2401, 3000))

    def test_notification_mode_setting(self):
        from pera.core import settings as st
        self.assertEqual(st.normalize({})["notifications"]["mode"], "both")
        self.assertEqual(st.normalize({"notifications": {"mode": "windows"}})["notifications"]["mode"], "windows")
        self.assertEqual(st.normalize({"notifications": {"mode": "???"}})["notifications"]["mode"], "both")


class FocusAndBudgetSettingsTests(unittest.TestCase):
    def test_defaults_and_bounds(self):
        from pera.core import settings as st
        d = st.normalize({})
        self.assertTrue(d["focus"]["break_auto_len"])
        self.assertEqual(d["sleep"]["target_h"], 8)
        self.assertFalse(d["budget"]["enabled"])
        d = st.normalize({"budget": {"enabled": True, "weekday_min": 5, "weekend_min": 99999}, "sleep": {"target_h": 99}})
        self.assertEqual((d["budget"]["weekday_min"], d["budget"]["weekend_min"]), (60, 1200))
        self.assertEqual(d["sleep"]["target_h"], 10)

    def test_opening_notification_settings_is_windows_only(self):
        from unittest import mock
        from pera.activity import winapi
        with mock.patch.object(winapi, "IS_WINDOWS", False):
            self.assertFalse(winapi.open_notification_settings())
        with mock.patch.object(winapi, "IS_WINDOWS", True), mock.patch.object(winapi.os, "startfile", create=True) as sf:
            self.assertTrue(winapi.open_notification_settings())
            sf.assert_called_once_with("ms-settings:notifications")


class TrustedClockTests(unittest.TestCase):
    def make(self, max_seen=None):
        from pera.core.clock import TrustedClock
        self.wall, self.mono = [1000.0], [50.0]
        return TrustedClock(wall=lambda: self.wall[0], mono=lambda: self.mono[0], max_seen=max_seen)

    def advance(self, seconds):
        self.wall[0] += seconds
        self.mono[0] += seconds

    def test_normal_time_follows_the_wall_clock(self):
        c = self.make()
        self.assertEqual(c.epoch(), 1000.0)
        self.advance(60)
        self.assertEqual(c.epoch(), 1060.0)
        self.assertFalse(c.tampered)

    def test_small_backward_jitter_is_tolerated(self):
        c = self.make()
        c.epoch()
        self.wall[0] -= 60
        self.assertFalse(c.tampered)
        c.epoch()
        self.assertFalse(c.tampered)

    def test_clock_set_back_continues_from_the_last_seen_time(self):
        c = self.make()
        c.epoch()
        self.advance(3600)                                     # 1 saat geçti
        before = c.epoch()
        self.wall[0] -= 7200                                   # kullanıcı saati 2 saat geri aldı
        shadow = c.epoch()
        self.assertTrue(c.tampered)
        self.assertTrue(c.consume_tamper())
        self.assertFalse(c.consume_tamper())                   # bildirim bir kez
        self.assertAlmostEqual(shadow, before, delta=1)
        self.mono[0] += 600                                    # gerçek duvar saati geride kalsa da zaman akar
        self.assertAlmostEqual(c.epoch(), before + 600, delta=1)

    def test_it_recovers_when_the_real_clock_catches_up(self):
        c = self.make()
        c.epoch()
        self.advance(3600)
        c.epoch()
        self.wall[0] -= 7200
        c.epoch()
        self.assertTrue(c.tampered)
        self.wall[0] += 9000                                   # saat düzeltildi (gölgeden ileri)
        self.mono[0] += 100
        self.assertEqual(c.epoch(), self.wall[0])
        self.assertFalse(c.tampered)

    def test_backward_jump_while_pera_was_closed_is_caught_from_the_saved_value(self):
        c = self.make(max_seen=5000.0)                         # veritabanında 5000 görülmüştü, saat 1000
        self.assertGreaterEqual(c.epoch(), 5000.0)
        self.assertTrue(c.tampered)


if __name__ == "__main__":
    unittest.main()
