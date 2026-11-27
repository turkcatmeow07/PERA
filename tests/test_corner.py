"""Odak Köşesi geometrisi (T5.1): köşe/mesafe modeli, taşmama, monitör/çözünürlük değişimi, bildirim dizilimi, Pear yüzeyi."""
from __future__ import annotations

import random
import unittest

from pera.core import corner as c
from pera.core.corner import Area
from pera.mascot.rails import Rail

AREA = (0, 0, 1920, 1040)                  # 1080p, görev çubuğu 40 px (altta)
SIZE = (288, 116)


def inside(r, a):
    return r[0] >= a[0] and r[1] >= a[1] and r[2] <= a[2] and r[3] <= a[3]


def overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


class AnchorTests(unittest.TestCase):
    def test_default_is_bottom_right_above_taskbar_with_16px(self):
        self.assertEqual(c.anchor_rect(AREA, SIZE, "br", (16, 16)), (1616, 908, 1904, 1024))

    def test_all_four_corners(self):
        self.assertEqual(c.anchor_rect(AREA, SIZE, "bl", (16, 16)), (16, 908, 304, 1024))
        self.assertEqual(c.anchor_rect(AREA, SIZE, "tr", (16, 16)), (1616, 16, 1904, 132))
        self.assertEqual(c.anchor_rect(AREA, SIZE, "tl", (16, 16)), (16, 16, 304, 132))

    def test_work_area_origin_is_respected(self):
        second = (1920, 0, 3840, 1080)                   # ikinci monitör, sağda
        self.assertEqual(c.anchor_rect(second, SIZE, "tl", (10, 20)), (1930, 20, 2218, 136))

    def test_unknown_corner_falls_back_to_default(self):
        self.assertEqual(c.anchor_rect(AREA, SIZE, "zz", (16, 16)), c.anchor_rect(AREA, SIZE, "br", (16, 16)))

    def test_margin_is_clamped_to_0_200(self):
        self.assertEqual(c.anchor_rect(AREA, SIZE, "br", (-50, 9999)), c.anchor_rect(AREA, SIZE, "br", (0, 200)))

    def test_corner_and_margin_roundtrip(self):
        for corner in c.CORNERS:
            for margin in ((0, 0), (16, 16), (40, 8), (200, 200)):
                rect = c.anchor_rect(AREA, SIZE, corner, margin)
                self.assertEqual(c.margin_from_rect(AREA, rect, corner), margin, (corner, margin))
                self.assertEqual(c.nearest_corner(AREA, rect), corner, (corner, margin))


class NearestAndSnapTests(unittest.TestCase):
    def test_nearest_corner_by_center(self):
        w, h = 288, 116
        self.assertEqual(c.nearest_corner(AREA, (100, 100, 100 + w, 100 + h)), "tl")
        self.assertEqual(c.nearest_corner(AREA, (1500, 100, 1500 + w, 100 + h)), "tr")
        self.assertEqual(c.nearest_corner(AREA, (100, 800, 100 + w, 800 + h)), "bl")
        self.assertEqual(c.nearest_corner(AREA, (1500, 800, 1500 + w, 800 + h)), "br")

    def test_margin_from_rect_negative_becomes_zero(self):
        self.assertEqual(c.margin_from_rect(AREA, (1700, 950, 2000, 1100), "br"), (0, 0))        # alanın dışına sarkıyor

    def test_snap_drop_picks_monitor_corner_and_margins(self):
        areas = [Area("A", (0, 0, 1920, 1040), True), Area("B", (1920, 0, 3840, 1080))]
        drop = c.snap_drop(areas, (2000, 40, 2288, 156))
        self.assertEqual(drop, {"corner": "tl", "margin_x": 80, "margin_y": 40, "monitor": "B"})
        again = c.resolve_rect(drop, areas, SIZE)
        self.assertEqual(again, (2000, 40, 2288, 156))                                            # bırakılan yerde kalır


class ChooseAreaTests(unittest.TestCase):
    A = Area("A", (0, 0, 1920, 1040), True)
    B = Area("B", (1920, 0, 3840, 1080))

    def test_registered_monitor_wins(self):
        self.assertEqual(c.choose_area([self.A, self.B], hint_monitor="B"), self.B)

    def test_missing_monitor_falls_back_to_primary(self):
        self.assertEqual(c.choose_area([self.A, self.B], hint_monitor="GONE"), self.A)
        self.assertEqual(c.choose_area([self.B, self.A]), self.A)

    def test_point_inside_or_nearest(self):
        self.assertEqual(c.choose_area([self.A, self.B], hint_point=(2500, 500)), self.B)
        self.assertEqual(c.choose_area([self.A, self.B], hint_point=(5000, 500)), self.B)         # dışarıda: en yakın
        self.assertEqual(c.choose_area([self.A, self.B], hint_point=(-300, 500)), self.A)

    def test_no_primary_uses_first_and_empty_uses_fallback(self):
        self.assertEqual(c.choose_area([Area("X", (0, 0, 10, 10))]).key, "X")
        self.assertEqual(c.choose_area([]).rect, c.FALLBACK_AREA)


