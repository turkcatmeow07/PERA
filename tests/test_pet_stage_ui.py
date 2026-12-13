"""Pear masa sahnesi (gerçek PySide6, ekransız, alt süreçte): ritüel akışı, pencere boyutu, gövde senkronu, ayar kapatma, tıklayınca atla."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

_SCRIPT = r"""
import datetime as dt, json
from PySide6.QtWidgets import QApplication
app = QApplication([])
from pera.core.brain import Brain
from pera.core.settings import Settings
from pera.core.store import Store
from pera.activity.service import ActivityService
from pera.ui import pet as pm
from pera.mascot import ritual

clock = {"t": 1000.0}
pm.time.monotonic = lambda: clock["t"]
s, _ = Settings.load(None)
s.update("mascot", enabled=True)
st = Store(":memory:")
b = Brain(s, st, ActivityService(s, st), clock=lambda: dt.datetime(2026, 11, 6, 14, 0), trial=False)
ctx = {"focus": "idle", "hour": 14, "wake_hour": 7}
b.mascot_context = lambda *a, **k: dict(ctx)
W, H = 1000, 700
pm.desktop.monitor_work_areas = lambda: [(0, 0, W, H)]
w = pm.PetWindow(b, s)
w._setup()
w.areas = [(0, 0, W, H)]
widget = (W - 16 - 288, H - 16 - 116, W - 16, H - 16)
w.set_anchor_provider(lambda: (widget, "br"))
w.show()
from pera.mascot import ritual
ritual_canvas_to_screen = ritual.canvas_to_screen_x
out = {}

def run(sec, **c):
    ctx.update(c); w._ctx_t = -99
    end = clock["t"] + sec
    while clock["t"] < end:
        clock["t"] += 0.08; w._step()

