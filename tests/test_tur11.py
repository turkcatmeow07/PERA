"""Tur 11 (4.25.0): yakala kutusu mantığı, kısayollar, köşe "Dağıldım", bildirim yerleşimi, Pear'ın köşe yüzeyine çıkması."""
from __future__ import annotations

import datetime as dt
import unittest

from pera.core import capture
from pera.core import corner as geo
from pera.hotkey_registry import ID_CAPTURE, ID_CORNER, ID_FOCUS, HotkeyRegistry, default_hotkeys
from pera.core.store import Store
from pera.mascot.body import PetBody
from pera.mascot.rails import Rail


class CaptureLogicTests(unittest.TestCase):
    def test_clean_limits(self):
        self.assertEqual(capture.clean("  a   b ", "park"), "a b")
        self.assertEqual(len(capture.clean("x" * 200, "park")), 90)
        self.assertEqual(len(capture.clean("x" * 200, "purpose")), 80)

    def test_can_save_rules(self):
        self.assertFalse(capture.can_save("", "park", False)[0])
        self.assertTrue(capture.can_save("not", "park", False)[0])
        ok, why = capture.can_save("hedef", "purpose", False)
        self.assertFalse(ok)
        self.assertIn("odak sürerken", why)
        self.assertTrue(capture.can_save("hedef", "purpose", True)[0])
        self.assertFalse(capture.can_save("x", "bilinmeyen", True)[0])

    def test_store_purpose_update(self):
        with Store(":memory:") as st:
            sid = st.focus_start("focus", 1500, 100, purpose="eski")
            st.focus_set_purpose(sid, "  yeni   hedef ")
            self.assertEqual(st.focus_running()["purpose"], "yeni hedef")
            st.focus_set_purpose(sid, "")
            self.assertEqual(st.focus_running()["purpose"], "")


class HotkeyTests(unittest.TestCase):
    class Api:
        def __init__(self, busy=()):
            self.busy, self.reg = set(busy), []
        def register(self, ident, mods, vk):
            if ident in self.busy:
                return False
            self.reg.append(ident); return True
        def unregister(self, ident):
            return True

    def test_three_hotkeys_and_conflict_report(self):
        calls = []
        reg = default_hotkeys(lambda: calls.append("p"), lambda: calls.append("n"), lambda: calls.append("k"))
        reg.api = self.Api(busy={ID_CAPTURE})
        reg.register_all()
        self.assertEqual(reg.status(), {"P": True, "N": False, "K": True})        # Sağlık sayfası "N ✖" gösterir
        reg.handle(ID_FOCUS); reg.handle(ID_CORNER); reg.handle(ID_CAPTURE)
        self.assertEqual(calls, ["p", "k"])                                         # çakışan kısayol çalışmaz

    def test_only_focus_when_others_not_given(self):
        self.assertEqual(list(default_hotkeys(lambda: None).status()), ["P"])


class ToastPlacementTests(unittest.TestCase):
    AREA = (0, 0, 1920, 1040)

    def test_bottom_right_corner_card_goes_above_widget(self):
        widget = (1616, 904, 1904, 1020)
        (rect,) = geo.toast_stack(widget, [(372, 120)], self.AREA, "br")
        self.assertEqual(rect[2], 1904)
        self.assertLessEqual(rect[3], widget[1])                                    # widget'ın üstünde, binmez

    def test_card_avoids_pear_rect(self):
        widget = (1616, 904, 1904, 1020)
        pear = (1700, 700, 1840, 880)
        (rect,) = geo.toast_stack(widget, [(372, 120)], self.AREA, "br", reserve=pear)
        self.assertTrue(rect[3] <= pear[1] or rect[1] >= pear[3] or rect[2] <= pear[0] or rect[0] >= pear[2])

    def test_top_corner_goes_below(self):
        widget = (16, 16, 304, 132)
        (rect,) = geo.toast_stack(widget, [(372, 100)], self.AREA, "tl")
        self.assertGreaterEqual(rect[1], widget[3])


class PearCornerSurfaceTests(unittest.TestCase):
    BOUNDS = (0, 0, 1920, 1040)

    def make(self):
        body = PetBody(132, self.BOUNDS)
        floor = Rail(0, 1920, 1000, "floor")
        body.set_rails([floor])
        body.place_on(floor, 400)
        return body, floor

    def run_body(self, body, seconds=40.0):
        for _ in range(int(seconds / 0.05)):
            body.update(0.05, wander=False, speed=1.0)

    def test_goes_to_surface_and_lands_on_it(self):
        body, _floor = self.make()
        surface = geo.pear_surface((1600, 880, 1888, 996))
        body.set_extra_rails([surface])
        body.goto_surface(surface, (surface.left + surface.right) // 2)
        self.run_body(body)
        self.assertIsNotNone(body.rail)
        self.assertEqual(body.rail.source, "corner")
        self.assertEqual(body.foot, float(surface.y))
        self.assertTrue(surface.left <= body.cx <= surface.right)
        self.assertIsNone(body.goto)

    def test_small_widget_shift_keeps_pear_on_it(self):
        body, _ = self.make()
        s1 = geo.pear_surface((1600, 880, 1888, 996))
        body.set_extra_rails([s1]); body.goto_surface(s1, 1744); self.run_body(body)
        s2 = geo.pear_surface((1604, 884, 1892, 1000))                              # ≤ 12 px: stay
        body.set_extra_rails([s2])
        self.assertEqual(body.rail.source, "corner")
        self.assertEqual(body.foot, float(s2.y))

    def test_large_shift_slides_with_widget(self):
        body, _ = self.make()
        s1 = geo.pear_surface((1600, 880, 1888, 996))
        body.set_extra_rails([s1]); body.goto_surface(s1, 1744); self.run_body(body)
        cx0 = body.cx
        s2 = geo.pear_surface((1300, 880, 1588, 996))                               # sürüklendi: birlikte taşınır
        body.set_extra_rails([s2])
        self.assertEqual(body.rail.source, "corner")
        self.assertAlmostEqual(body.cx - cx0, -300, delta=60)

    def test_surface_gone_means_natural_fall_to_floor(self):
        body, floor = self.make()
        s1 = geo.pear_surface((1600, 880, 1888, 996))
        body.set_extra_rails([s1]); body.goto_surface(s1, 1744); self.run_body(body)
        body.set_extra_rails([])                                                    # odak bitti
        self.assertEqual(body.state, "fall")
        self.run_body(body, 6.0)
        self.assertEqual(body.rail.y, floor.y)

    def test_goto_does_not_enable_random_wandering(self):
        body, floor = self.make()
        self.run_body(body, 30.0)                                                    # wander=False: yerinde kalır
        self.assertEqual(body.cx, 400)

    def test_goto_without_surface_is_cancelled(self):
        body, _ = self.make()
        s1 = geo.pear_surface((1600, 880, 1888, 996))
        body.set_extra_rails([s1]); body.goto_surface(s1, 1744)
        body.set_extra_rails([])
        self.assertIsNone(body.goto)


if __name__ == "__main__":
    unittest.main()
