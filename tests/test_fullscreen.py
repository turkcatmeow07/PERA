"""Tur 12 (T12.1–T12.4): Pear ve tam ekran: görünürlük kararı, kenardan bakma, üstte kalma, tanı raporu, ayar göçü, gerçek PetWindow davranışı."""
from __future__ import annotations

import itertools
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from pera.core import settings as st
from pera.mascot import fullscreen as fs

NOTIFS = (None, "ok", "busy", "fullscreen", "presentation", "quiet", "away")
CLASSES = (None, "ApplicationFrameWindow", "Chrome_WidgetWin_1", "UnityWndClass", "SDL_app", "WinUIDesktopWin32WindowClass", "")


class DecisionTableTests(unittest.TestCase):
    def test_presentation_is_hidden_in_every_mode_and_class(self):
        for mode, cls, peek in itertools.product(fs.MODES, CLASSES, (True, False)):
            d = fs.decide(mode, "presentation", cls, peek)
            self.assertEqual((d.visible, d.peek), (False, False), (mode, cls, peek))

    def test_d3d_fullscreen_games_are_never_shown(self):
        for mode, peek in itertools.product(fs.MODES, (True, False)):
            for cls in (None, "", "UnityWndClass", "SDL_app", "UnrealWindow"):
                self.assertFalse(fs.decide(mode, "fullscreen", cls, peek).visible, (mode, cls))

    def test_hide_and_games_only_hide_all_d3d_fullscreen_even_app_like(self):
        for mode in ("hide", "games_only"):
            for cls in fs.APP_LIKE_CLASSES:
                self.assertFalse(fs.decide(mode, "fullscreen", cls, True).visible, (mode, cls))

    def test_show_mode_shows_app_like_fullscreen_with_peek(self):
        for cls in fs.APP_LIKE_CLASSES:
            d = fs.decide("show", "fullscreen", cls, True)
            self.assertEqual((d.visible, d.peek, d.reason), (True, True, "tam_ekran_uygulama_goster"), cls)
        d = fs.decide("show", "fullscreen", "ApplicationFrameWindow", False)
        self.assertEqual((d.visible, d.peek), (True, False))                      # peek kapalıysa normal görünür

    def test_busy_fullscreen_window_is_visible_and_peeks_when_enabled(self):
        for mode in fs.MODES:
            self.assertEqual(fs.decide(mode, "busy", "ApplicationFrameWindow", True), fs.Decision(True, True, "tam_ekran_pencere"))
            self.assertEqual(fs.decide(mode, "busy", None, False), fs.Decision(True, False, "tam_ekran_pencere"))

    def test_normal_states_are_visible_without_peek(self):
        for mode, n, cls in itertools.product(fs.MODES, (None, "ok", "quiet", "away"), CLASSES):
            self.assertEqual(fs.decide(mode, n, cls, True), fs.Decision(True, False, "normal"))

    def test_unknown_mode_falls_back_to_hide(self):
        self.assertFalse(fs.decide("???", "fullscreen", "ApplicationFrameWindow", True).visible)

    def test_exhaustive_scan_has_only_known_reasons_and_consistent_flags(self):
        reasons = set()
        for mode, n, cls, peek in itertools.product(fs.MODES + ("x",), NOTIFS, CLASSES, (True, False)):
            d = fs.decide(mode, n, cls, peek)
            reasons.add(d.reason)
            if d.peek:
                self.assertTrue(d.visible)                                         # peek yalnızca görünürken
            if n == "presentation" or (n == "fullscreen" and not fs.is_app_like(cls)):
                self.assertFalse(d.visible)                                        # oyun ve sunumda her zaman gizli
        self.assertEqual(reasons, {"sunum", "tam_ekran_gizle", "oyun", "tam_ekran_uygulama_goster", "oyun_benzeri_sinif", "tam_ekran_pencere", "normal"})

    def test_class_helper(self):
        self.assertTrue(fs.is_app_like("ApplicationFrameWindow"))
        self.assertFalse(fs.is_app_like("UnityWndClass"))
        self.assertFalse(fs.is_app_like(None))
        self.assertFalse(fs.is_app_like(""))