class ClampTests(unittest.TestCase):
    def test_moves_inside_and_shrinks_if_larger(self):
        self.assertEqual(c.clamp_to_area((-50, -50, 238, 66), AREA), (0, 0, 288, 116))
        self.assertEqual(c.clamp_to_area((1800, 1000, 2088, 1116), AREA), (1632, 924, 1920, 1040))
        big = c.clamp_to_area((0, 0, 5000, 5000), AREA)
        self.assertTrue(inside(big, AREA))

    def test_never_outside_random_fuzz(self):
        rng = random.Random(7)
        for _ in range(500):
            area = (rng.randint(-500, 500), rng.randint(-500, 500), 0, 0)
            area = (area[0], area[1], area[0] + rng.randint(200, 3000), area[1] + rng.randint(120, 2000))
            rect = (rng.randint(-4000, 4000), rng.randint(-4000, 4000), 0, 0)
            rect = (rect[0], rect[1], rect[0] + rng.randint(1, 4000), rect[1] + rng.randint(1, 3000))
            self.assertTrue(inside(c.clamp_to_area(rect, area), area), (rect, area))


class ResolveTests(unittest.TestCase):
    CFG = {"corner": "br", "margin_x": 16, "margin_y": 16, "monitor": None}

    def test_resolution_change_regenerates_from_corner_and_margin(self):
        big = c.resolve_rect(self.CFG, [Area("A", (0, 0, 3840, 2120), True)], SIZE)
        small = c.resolve_rect(self.CFG, [Area("A", (0, 0, 1280, 680), True)], SIZE)
        self.assertEqual(big, (3536, 1988, 3824, 2104))
        self.assertEqual(small, (976, 548, 1264, 664))
        self.assertTrue(inside(small, (0, 0, 1280, 680)))

    def test_taskbar_change_moves_with_work_area(self):
        low = c.resolve_rect(self.CFG, [Area("A", (0, 0, 1920, 1040), True)], SIZE)
        high = c.resolve_rect(self.CFG, [Area("A", (0, 0, 1920, 960), True)], SIZE)               # görev çubuğu büyüdü
        self.assertEqual(low[3] - high[3], 80)
        top = c.resolve_rect(self.CFG, [Area("A", (0, 48, 1920, 1080), True)], SIZE)             # görev çubuğu üste alındı
        self.assertTrue(inside(top, (0, 48, 1920, 1080)))

    def test_scale_change_logical_area(self):
        area_125 = Area("A", (0, 0, 1536, 832), True)                                               # 1920×1040 @125%
        r = c.resolve_rect(self.CFG, [area_125], SIZE)
        self.assertEqual(r, (1232, 700, 1520, 816))
        self.assertTrue(inside(r, area_125.rect))

    def test_saved_monitor_gone_uses_primary_and_stays_inside(self):
        cfg = dict(self.CFG, monitor="B", corner="tl", margin_x=100, margin_y=50)
        primary = Area("A", (0, 0, 1280, 720), True)
        self.assertEqual(c.resolve_rect(cfg, [primary], SIZE), (100, 50, 388, 166))

    def test_tiny_area_still_contains_window(self):
        r = c.resolve_rect(self.CFG, [Area("A", (0, 0, 200, 100), True)], SIZE)
        self.assertTrue(inside(r, (0, 0, 200, 100)))

    def test_all_corners_all_margins_stay_inside_fuzz(self):
        rng = random.Random(3)
        for _ in range(400):
            w, h = rng.randint(800, 3840), rng.randint(500, 2160)
            area = Area("A", (rng.randint(0, 400), rng.randint(0, 200), 0, 0), True)
            area = Area("A", (area.rect[0], area.rect[1], area.rect[0] + w, area.rect[1] + h), True)
            cfg = {"corner": rng.choice(c.CORNERS), "margin_x": rng.randint(-10, 300), "margin_y": rng.randint(-10, 300), "monitor": None}
            size = (rng.randint(100, 400), rng.randint(40, 300))
            self.assertTrue(inside(c.resolve_rect(cfg, [area], size), area.rect), (cfg, area, size))

    def test_scale_conversion_roundtrip(self):
        rect = (1920, 1000, 2400, 1200)
        self.assertEqual(c.to_logical(rect, 1.25), (1536, 800, 1920, 960))
        self.assertEqual(c.to_physical(c.to_logical(rect, 1.25), 1.25), rect)
        self.assertEqual(c.to_logical(rect, 0), rect)                                              # bozuk ölçek yok sayılır


