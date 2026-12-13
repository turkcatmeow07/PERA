"""4.23.0 (K-41): gezinme haritası + arama, bilgi (ℹ) metinleri, hareket motoru (yay/seviye), sekmeler ve plan şeridi."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from pera.core import helptext, motion, navmap
from pera.core.settings import DEFAULTS, Settings
from pera.core.session import plan_session


class NavMapTests(unittest.TestCase):
    def test_every_entry_points_to_a_real_page_and_tab(self):
        for e in navmap.ENTRIES:
            self.assertTrue(navmap.valid(e), f"geçersiz giriş: {e.title} -> {e.page}/{e.tab}")

    def test_titles_are_unique(self):
        titles = [e.title for e in navmap.ENTRIES]
        self.assertEqual(len(titles), len(set(titles)))

    def test_every_tab_has_at_least_one_entry(self):
        covered = {(e.page, e.tab) for e in navmap.ENTRIES}
        for page, tabs in navmap.PAGE_TABS.items():
            for tab in tabs:
                self.assertIn((page, tab), covered, f"{page} › {tab} aramada bulunamıyor")

    def test_search_ignores_turkish_characters_and_case(self):
        for query in ("gözcü", "GÖZCÜ", "gozcu", "Gozcu"):
            hits = navmap.search(query)
            self.assertTrue(hits and hits[0].title == "Gözcü", query)
        self.assertEqual(navmap.fold("İSTANBUL Işık"), "istanbul isik")

    def test_search_finds_key_features_where_the_user_expects_them(self):
        expect = {"hareket molası": ("focus", "Hareket molası"), "uyarı sesi": ("focus", "Hareket molası"),
                  "disiplin": ("night", "Plan ve kilit"), "tema": ("settings", "Görünüm ve hareket"),
                  "gizlilik": ("settings", "Takip ve gizlilik"), "kaldır": ("settings", "Sistem ve bakım"),
                  "nefes": ("focus", "Ayarlar"), "hata raporu": ("health", None), "masa": ("mascot", None),
                  "sınav": ("daily", None), "yatma saati": ("night", "Plan ve kilit")}
        for query, (page, tab) in expect.items():
            hits = navmap.search(query)
            self.assertTrue(hits, query)
            self.assertEqual((hits[0].page, hits[0].tab), (page, tab), query)

    def test_search_edge_cases(self):
        self.assertEqual(navmap.search(""), [])
        self.assertEqual(navmap.search("   "), [])
        self.assertEqual(navmap.search("zzzzqqq"), [])
        self.assertLessEqual(len(navmap.search("a", limit=3)), 3)
        self.assertEqual(navmap.search("hareket seviyesi")[0].page, "settings")        # çok sözcük: hepsi eşleşmeli

    def test_where_text(self):
        e = navmap.search("gözcü")[0]
        self.assertEqual(e.where, "Gece › Plan ve kilit")
        self.assertEqual(navmap.Entry("x", "daily", None).where, "Plan")


class HelpTextTests(unittest.TestCase):
    def test_every_help_is_three_short_parts(self):
        for key, parts in helptext.HELP.items():
            self.assertEqual(len(parts), 3, key)
            for part in parts:
                self.assertTrue(part.strip(), key)
            self.assertLessEqual(len(" ".join(parts)), helptext.MAX_CHARS, f"{key} çok uzun")

    def test_title_mapping_points_to_existing_help(self):
        for title, key in helptext.TITLE_INFO.items():
            self.assertIn(key, helptext.HELP, title)

    def test_no_medical_claims_or_blame(self):
        banned = ("tedavi", "hastalık", "kanıtlanmış", "yaptın", "yürüdün", "suç")
        for key in helptext.HELP:
            text = helptext.text(key).lower()
            for word in banned:
                self.assertNotIn(word, text, f"{key}: {word}")

    def test_text_layout(self):
        text = helptext.text("move_warn")
        self.assertIn("Ne zaman:", text)
        self.assertIn("Neye dokunmaz:", text)


class MotionTests(unittest.TestCase):
    def test_levels_roundtrip(self):
        for name in motion.LEVELS:
            self.assertEqual(motion.level(motion.settings_for(name)), name)
        self.assertEqual(motion.level({}), "full")
        self.assertEqual(motion.level({"reduce_motion": True}), "calm")               # eski ayar dosyası: Sakin'e eşlenir
        self.assertEqual(motion.level({"reduce_motion": True, "transitions": False}), "off")

    def test_durations_follow_level(self):
        self.assertEqual(motion.duration_ms(200, {"reduce_motion": False, "transitions": True}), 200)
        self.assertEqual(motion.duration_ms(200, {"reduce_motion": True, "transitions": True}), 100)
        self.assertEqual(motion.duration_ms(200, {"reduce_motion": True, "transitions": False}), 0)

    def test_presets_are_premium_low_overshoot(self):
        self.assertLessEqual(motion.overshoot_ratio(motion.CALM), 0.001)
        self.assertLessEqual(motion.overshoot_ratio(motion.NORMAL), 0.01)
        self.assertLessEqual(motion.overshoot_ratio(motion.LIVELY), 0.03)
        for preset in (motion.CALM, motion.NORMAL, motion.LIVELY):
            self.assertLess(motion.settle_time(preset), 1.0, preset.name)

    def test_spring_converges_and_is_deterministic(self):
        def run():
            s = motion.Spring(0.0, motion.NORMAL)
            s.set_target(100.0)
            return [round(s.step(1 / 60), 6) for _ in range(120)]
        a, b = run(), run()
        self.assertEqual(a, b)
        self.assertAlmostEqual(a[-1], 100.0, places=2)
        self.assertTrue(all(x2 >= x1 - 1e-9 or x2 > 99 for x1, x2 in zip(a, a[1:])))      # hedefe monoton yaklaşır

    def test_spring_snap_for_reduced_motion(self):
        s = motion.Spring(0.0)
        s.set_target(50.0)
        s.step(1 / 60)
        s.snap()
        self.assertEqual((s.value, s.velocity), (50.0, 0.0))
        self.assertTrue(s.settled)

    def test_long_pause_does_not_explode(self):
        s = motion.Spring(0.0, motion.LIVELY)
        s.set_target(1.0)
        for _ in range(5):
            self.assertLess(abs(s.step(5.0)), 2.0)

    def test_easing_endpoints_and_clamp(self):
        for fn in (motion.ease_out_cubic, motion.ease_in_out_cubic):
            self.assertEqual(fn(0.0), 0.0)
            self.assertEqual(fn(1.0), 1.0)
            self.assertEqual(fn(-3), 0.0)
            self.assertEqual(fn(9), 1.0)
        self.assertGreater(motion.ease_out_cubic(0.5), 0.5)


class UiSettingsTests(unittest.TestCase):
    def test_defaults(self):
        self.assertEqual(DEFAULTS["ui"], {"reduce_motion": False, "transitions": True, "os_motion_checked": False})

    def test_old_settings_file_keeps_reduce_motion(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "settings.json"
            path.write_text(json.dumps({"ui": {"reduce_motion": True}}), encoding="utf-8")
            s, _ = Settings.load(path)
            self.assertIs(s.get("ui", "reduce_motion"), True)
            self.assertIs(s.get("ui", "transitions"), True)
            self.assertEqual(motion.level(s.get("ui")), "calm")


_SCRIPT = r"""
import json
from PySide6.QtWidgets import QApplication, QLabel
app = QApplication([])
from pera.core import navmap
from pera.core.session import plan_session
from pera.core.settings import DEFAULTS
from pera.ui import widgets
from pera.ui.pages import focus, night, settings_page