class PeekTests(unittest.TestCase):
    def test_cycle_is_ten_seconds_per_minute(self):
        self.assertTrue(all(fs.peek_visible(t) for t in (0, 5, 9.9, 60, 69.9, 120)))
        self.assertFalse(any(fs.peek_visible(t) for t in (10, 30, 59.9, 70, 119)))
        self.assertTrue(fs.peek_visible(-5))                                        # negatif süre güvenli

    def test_geometry_is_flush_with_the_chosen_edge_and_inside_monitor(self):
        mon, size = (0, 0, 1920, 1080), 132
        x, y = fs.peek_geometry("bottom", mon, size)
        self.assertEqual(y + size, 1080)                                            # alt kenara yaslı
        self.assertTrue(0 <= x and x + size <= 1920)
        x, y = fs.peek_geometry("left", mon, size)
        self.assertEqual(x, 0)
        self.assertTrue(0 <= y and y + size <= 1080)
        x, y = fs.peek_geometry("right", mon, size)
        self.assertEqual(x + size, 1920)

    def test_geometry_on_second_monitor_with_offsets(self):
        mon = (1920, -200, 3840, 880)
        for edge in ("bottom", "left", "right"):
            x, y = fs.peek_geometry(edge, mon, 132)
            self.assertTrue(mon[0] <= x and x + 132 <= mon[2] and mon[1] <= y and y + 132 <= mon[3], edge)
        self.assertEqual(fs.peek_geometry("bottom", mon, 132)[1] + 132, 880)

    def test_peek_animations_exist_and_touch_their_edge(self):
        root = Path(__file__).resolve().parents[1] / "assets" / "pear" / "sprites"
        meta = json.loads((root / "manifest.json").read_text(encoding="utf-8"))["anims"]
        for name, anchor in (("peek_bottom", "bottom"), ("peek_left", "left"), ("peek_right", "right")):
            self.assertEqual(meta[name]["anchor"], anchor)
            self.assertTrue(meta[name]["loop"])


class TopmostTests(unittest.TestCase):
    def test_reassert_only_when_needed(self):
        f = fs.should_reassert_topmost
        self.assertTrue(f(True, True, False, "ok", 0, 10))                          # üstte değil
        self.assertTrue(f(True, True, True, "fullscreen", 0, 10))                   # tam ekran uygulama varken
        self.assertTrue(f(True, True, True, "busy", 0, 10))
        self.assertFalse(f(True, True, True, "ok", 0, 10))                          # zaten üstte, tam ekran yok: dokunma (Pera'nın kendi pencerelerinin önüne geçmesin)
        self.assertFalse(f(True, True, None, "ok", 0, 10))                          # bilinmiyor (Windows dışı)

    def test_never_when_off_hidden_or_too_soon(self):
        f = fs.should_reassert_topmost
        self.assertFalse(f(False, True, False, "fullscreen", 0, 100))
        self.assertFalse(f(True, False, False, "fullscreen", 0, 100))
        self.assertFalse(f(True, True, False, "fullscreen", 8, 10))                 # 5 sn dolmadı
        self.assertTrue(f(True, True, False, "fullscreen", 5, 10))


class ReportTests(unittest.TestCase):
    def obs(self, **kw):
        base = dict(notif="fullscreen", fg_class="ApplicationFrameWindow", covers_monitor=True, visible=True, peek=True,
                    reason="tam_ekran_uygulama_goster", topmost=True, ts=1)
        base.update(kw)
        return fs.Observation(**base)

    def test_log_keeps_latest_unique_pairs_and_is_bounded(self):
        log = fs.ObservationLog(limit=3)
        for i, cls in enumerate(("a", "b", "c", "d")):
            log.add(self.obs(fg_class=cls, ts=i))
        self.assertEqual([o.fg_class for o in log.items()], ["d", "c", "b"])      # en yeni üstte, en eski düştü
        log.add(self.obs(fg_class="b", ts=9))
        self.assertEqual([o.fg_class for o in log.items()], ["b", "d", "c"])      # aynı çift yeniden eklenince öne geçer, çoğalmaz
        log.add(self.obs(notif="busy", fg_class="b"))
        self.assertEqual(len(log.items()), 3)

    def test_report_has_the_diagnostic_facts_and_no_titles(self):
        cur = {"notif": "fullscreen", "fg_class": "ApplicationFrameWindow", "visible": False, "reason": "tam_ekran_gizle", "peek": False, "topmost": True}
        text = fs.format_report("hide", True, True, cur, [self.obs()], "4.19.0")
        for needle in ("Pera 4.19.0", "Tam ekranda gizle", "Bildirim durumu: fullscreen", "Ön plan pencere sınıfı: ApplicationFrameWindow",
                       "uygulama benzeri: evet", "Pear üstte (TOPMOST): evet", "Pear görünür: hayır (tam_ekran_gizle)", "ekranı kaplıyor=evet"):
            self.assertIn(needle, text)
        self.assertNotIn("başlık:", text.lower())

    def test_report_without_observations_explains_how_to_capture(self):
        text = fs.format_report("show", False, False, {}, [])
        self.assertIn("Henüz yok", text)
        self.assertIn("bilinmiyor", text)
        self.assertIn("kenardan bakma: hayır", text)

    def test_report_marks_unknown_class_as_not_app_like(self):
        text = fs.format_report("show", True, True, {"notif": "fullscreen", "fg_class": "UnityWndClass"}, [])
        self.assertIn("uygulama benzeri: hayır", text)