class ToastStackTests(unittest.TestCase):
    W = (1616, 908, 1904, 1024)                                                                    # varsayılan sağ alt pencere

    def test_bottom_corner_stacks_upward_without_overlap(self):
        for n in range(1, 6):
            rects = c.toast_stack(self.W, [(372, 90)] * n, AREA, "br")
            self.assertTrue(all(r is not None and inside(r, AREA) for r in rects), n)
            for i, a in enumerate(rects):
                self.assertLessEqual(a[3], self.W[1] - 8, "pencerenin üstünde olmalı")
                for b in rects[i + 1:]:
                    self.assertFalse(overlap(a, b), (n, a, b))

    def test_newest_card_is_nearest_to_widget(self):
        rects = c.toast_stack(self.W, [(372, 90), (372, 90), (372, 90)], AREA, "br")
        self.assertEqual(rects[2][3], self.W[1] - 8)                       # son (en yeni) pencereye bitişik (8 px boşluk)
        self.assertLess(rects[0][1], rects[1][1])                          # en eski en uzakta

    def test_top_corner_stacks_downward(self):
        w = (1616, 16, 1904, 132)
        rects = c.toast_stack(w, [(372, 80)] * 3, AREA, "tr")
        self.assertEqual(rects[2][1], 132 + 8)
        self.assertGreater(rects[0][1], rects[2][1])
        self.assertTrue(all(inside(r, AREA) for r in rects))

    def test_cards_align_to_the_widget_side(self):
        right = c.toast_stack(self.W, [(372, 90)], AREA, "br")[0]
        self.assertEqual(right[2], self.W[2])
        left = c.toast_stack((16, 908, 304, 1024), [(372, 90)], AREA, "bl")[0]
        self.assertEqual(left[0], 16)

    def test_pear_reserve_is_kept_free(self):
        pear = (1700, 800, 1796, 908)                                      # widget'ın üstünde duran Pear
        rects = c.toast_stack(self.W, [(372, 90)] * 2, AREA, "br", reserve=pear)
        for r in rects:
            self.assertFalse(overlap(r, pear), r)
            self.assertTrue(inside(r, AREA))

    def test_overflow_squeezes_then_drops_oldest_never_leaves_screen(self):
        small = (0, 0, 400, 400)
        w = (112, 284, 384, 384)
        rects = c.toast_stack(w, [(372, 120)] * 5, small, "br")
        self.assertTrue(all(r is None or inside(r, small) for r in rects))
        self.assertIsNotNone(rects[-1])                                    # en yeni hep gösterilir
        self.assertIsNone(rects[0])                                        # en eski kapanır
        shown = [r for r in rects if r]
        for i, a in enumerate(shown):
            for b in shown[i + 1:]:
                self.assertFalse(overlap(a, b))
        squeezed = [r for r in shown if c.height(r) < 120]
        self.assertTrue(all(c.height(r) >= c.MIN_CARD_HEIGHT for r in squeezed))

    def test_no_room_means_no_card(self):
        self.assertEqual(c.toast_stack((0, 30, 288, 146), [(372, 90)], (0, 0, 800, 150), "br"), [None])

    def test_empty_list_and_wide_card(self):
        self.assertEqual(c.toast_stack(self.W, [], AREA, "br"), [])
        wide = c.toast_stack((16, 908, 304, 1024), [(5000, 90)], AREA, "bl")[0]
        self.assertTrue(inside(wide, AREA))

    def test_stack_fuzz_inside_and_disjoint(self):
        rng = random.Random(11)
        for _ in range(300):
            area = (0, 0, rng.randint(600, 2560), rng.randint(400, 1440))
            corner = rng.choice(c.CORNERS)
            wr = c.anchor_rect(area, (288, 116), corner, (rng.randint(0, 100), rng.randint(0, 100)))
            sizes = [(rng.randint(200, 420), rng.randint(50, 160)) for _ in range(rng.randint(1, 6))]
            rects = c.toast_stack(wr, sizes, area, corner)
            shown = [r for r in rects if r]
            self.assertTrue(all(inside(r, area) for r in shown), (area, corner, sizes))
            for i, a in enumerate(shown):
                self.assertFalse(overlap(a, wr))
                for b in shown[i + 1:]:
                    self.assertFalse(overlap(a, b))


class PearSurfaceTests(unittest.TestCase):
    def test_surface_is_top_edge_marked_corner(self):
        rail = c.pear_surface((1616, 908, 1904, 1024))
        self.assertEqual(rail, Rail(1616, 1904, 908, "corner"))

    def test_follow_rules(self):
        base = Rail(1616, 1904, 908, "corner")
        self.assertEqual(c.surface_follow(base, Rail(1616, 1904, 908, "corner")), "stay")
        self.assertEqual(c.surface_follow(base, Rail(1616, 1904, 920, "corner")), "stay")          # 12 px
        self.assertEqual(c.surface_follow(base, Rail(1616, 1904, 921, "corner")), "slide")         # 13 px
        self.assertEqual(c.surface_follow(base, Rail(1728, 1904, 908, "corner")), "slide")         # mini'ye küçüldü
        self.assertEqual(c.surface_follow(base, None), "drop")                                     # yüzey kayboldu
        self.assertEqual(c.surface_follow(None, base), "stay")

    def test_follow_drops_when_unreasonable(self):
        base = Rail(1616, 1904, 908, "corner")
        self.assertEqual(c.surface_follow(base, Rail(5000, 5288, 908, "corner"), bounds=AREA), "drop")
        self.assertEqual(c.surface_follow(base, Rail(16, 304, 908, "corner"), bounds=AREA), "slide")


if __name__ == "__main__":
    unittest.main()
