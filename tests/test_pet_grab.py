"""Tur 9 (T9.2): Pear tutma uyumu: imleç ofseti (sıçrama yok), sap/gövde bölgesi, sürükleme animasyonu, bırakma sonucu."""
from __future__ import annotations

import unittest

from pera.mascot.body import FOOT_RATIO, PetBody
from pera.mascot.grab import HOLD_BODY, HOLD_SAP, SAP_RECT, drag_hint, grab_kind
from pera.mascot.rails import Rail

SIZE = 132
BOUNDS = (0, 0, 1920, 1080)


def placed_body(cx=900.0, rail_y=600) -> PetBody:
    b = PetBody(SIZE, BOUNDS)
    b.set_rails([Rail(0, 1920, rail_y, "floor")])
    b.place_on(b.rails[0], cx)
    return b


def sprite_to_screen(b: PetBody, sx: float, sy: float) -> tuple[float, float]:
    """96'lık sprite koordinatındaki noktanın ekran konumu."""
    return b.cx - b.size / 2 + sx / 96 * b.size, b.top + sy / 96 * b.size


class RegionTests(unittest.TestCase):
    def test_leaf_and_stem_are_sap(self):
        for p in ((52, 30), (46, 45), (55, 25), (40, 22)):
            self.assertEqual(grab_kind(*p), "sap", p)

    def test_body_feet_and_edges_are_body(self):
        for p in ((48, 65), (30, 70), (48, 85), (20, 60), (48, 55), (70, 30), (30, 15)):
            self.assertEqual(grab_kind(*p), "body", p)

    def test_hold_points_match_manifest(self):
        import json
        from pathlib import Path
        m = json.loads((Path(__file__).resolve().parents[1] / "assets/pear/sprites/manifest.json").read_text(encoding="utf-8"))["anims"]
        self.assertEqual(list(HOLD_SAP), m["dragged"]["hold"][:1] + [m["dragged"]["hold"][1]])
        self.assertEqual(list(HOLD_BODY), m["held_body"]["hold"])
        self.assertTrue(SAP_RECT[0] < HOLD_SAP[0] < SAP_RECT[2] and SAP_RECT[1] < HOLD_SAP[1] < SAP_RECT[3])


class OffsetTests(unittest.TestCase):
    def test_no_jump_on_press_cursor_stays_on_grabbed_point(self):
        b = placed_body()
        before = (b.frame().x, b.frame().y)
        px, py = sprite_to_screen(b, 48, 65)                      # gövdenin ortası
        b.begin_drag(px, py, 0.0)
        b.drag_to(px, py, 0.01)                                    # fare kıpırdamadı
        after = (b.frame().x, b.frame().y)
        self.assertLessEqual(abs(after[0] - before[0]), 1)
        self.assertLessEqual(abs(after[1] - before[1]), 1)

    def test_cursor_keeps_same_point_while_dragging(self):
        b = placed_body()
        px, py = sprite_to_screen(b, 30, 70)                       # gövdenin sol yanı
        b.begin_drag(px, py, 0.0)
        for i, (dx, dy) in enumerate(((50, -20), (120, -80), (200, 10)), start=1):
            b.drag_to(px + dx, py + dy, i * 0.02)
            sx, sy = sprite_to_screen(b, 30, 70)
            self.assertAlmostEqual(sx, px + dx, delta=1.0)
            self.assertAlmostEqual(sy, py + dy, delta=1.0)

    def test_sap_grab_also_has_no_jump(self):
        b = placed_body()
        before = (b.frame().x, b.frame().y)
        px, py = sprite_to_screen(b, 52, 30)
        b.begin_drag(px, py, 0.0)
        b.drag_to(px, py, 0.01)
        self.assertLessEqual(abs(b.frame().x - before[0]) + abs(b.frame().y - before[1]), 2)
        self.assertEqual(b.grab_kind, "sap")

    def test_press_outside_window_is_clamped(self):
        b = placed_body()
        b.begin_drag(b.cx - 5000, b.top - 5000, 0.0)
        self.assertEqual(b._grab_off, (0.0, 0.0))
        b.drag_to(100, 100, 0.1)
        self.assertGreaterEqual(b.cx, SIZE / 2)                    # x sanal ekran dışına taşmaz

    def test_x_never_leaves_screen(self):
        b = placed_body()
        px, py = sprite_to_screen(b, 48, 65)
        b.begin_drag(px, py, 0.0)
        for x in (-500, 5000):
            b.drag_to(x, py, 0.1)
            self.assertTrue(BOUNDS[0] + SIZE / 2 <= b.cx <= BOUNDS[2] - SIZE / 2)


