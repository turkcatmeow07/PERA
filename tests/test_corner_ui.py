"""CornerWindow (gerçek PySide6, ekransız, alt süreçte): süre FocusManager'dan okunur, gizleme kuralları, sürükle-yapış, aklıma takılan silme."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_SCRIPT = r"""
import datetime as dt, json, random, sys
from PySide6.QtWidgets import QApplication
app = QApplication([])
from pera.core import corner as geo
from pera.core.brain import Brain
from pera.core.clock import to_epoch
from pera.core.settings import Settings
from pera.core.store import Store
from pera.activity.service import ActivityService
from pera.ui.corner import CornerWindow

now = dt.datetime(2026, 11, 6, 14, 0)
clock = {"t": now}
ctx = {"fullscreen": False, "quiet": False}
flags = {"night": False}
s, _ = Settings.load(None)
st = Store(":memory:")
b = Brain(s, st, ActivityService(s, st), clock=lambda: clock["t"], trial=False)
w = CornerWindow(b, s, st, lambda: clock["t"], context_fn=lambda: ctx, night_open_fn=lambda: flags["night"], rng=random.Random(1))
AREAS = [geo.Area("A", (0, 0, 1920, 1040), True), geo.Area("B", (1920, 0, 3840, 1080))]
w.areas = lambda: AREAS
out = {}
ts = to_epoch(now)

def step():
    w.refresh(); app.processEvents(); w.refresh()

step()
out["hidden_idle"] = not w.isVisible()
b.focus.start_focus(ts, minutes=25, purpose="x")
step()
out["visible_focus"] = w.isVisible()
out["text_start"] = w.view.time_text
clock["t"] = now + dt.timedelta(seconds=90)               # pencerenin kendi sayacı yok: süre yalnızca FocusManager + saatten gelir
step()
out["text_after_90s"] = w.view.time_text
out["geometry_br_quote"] = [w.x(), w.y(), w.x() + w.width(), w.y() + w.height()]      # odakta söz açık (varsayılan): pencere uzar, altı köşede kalır
out["quote_shown"] = w.view.focus_quote and w.soz is not None
s.update("corner", quotes_focus=False); w.apply_settings(); step()
out["geometry_br"] = [w.x(), w.y(), w.x() + w.width(), w.y() + w.height()]
s.update("corner", quotes_focus=True); w.apply_settings(); step()
ctx["fullscreen"] = True; step(); out["hidden_fullscreen"] = not w.isVisible()
ctx["fullscreen"] = False; step(); out["shown_again"] = w.isVisible()
flags["night"] = True; step(); out["hidden_night_card"] = not w.isVisible()
flags["night"] = False; step()
s.update("corner", enabled=False); w.apply_settings(); out["hidden_disabled"] = not w.isVisible()
s.update("corner", enabled=True); w.apply_settings()
# sürükle-yapış: widget'ı ikinci monitörün sol üstüne bırak
drops = []
w.moved_to.connect(lambda d: (drops.append(d), s.update("corner", **d)))
w.move(1990, 40)
w._drop()
out["drop"] = drops[-1]
step()
out["geometry_after_drop"] = [w.x(), w.y(), w.x() + w.width(), w.y() + w.height()]
# monitör kayboldu: kayıtlı monitör yok -> birincil monitör, ekran dışına taşmaz
AREAS[:] = [geo.Area("A", (0, 0, 1280, 720), True)]
w._rect_sig = None; step()
out["geometry_monitor_gone"] = [w.x(), w.y(), w.x() + w.width(), w.y() + w.height()]
# mola: aklıma takılanlar, tıkla-sil
AREAS[:] = [geo.Area("A", (0, 0, 1920, 1040), True)]
for t in ("bir", "iki", "üç", "dört"):
    st.parked_add(t, ts)