out = {}
out["tabs_match"] = (focus.TABS == navmap.PAGE_TABS["focus"] and night.TABS == navmap.PAGE_TABS["night"]
                     and settings_page.TABS == navmap.PAGE_TABS["settings"])
host = widgets.TabHost(["A", "B", "C"])
host.panel(0).add(QLabel("a")); host.panel(1).add(QLabel("b"))
host.show(); app.processEvents()
out["first_visible"] = [host.panel(i).isVisible() for i in range(3)]
changed = []
host.changed.connect(changed.append)
out["select_name"] = host.select_name("B"); app.processEvents()
out["second_visible"] = [host.panel(i).isVisible() for i in range(3)]
out["unknown_name"] = host.select_name("Z")
out["changed"] = changed
strip = widgets.PlanStrip()
strip.set_plan(plan_session(90, DEFAULTS["focus"]))
out["segments"] = strip.segments()
strip.set_plan(plan_session(25, DEFAULTS["focus"]))
out["segments25"] = strip.segments()
btn = widgets.InfoButton("move_warn")
out["info_tooltip"] = btn.toolTip()
btn.show_info(); app.processEvents()
out["popup_visible"] = btn._popup is not None and btn._popup.isVisible()
btn._popup.close()
row = widgets.setting_row("Gözcü", "x", QLabel("c"))
out["auto_info"] = len(row.findChildren(widgets.InfoButton))
row2 = widgets.setting_row("Blok süresi", "x", QLabel("c"), info=None)
out["auto_info_blok"] = len(row2.findChildren(widgets.InfoButton))
row3 = widgets.setting_row("Başka bir ayar", "x", QLabel("c"))
out["no_info"] = len(row3.findChildren(widgets.InfoButton))
import time
from pera.ui.window import Sidebar
sb = Sidebar()
ui = {"reduce_motion": False, "transitions": True}
sb.motion_fn = lambda: ui
sb.resize(212, 700)
sb.show(); app.processEvents()
sb.select("overview"); app.processEvents()
y0 = sb.indicator.y()
sb.select("night"); app.processEvents()
target = sb.buttons["night"].geometry().top() + 8
out["ind_start"] = [y0, sb.buttons["overview"].geometry().top() + 8]
out["ind_animating"] = sb._timer.isActive()
deadline = time.monotonic() + 3
while sb._timer.isActive() and time.monotonic() < deadline:
    app.processEvents(); time.sleep(0.01)
