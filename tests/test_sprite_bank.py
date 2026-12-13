"""Tur 9 (T9.3): SpriteBank (gerçek PySide6, ekransız, alt süreçte): tembel ölçekleme, bayt bütçeli önbellek, ısıtma, `frame_w`."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

_SCRIPT = r"""
import json
from PySide6.QtGui import QGuiApplication
app = QGuiApplication([])
from pera.ui.pet import SpriteBank, WARM_ANIMS
MB = 1024 * 1024
out = {}
bank = SpriteBank()
lazy = bank.frames("idle", 132, False, 1.0)
out["len"] = len(lazy)
first_only = lazy.nbytes
lazy[0]
out["one_frame_added"] = lazy.nbytes - first_only
before = lazy.nbytes
lazy[0]; lazy[0]
out["repeat_free"] = lazy.nbytes == before + 0 or lazy.nbytes == before
out["frame_size"] = [lazy[5].width(), lazy[5].height()]
out["same_object"] = bank.frames("idle", 132, False, 1.0) is lazy
out["mirrored_distinct"] = bank.frames("idle", 132, True, 1.0) is not lazy
# bayt bütçesi: küçük bütçede en eski atılır, kullanımdaki kalır
small = SpriteBank(budget_bytes=2 * MB)
for name in ("idle", "walk", "dragged", "held_body"):
    f = small.frames(name, 132, False, 1.0)
    for i in range(len(f)):
        f[i]
out["small_total_mb"] = small.total_bytes() / MB
out["small_len"] = len(small.cache)
out["small_has_latest"] = ("held_body", 132, False, 1.0, 0) in small.cache  # anahtarın son öğesi solma seviyesi (4.28.0)
out["small_evicted"] = small.stats["evict"]
# büyük bütçede hiçbir şey atılmaz
big = SpriteBank(budget_bytes=200 * MB)
for name in ("idle", "walk", "dragged", "held_body", "fall", "grab"):
    f = big.frames(name, 132, False, 1.0)
    for i in range(len(f)):
        f[i]
out["big_evicted"] = big.stats["evict"]
out["big_cached"] = len(big.cache)
# isabet sayacı
big.frames("idle", 132, False, 1.0)
out["hits"] = big.stats["hit"]
# ısıtma: şeritler çözülür, kareler ölçeklenmez
warm = SpriteBank()
for n in WARM_ANIMS:
    warm.warm(n, 132, 1.0)
out["warm_cached"] = len(warm.cache)
out["warm_scaled_frames"] = sum(len([x for x in v._frames if x is not None]) for v in warm.cache.values())
# oyun sahnesi: 128 px genişlikte kare
scene = warm.frames("play_hopscotch_scene", 132, False, 1.0)
out["scene_frames"] = len(scene)
out["scene_frame_size"] = [scene[0].width(), scene[0].height()]
# tüm animasyonlar yüklenebilir
bad = []
allb = SpriteBank(budget_bytes=16 * MB)
for name, meta in allb.manifest.items():
    f = allb.frames(name, 96, False, 1.0)
    if len(f) != meta["frames"] or f[len(f) - 1].isNull():
        bad.append(name)
out["bad"] = bad
out["count"] = len(allb.manifest)
print("RESULT " + json.dumps(out))
"""


class SpriteBankTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONPATH=str(root))
        proc = subprocess.run([sys.executable, "-c", _SCRIPT], cwd=root, env=env, capture_output=True, text=True, timeout=120)
        line = next((ln for ln in proc.stdout.splitlines() if ln.startswith("RESULT ")), None)
        if line is None:
            raise AssertionError("alt süreç başarısız:\n" + proc.stdout[-800:] + proc.stderr[-1500:])
        cls.r = json.loads(line[7:])

    def test_lazy_scaling_realizes_only_requested_frames(self):
        r = self.r
        self.assertEqual(r["len"], 96)
        self.assertEqual(r["frame_size"], [132, 132])
        self.assertTrue(0 < r["one_frame_added"] <= 132 * 132 * 4)             # tek kare eklendi, 96 değil
        self.assertTrue(r["repeat_free"])
        self.assertTrue(r["same_object"])
        self.assertTrue(r["mirrored_distinct"])

    def test_byte_budget_evicts_oldest_but_keeps_latest(self):
        r = self.r
        self.assertGreater(r["small_evicted"], 0)
        self.assertTrue(r["small_has_latest"])
        self.assertLess(r["small_len"], 4)
        self.assertEqual(r["big_evicted"], 0)                                   # bütçe yetiyorsa hiçbir animasyon atılmaz
        self.assertEqual(r["big_cached"], 6)
        self.assertGreaterEqual(r["hits"], 1)

    def test_warm_decodes_strips_without_scaling(self):
        self.assertEqual(self.r["warm_cached"], 7)
        self.assertEqual(self.r["warm_scaled_frames"], 0)

    def test_wide_scene_frames_use_frame_w(self):
        self.assertEqual(self.r["scene_frames"], 96)
        self.assertEqual(self.r["scene_frame_size"], [176, 132])                  # 128 px'lik kare yüksekliğe göre ölçeklenir: 128×132/96 = 176

    def test_every_manifest_animation_loads(self):
        self.assertEqual(self.r["bad"], [])
        self.assertEqual(self.r["count"], 119)


if __name__ == "__main__":
    unittest.main()