b.focus.stop(ts); b.focus.start_break(ts, minutes=5)
w._rect_sig = None; step()
out["break_layout"] = w.view.layout
out["break_parked_shown"] = len(w._parked)
out["break_height"] = w.height()
first = w._parked[0]["id"]
w._activate("park", first)
out["parked_after_click"] = [p["text"] for p in st.parked_list()]
# nefes/söz bu pencerede yalnızca molada
out["soz_in_break"] = w.soz is not None
# odak bitince tamamlandı
b.focus.stop(ts); done_ts = to_epoch(clock["t"]); b.focus.last_done = ("break_done", done_ts)
step()
out["done_phase"] = w.view.phase
clock["t"] = clock["t"] + dt.timedelta(seconds=9); step()
out["hidden_after_done"] = not w.isVisible()
# pencere bayrakları: odak çalmaz, her şeyin üstünde
from PySide6.QtCore import Qt
f = w.windowFlags()
out["flags"] = {"tool": bool(f & Qt.WindowType.Tool), "top": bool(f & Qt.WindowType.WindowStaysOnTopHint),
                "nofocus": bool(f & Qt.WindowType.WindowDoesNotAcceptFocus), "frameless": bool(f & Qt.WindowType.FramelessWindowHint)}
print("RESULT " + json.dumps(out))
"""


class CornerWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, PERA_DATA_DIR=tmp, QT_QPA_PLATFORM="offscreen", PERA_BLOCK_OS_SHUTDOWN="1")
            done = subprocess.run([sys.executable, "-c", _SCRIPT], env=env, capture_output=True, text=True, timeout=120,
                                  cwd=str(Path(__file__).resolve().parent.parent))
        assert done.returncode == 0, done.stderr[-2000:]
        line = [ln for ln in done.stdout.splitlines() if ln.startswith("RESULT ")][-1]
        cls.r = json.loads(line[len("RESULT "):])

    def test_hidden_when_idle_and_visible_in_focus(self):
        self.assertTrue(self.r["hidden_idle"])
        self.assertTrue(self.r["visible_focus"])

    def test_time_comes_from_focus_manager_not_own_counter(self):
        self.assertEqual(self.r["text_start"], "25:00")
        self.assertEqual(self.r["text_after_90s"], "23:30")

    def test_default_position_is_bottom_right_16px(self):
        self.assertEqual(self.r["geometry_br"], [1616, 908, 1904, 1024])

    def test_focus_quote_makes_window_taller_but_keeps_corner_anchor(self):
        self.assertTrue(self.r["quote_shown"])
        left, top, right, bottom = self.r["geometry_br_quote"]
        self.assertEqual((right, bottom), (1904, 1024))                      # alt-sağ köşeye 16 px
        self.assertGreater(bottom - top, 116)                                # normal boyut söz satırı için uzar

    def test_hide_rules(self):
        self.assertTrue(self.r["hidden_fullscreen"])
        self.assertTrue(self.r["shown_again"])
        self.assertTrue(self.r["hidden_night_card"])
        self.assertTrue(self.r["hidden_disabled"])

    def test_drag_snaps_to_nearest_corner_on_the_dropped_monitor(self):
        self.assertEqual(self.r["drop"], {"corner": "tl", "margin_x": 70, "margin_y": 40, "monitor": "B"})
        self.assertEqual(self.r["geometry_after_drop"][:2], [1990, 40])

    def test_missing_monitor_falls_back_to_primary_inside_work_area(self):
        g = self.r["geometry_monitor_gone"]
        self.assertTrue(g[0] >= 0 and g[1] >= 0 and g[2] <= 1280 and g[3] <= 720, g)

    def test_break_shows_parked_notes_limited_and_click_deletes(self):
        self.assertEqual(self.r["break_layout"], "break")
        self.assertEqual(self.r["break_parked_shown"], 3)
        self.assertGreater(self.r["break_height"], 150)
        self.assertEqual(self.r["parked_after_click"], ["iki", "üç", "dört"])
        self.assertTrue(self.r["soz_in_break"])

    def test_done_shows_then_hides(self):
        self.assertEqual(self.r["done_phase"], "done")
        self.assertTrue(self.r["hidden_after_done"])

    def test_window_flags_never_steal_focus(self):
        self.assertEqual(self.r["flags"], {"tool": True, "top": True, "nofocus": True, "frameless": True})


if __name__ == "__main__":
    unittest.main()