class HintTests(unittest.TestCase):
    def test_body_grab_uses_held_body_frames(self):
        b = placed_body()
        b.begin_drag(*sprite_to_screen(b, 48, 65), 0.0)
        self.assertEqual(b.grab_kind, "body")
        self.assertEqual(b.update(0.016, wander=False, speed=0).hint, "held_body")

    def test_sap_grab_keeps_dragged_frames(self):
        b = placed_body()
        b.begin_drag(*sprite_to_screen(b, 52, 30), 0.0)
        self.assertEqual(b.update(0.016, wander=False, speed=0).hint, "dragged")

    def test_horizontal_motion_picks_lean_frames_and_stops_when_still(self):
        b = placed_body()
        px, py = sprite_to_screen(b, 48, 65)
        b.begin_drag(px, py, 0.0)
        b.drag_to(px + 60, py, 0.1)
        b.drag_to(px + 120, py, 0.2)                               # ≈ 600 px/s sağa
        self.assertEqual(b.update(0.016, wander=False, speed=0).hint, "held_body_r")
        b.drag_to(px - 120, py, 0.5)
        b.drag_to(px - 240, py, 0.6)
        self.assertEqual(b.update(0.016, wander=False, speed=0).hint, "held_body_l")
        for _ in range(12):                                        # fare durdu: eğik kare bırakılır
            hint = b.update(0.02, wander=False, speed=0).hint
        self.assertEqual(hint, "held_body")

    def test_drag_hint_function_scales_with_size(self):
        self.assertEqual(drag_hint("sap", -200, 132), "dragged_l")
        self.assertEqual(drag_hint("sap", 200, 132), "dragged_r")
        self.assertEqual(drag_hint("sap", 100, 132), "dragged")
        self.assertEqual(drag_hint("body", 299, 264), "held_body")      # iki kat büyükte eşik de iki kat (300)
        self.assertEqual(drag_hint("body", 300, 264), "held_body_r")


class ReleaseTests(unittest.TestCase):
    def test_release_lands_when_feet_reach_a_surface_and_falls_otherwise(self):
        b = placed_body(rail_y=600)
        px, py = sprite_to_screen(b, 48, 65)
        b.begin_drag(px, py, 0.0)
        b.drag_to(px, py - 300, 0.2)
        b.drag_to(px, py - 300, 0.3)
        self.assertEqual(b.release(0.31), "throw")                    # havada bırakıldı
        b2 = placed_body(rail_y=600)
        px, py = sprite_to_screen(b2, 48, 65)
        b2.begin_drag(px, py, 0.0)
        b2.drag_to(px, py - 5, 0.2)                                    # ayaklar raya çok yakın
        b2.drag_to(px, py - 5, 0.3)
        self.assertEqual(b2.release(0.31), "land")
        self.assertEqual(int(b2.foot), 600)

    def test_gravity_after_release_still_lands_on_floor(self):
        b = placed_body(rail_y=1000)
        b.begin_drag(900, 100, 0.0)
        b.drag_to(900, 120, 0.1)
        b.release(0.2)
        for _ in range(300):
            b.update(1 / 30, wander=False, speed=0)
        self.assertEqual(b.state, "rest")


if __name__ == "__main__":
    unittest.main()
