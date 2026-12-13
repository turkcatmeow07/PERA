"""4.28.0: masada çalışan Pear'ın yüzen elleri kalktı (daktilo elleri), solma her animasyonda (K-46)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from PIL import Image

from pera.mascot import ritual

ROOT = Path(__file__).resolve().parent.parent
SPR = ROOT / "assets" / "pear" / "sprites"


class WorkingArmsTests(unittest.TestCase):
    def _outside_body(self, name: str) -> int:
        """Gövde siluetinin (tools/gen_work_still.py) dışında kalan piksel sayısı: eski yüzen eller."""
        sys.path.insert(0, str(ROOT / "tools"))
        try:
            import gen_work_still as g
        finally:
            sys.path.pop(0)
        strip = Image.open(SPR / f"{name}.png").convert("RGBA")
        px = strip.load()
        count = 0
        for f in range(strip.width // 96):
            for y in range(g.Y0, g.Y1 + 1):
                le = g.left_edge(y)
                for x in list(range(0, le)) + list(range(95 - le + 1, 96)):
                    count += px[f * 96 + x, y][3] > 0
        return count

    def test_no_floating_hands_in_work_strips(self):
        for name in ("working", "working_glasses"):
            self.assertEqual(self._outside_body(name), 0, name)

    def test_originals_kept_with_arms(self):
        for name in ("working", "working_glasses"):
            self.assertTrue((SPR.parent / "sprites_src" / f"{name}.png").is_file())

    def test_strip_geometry_unchanged(self):
        m = json.loads((SPR / "manifest.json").read_text(encoding="utf-8"))["anims"]
        for name in ("working", "working_glasses"):
            self.assertEqual(Image.open(SPR / f"{name}.png").size, (96 * m[name]["frames"], 96))

    def test_hands_prop_has_two_128px_frames(self):
        im = Image.open(ROOT / "assets" / "pear" / "props" / "hands_type.png")
        self.assertEqual(im.size, (256, 96))
        self.assertEqual(ritual.MULTI_FRAME["hands_type"], 2)


class TypingHandsSceneTests(unittest.TestCase):
    def _names(self, scene):
        return [l.name for l in scene.layers]

    def test_seated_scene_has_hands_in_front_of_desk(self):
        scene = ritual._seated(1.0)
        hands = [l for l in scene.layers if l.name == "hands_type"]
        self.assertEqual(len(hands), 1)
        desk = next(l for l in scene.layers if l.name == "desk_front")
        self.assertGreater(hands[0].z, desk.z)

    def test_hands_alternate_irregularly_and_stay_valid(self):
        frames = [ritual._hands(i * ritual.TYPE_STEP).frame for i in range(len(ritual.TYPE_PATTERN) * 2)]
        self.assertEqual(set(frames), {0, 1})
        self.assertNotEqual(frames[:6], [0, 1, 0, 1, 0, 1])                  # metronom değil
        self.assertEqual(frames[:len(ritual.TYPE_PATTERN)], frames[len(ritual.TYPE_PATTERN):])   # döngü tekrar eder
        self.assertEqual(ritual._hands(-5.0).frame, ritual.TYPE_PATTERN[0])

    def test_no_hands_while_reacting_or_standing(self):
        self.assertNotIn("hands_type", self._names(ritual._seated_react("impatient", 0.5)))
        self.assertNotIn("hands_type", self._names(ritual._leaving_short(0.5)))

    def test_regain_after_reaction_types_again(self):
        self.assertIn("hands_type", self._names(ritual._seated_regain(0.2)))


QT_SCRIPT = r'''
import json, sys
from PySide6.QtGui import QGuiApplication, QPixmap, QColor, QImage
app = QGuiApplication([])
from pera.ui.pet import SpriteBank, apply_wilt, WILT_OWN
out = {}
pix = QPixmap(8, 8); pix.fill(QColor(76, 175, 80, 255))
def px(p): c = QImage(p.toImage()).pixelColor(1, 1); return [c.red(), c.green(), c.blue(), c.alpha()]
out["base"] = px(pix)
out["l0"] = px(apply_wilt(pix, 0))
out["l1"], out["l2"], out["l3"] = (px(apply_wilt(pix, n)) for n in (1, 2, 3))
clear = QPixmap(8, 8); clear.fill(QColor(0, 0, 0, 0))
out["clear_alpha"] = px(apply_wilt(clear, 3))[3]
bank = SpriteBank()
bank.wilt = 2
a = bank.frames("walk", 132, False, 1.0)
b = bank.frames("wilt_2", 132, False, 1.0)
out["walk_key_wilt"] = ("walk", 132, False, 1.0, 2) in bank.cache
out["own_key_wilt"] = ("wilt_2", 132, False, 1.0, 0) in bank.cache
bank.wilt = 0
c = bank.frames("walk", 132, False, 1.0)
out["distinct_by_wilt"] = c is not a
out["walk_differs"] = [QImage(a[0].toImage()).pixel(60, 70) != QImage(c[0].toImage()).pixel(60, 70)]
out["own"] = list(WILT_OWN)
print(json.dumps(out))
'''


class WiltOverlayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONPATH=str(ROOT))
        res = subprocess.run([sys.executable, "-c", QT_SCRIPT], capture_output=True, text=True, cwd=str(ROOT), env=env, timeout=120)
        if res.returncode != 0:
            raise unittest.SkipTest("PySide6 yok ya da alt süreç başarısız: " + res.stderr[-300:])
        cls.r = json.loads(res.stdout.strip().splitlines()[-1])

    def test_level_zero_is_identity_and_levels_get_duller(self):
        r = self.r
        self.assertEqual(r["l0"], r["base"])
        greenness = [x[1] - x[0] for x in (r["base"], r["l1"], r["l2"], r["l3"])]      # yeşil − kırmızı: yeşillik giderek azalır
        self.assertEqual(greenness, sorted(greenness, reverse=True))
        self.assertEqual(len(set(greenness)), 4)
        self.assertTrue(all(x[3] == 255 for x in (r["l1"], r["l2"], r["l3"])))   # opaklık korunur

    def test_transparent_pixels_stay_transparent(self):
        self.assertEqual(self.r["clear_alpha"], 0)

    def test_overlay_applies_to_every_animation_except_own_wilt_art(self):
        r = self.r
        self.assertTrue(r["walk_key_wilt"])
        self.assertTrue(r["own_key_wilt"])                                   # wilt_2 kendi çizimi: ikinci kez soldurulmaz
        self.assertTrue(r["distinct_by_wilt"])
        self.assertEqual(sorted(r["own"]), ["recover_perk", "wilt_1", "wilt_2", "wilt_3"])


if __name__ == "__main__":
    unittest.main()