class SettingsMigrationTests(unittest.TestCase):
    def test_defaults(self):
        m = st.normalize({})["mascot"]
        self.assertEqual((m["fullscreen_mode"], m["keep_on_top"]), ("hide", True))
        self.assertTrue(st.normalize({})["pet"]["peek"])

    def test_legacy_hide_fullscreen_maps_to_mode(self):
        self.assertEqual(st.normalize({"mascot": {"hide_fullscreen": True}})["mascot"]["fullscreen_mode"], "hide")
        self.assertEqual(st.normalize({"mascot": {"hide_fullscreen": False}})["mascot"]["fullscreen_mode"], "show")

    def test_explicit_mode_wins_and_garbage_falls_back(self):
        self.assertEqual(st.normalize({"mascot": {"hide_fullscreen": False, "fullscreen_mode": "games_only"}})["mascot"]["fullscreen_mode"], "games_only")
        self.assertEqual(st.normalize({"mascot": {"fullscreen_mode": "???"}})["mascot"]["fullscreen_mode"], "hide")
        self.assertEqual(st.normalize({"mascot": {"hide_fullscreen": False, "fullscreen_mode": 5}})["mascot"]["fullscreen_mode"], "show")
        self.assertEqual(st.normalize({"mascot": {"keep_on_top": "x"}})["mascot"]["keep_on_top"], True)