out["ind_end"] = [sb.indicator.y(), target]
ui.update({"reduce_motion": True, "transitions": False})
sb.select("usage"); app.processEvents()
out["ind_instant"] = [sb.indicator.y(), sb.buttons["usage"].geometry().top() + 8, sb._timer.isActive()]
print("RESULT " + json.dumps(out))
"""


class QtWidgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, PERA_DATA_DIR=tmp, QT_QPA_PLATFORM="offscreen", PERA_BLOCK_OS_SHUTDOWN="1")
            done = subprocess.run([sys.executable, "-c", _SCRIPT], env=env, capture_output=True, text=True, timeout=120,
                                  cwd=str(Path(__file__).resolve().parent.parent))
        assert done.returncode == 0, done.stderr[-2000:]
        line = [ln for ln in done.stdout.splitlines() if ln.startswith("RESULT ")][-1]
        cls.r = json.loads(line[len("RESULT "):])

    def test_page_tabs_come_from_the_single_map(self):
        self.assertTrue(self.r["tabs_match"])

    def test_tab_host_shows_only_the_selected_panel(self):
        self.assertEqual(self.r["first_visible"], [True, False, False])
        self.assertEqual(self.r["second_visible"], [False, True, False])
        self.assertTrue(self.r["select_name"])
        self.assertFalse(self.r["unknown_name"])
        self.assertEqual(self.r["changed"], [1])

    def test_plan_strip_segments(self):
        self.assertEqual(self.r["segments"], [["block", 30], ["move", 5], ["block", 30], ["move", 5], ["block", 30], ["final", 15]])
        self.assertEqual(self.r["segments25"], [["block", 25], ["final", 5]])

    def test_info_button_opens_a_popup_and_has_tooltip(self):
        self.assertTrue(self.r["popup_visible"])
        self.assertIn("5 ve 1 dakika", self.r["info_tooltip"])

    def test_sidebar_indicator_slides_with_spring_and_snaps_when_motion_is_off(self):
        self.assertEqual(self.r["ind_start"][0], self.r["ind_start"][1])
        self.assertTrue(self.r["ind_animating"])
        self.assertEqual(self.r["ind_end"][0], self.r["ind_end"][1])
        self.assertEqual(self.r["ind_instant"][0], self.r["ind_instant"][1])
        self.assertFalse(self.r["ind_instant"][2])

    def test_setting_row_adds_info_by_title(self):
        self.assertEqual(self.r["auto_info"], 1)
        self.assertEqual(self.r["auto_info_blok"], 1)
        self.assertEqual(self.r["no_info"], 0)


class PlanFixtureTests(unittest.TestCase):
    def test_plan_for_strip_matches_spec(self):
        self.assertEqual(plan_session(90, DEFAULTS["focus"]).blocks, (30, 30, 30))


if __name__ == "__main__":
    unittest.main()