raised = []
pm.desktop.set_window_topmost = lambda hwnd: raised.append(hwnd) or True      # Odak Köşesi sonradan açılınca Pear önüne alınır
w.body.cx = 200.0                                                             # Pear sahneden uzakta (solda) durur
w.body.foot = float(H)
run(0.5, focus="focus")
out["entering"] = w._stage.state
site0 = w._site
out["lead_covers_pear"] = site0.lead > 0 and site0.left <= 200 - 56 * site0.scale + 1
out["no_teleport"] = w._stage.last_pose.alpha == 1.0 and abs(ritual_canvas_to_screen(site0, w._stage.last_pose.x + 48) - 200) < 400
out["raised"] = len(raised) > 0
out["report_has_stage"] = "istenen=seated" in w.stage_report() and "durum=entering" in w.stage_report()
site = w._site
out["site_reaches_screen_edge"] = site.left + site.width == W and site.bleed          # giriş: pencere ekran kenarına kadar uzar
out["scene_left_of_widget"] = site.left + int(round(130 * 0 + 262 * site.scale)) <= widget[0]
out["window_size"] = [w.width(), w.height()]
out["has_mask"] = not w.mask().isEmpty()
run(14.5, focus="focus")
out["seated"] = w._stage.state
site_seated = w._site
out["seated_site_normal"] = (not site_seated.bleed) and site_seated.left + site_seated.width <= widget[0]
out["seated_y"] = w._stage.last_pose.y
out["anim_seated"] = w._stage.last_pose.anim
out["draw_layers"] = len(w._stage_draw)
body_x = w.body.cx
out["body_on_floor"] = w.body.foot == site.floor_y
# Odak Köşesi taşınırsa (K-39): sahne yalnızca engellenirse kayar
pos0 = w._scene_cur
orig_widget = widget
widget = (16, 16, 16 + 288, 16 + 116)                                          # üst sol köşe: sahneye değmez
run(1.0, focus="focus")
out["top_corner_no_move"] = w._scene_cur == pos0
widget = (500, H - 16 - 116, 500 + 288, H - 16)                                # alt bantta sahneye biner
run(0.12, focus="focus")
mid_pos = w._scene_cur
run(1.5, focus="focus")
target = 500 - 8 - int(round(ritual.CANVAS_W * w._site.scale))
out["slides_smoothly"] = target < mid_pos < pos0 and w._scene_cur == target       # anında zıplamaz, yalnızca sola kayar
widget = orig_widget                                                           # köşe uzaklaşınca sahne yerinde kalır
run(1.0, focus="focus")
out["stays_after_widget_leaves"] = w._scene_cur == target
# oturan Pear'a tıklama: rahatsız etme tepkisi (K-35)
click = lambda: w.mousePressEvent(type("E", (), {"button": lambda self: pm.Qt.MouseButton.LeftButton, "globalPosition": lambda self: None})())
click(); run(0.5, focus="focus")
out["bother1"] = w._stage.last_pose.anim
run(3.0, focus="focus")
out["bother_done"] = w._stage.last_pose.anim
run(0.3, focus="break", move=True, move_left_s=100, move_elapsed_s=5)
out["leaving_short"] = w._stage.state
run(3.0, focus="break", move=True, move_left_s=100, move_elapsed_s=8)
out["away"] = w._stage.state
run(3.0, focus="focus", move=False)
out["back_seated"] = w._stage.state
# tıklayınca atla: yeni oturumda geçiş sürerken
run(6.0, focus="idle")
out["after_exit"] = w._stage.state
out["size_after_exit"] = [w.width(), w.height()]
out["mask_cleared"] = w.mask().isEmpty()
out["body_state_after_exit"] = w.body.state
run(0.5, focus="focus")
out["entering2"] = w._stage.state
w.mousePressEvent(type("E", (), {"button": lambda self: pm.Qt.MouseButton.LeftButton, "globalPosition": lambda self: None})())
run(0.1, focus="focus")
out["skipped"] = w._stage.state
# ayar kapatılınca sahne hemen kalkar
s.update("pet", desk=False); w.apply_settings()
out["desk_off_state"] = w._stage.state
run(2.0, focus="focus")
out["desk_off_still_none"] = w._stage.state
# hareketi azalt: geçiş yok, hazır sahne
s.update("pet", desk=True); s.update("ui", reduce_motion=True)
run(0.5, focus="focus")
out["reduce_seated"] = w._stage.state
# odakta tepki kuyruğu bloklu
w._cue.clear(); w.cue("giggle"); out["cue_blocked_in_focus"] = len(w._cue) == 0
print("RESULT=" + json.dumps(out))
"""


class PetStageUiTests(unittest.TestCase):
    def test_stage_flow_with_real_qt(self):
        root = Path(__file__).resolve().parents[1]
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PERA_BLOCK_OS_SHUTDOWN="1", PYTHONPATH=str(root))
        proc = subprocess.run([sys.executable, "-c", _SCRIPT], capture_output=True, text=True, env=env, cwd=root, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
        line = next(l for l in proc.stdout.splitlines() if l.startswith("RESULT="))
        out = json.loads(line[len("RESULT="):])
        self.assertEqual(out["entering"], "entering")
        self.assertTrue(out["top_corner_no_move"])                    # üstteki köşe taşınsa da sahne yerinde
        self.assertTrue(out["slides_smoothly"])                       # değince yumuşakça sola kayar
        self.assertTrue(out["stays_after_widget_leaves"])
        self.assertTrue(out["lead_covers_pear"])                      # pencere uzaktaki Pear'ı da kapsar
        self.assertTrue(out["no_teleport"])                           # Pear bulunduğu yerden başlar, saydamlıkla belirmez
        self.assertTrue(out["raised"])                                # giriş sırasında Pear köşe penceresinin önüne alınır
        self.assertTrue(out["report_has_stage"])                      # Pear raporunda masa sahnesi tanısı
        self.assertTrue(out["site_reaches_screen_edge"])
        self.assertTrue(out["scene_left_of_widget"])
        self.assertGreater(out["window_size"][0], 300)               # sahne penceresi genişledi
        self.assertTrue(out["has_mask"])                              # şeffaf alanlar tıklamayı geçirir
        self.assertEqual(out["seated"], "seated")
        self.assertEqual(out["anim_seated"], "working_glasses")
        self.assertTrue(out["seated_site_normal"])                    # oturunca pencere normal sahne boyuna döner
        self.assertEqual(out["seated_y"], -10.0)                      # sandalyede yüksekte
        self.assertEqual(out["bother1"], "impatient")                 # K-35
        self.assertEqual(out["bother_done"], "working_glasses")
        self.assertGreaterEqual(out["draw_layers"], 4)                # sandalye, Pear, kitap, masa
        self.assertTrue(out["body_on_floor"])
        self.assertEqual(out["leaving_short"], "leaving_short")
        self.assertEqual(out["away"], "away")                         # hareket molasında masa kalır
        self.assertEqual(out["back_seated"], "seated")
        self.assertEqual(out["after_exit"], "none")                   # ritüelin tersi yalnızca oturum bitince
        self.assertEqual(out["size_after_exit"], [132, 132])
        self.assertTrue(out["mask_cleared"])
        self.assertEqual(out["body_state_after_exit"], "rest")
        self.assertEqual(out["entering2"], "entering")
        self.assertEqual(out["skipped"], "seated")                    # tıklayınca atlandı
        self.assertEqual(out["desk_off_state"], "none")
        self.assertEqual(out["desk_off_still_none"], "none")
        self.assertEqual(out["reduce_seated"], "seated")
        self.assertTrue(out["cue_blocked_in_focus"])                  # K-26


if __name__ == "__main__":
    unittest.main()