_SCRIPT = r"""
import json, time
from PySide6.QtWidgets import QApplication
app = QApplication([])
from pera.core.settings import Settings
from pera.mascot import desktop
from pera.mascot.rails import Rail
from pera.ui import pet as petmod
from pera.ui.pet import PetWindow
settings, _ = Settings.load(None)
settings.update("mascot", enabled=True)

class B:
    notif = "ok"
    def mascot_context(self):
        return {"hour": 14, "wake_hour": 7, "focus": "idle", "afk_s": 0, "night": "none", "quiet": self.notif in ("busy", "presentation"),
                "hard_day": False, "sleep_zone": False, "fullscreen": self.notif == "fullscreen", "notification": self.notif}
    def pet_interact(self):
        return []

brain = B()
w = PetWindow(brain, settings)
w.start()
w.body.set_rails([Rail(0, 1920, 800, "floor")]); w.body.place_on(w.body.rails[0], 900)
desktop.foreground_class = lambda: brain.fg
desktop.foreground_covers_monitor = lambda: True
desktop.window_is_topmost = lambda hwnd: True
calls = []
desktop.set_window_topmost = lambda hwnd: calls.append(hwnd) or True
FULL = [(0, 0, 1920, 1080)]                                   # sabit monitör: sonuç gerçek ekrana ve işletim sistemine bağlı olmasın
desktop.monitor_full_areas = lambda: FULL
placed = []
w._place = lambda x, y: placed.append((int(x), int(y)))        # gerçek pencere konumlandırma (Windows'ta SetWindowPos) yerine kaydet
clock = [1000.0]
petmod.time.monotonic = lambda: clock[0]
out = {}

def run(notif, fg, mode, peek=True, advance=4.0):
    brain.notif, brain.fg = notif, fg
    settings.update("mascot", fullscreen_mode=mode)
    settings.update("pet", peek=peek)
    clock[0] += advance
    w._step()
    return w.isVisible()

out["normal"] = run("ok", None, "hide")
out["hide_fullscreen"] = run("fullscreen", "ApplicationFrameWindow", "hide")
out["games_only_fullscreen"] = run("fullscreen", "ApplicationFrameWindow", "games_only")
out["show_app"] = run("fullscreen", "ApplicationFrameWindow", "show")
px, py = placed[-1]
out["show_app_geo"] = [px, py, px + w._phys, py + w._phys]          # fiziksel px
out["area_bottom"] = max(a[3] for a in FULL)
out["show_app_peek"] = w._decision.peek
out["show_game"] = run("fullscreen", "UnityWndClass", "show")
out["presentation"] = run("presentation", "PPTFrameClass", "show")
# kenardan bakma döngüsü: busy -> görünür (ilk 10 sn), 15 sn sonra gizli, 60 sn sonra yeniden görünür
out["busy_peek_start"] = run("busy", "ApplicationFrameWindow", "hide", advance=4.0)
t0 = clock[0]
out["busy_peek_visible_early"] = run("busy", "ApplicationFrameWindow", "hide", advance=3.0)
out["busy_peek_hidden_mid"] = run("busy", "ApplicationFrameWindow", "hide", advance=15.0)
out["busy_peek_visible_again"] = run("busy", "ApplicationFrameWindow", "hide", advance=50.0)
out["busy_no_peek"] = run("busy", "ApplicationFrameWindow", "hide", peek=False)
out["no_peek_flag"] = w._decision.peek
out["back_to_normal"] = run("ok", None, "hide")
out["topmost_calls_fullscreen"] = len(calls) > 0
report = w.visibility_report("4.19.0")
out["report_has_class"] = "ApplicationFrameWindow" in report and "UnityWndClass" in report
out["report_has_presentation"] = "durum=presentation" in report
print("RESULT " + json.dumps(out))
"""


class PetWindowFullscreenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONPATH=str(root))
        proc = subprocess.run([sys.executable, "-c", _SCRIPT], cwd=root, env=env, capture_output=True, text=True, timeout=120)
        line = next((ln for ln in proc.stdout.splitlines() if ln.startswith("RESULT ")), None)
        if line is None:
            raise AssertionError("alt süreç başarısız:\n" + proc.stdout[-800:] + proc.stderr[-1800:])
        cls.r = json.loads(line[7:])

    def test_mode_hide_and_games_only_hide_fullscreen(self):
        self.assertTrue(self.r["normal"])
        self.assertFalse(self.r["hide_fullscreen"])
        self.assertFalse(self.r["games_only_fullscreen"])

    def test_show_mode_shows_app_but_hides_game_and_presentation(self):
        self.assertTrue(self.r["show_app"])
        self.assertFalse(self.r["show_game"])
        self.assertFalse(self.r["presentation"])

    def test_peek_window_is_flush_with_screen_bottom(self):
        left, top, right, bottom = self.r["show_app_geo"]
        self.assertTrue(self.r["show_app_peek"])
        self.assertEqual(bottom, self.r["area_bottom"])                             # monitörün alt kenarına yaslı
        self.assertGreater(right - left, 100)

    def test_peek_cycle_shows_ten_seconds_each_minute(self):
        self.assertTrue(self.r["busy_peek_start"])
        self.assertTrue(self.r["busy_peek_visible_early"])
        self.assertFalse(self.r["busy_peek_hidden_mid"])
        self.assertTrue(self.r["busy_peek_visible_again"])

    def test_peek_off_means_normal_visible_and_leaving_fullscreen_restores(self):
        self.assertTrue(self.r["busy_no_peek"])
        self.assertFalse(self.r["no_peek_flag"])
        self.assertTrue(self.r["back_to_normal"])

    def test_topmost_is_reasserted_during_fullscreen_and_report_lists_observations(self):
        self.assertTrue(self.r["topmost_calls_fullscreen"])
        self.assertTrue(self.r["report_has_class"])
        self.assertTrue(self.r["report_has_presentation"])


if __name__ == "__main__":
    unittest.main()
