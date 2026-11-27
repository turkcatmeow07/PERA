"""Mola tablosu, sınırlar ve elle yazım (K-03, T3.1). Saf mantık; Qt/Windows yok."""
from __future__ import annotations

import unittest

from pera.core import settings as st
from pera.core.focus import (DEFAULT_BREAK_PLAN, auto_break_minutes, auto_long_break_minutes, break_bounds,
                             break_minutes, break_plan)


def cfg(**kw) -> dict:
    d = st.normalize({})["focus"]
    d.update(kw)
    return st.normalize({"focus": d})["focus"]


class BreakTableTests(unittest.TestCase):
    def test_default_table(self):
        c = cfg()
        self.assertEqual([break_minutes(m, c) for m in (25, 45, 50, 60, 90)], [5, 15, 10, 15, 15])
        self.assertEqual({k: v for k, v in DEFAULT_BREAK_PLAN.items()}, {25: 5, 45: 15, 50: 10, 60: 15, 90: 15})

    def test_wrappers_use_table_without_cfg(self):
        self.assertEqual([auto_break_minutes(m) for m in (25, 45, 50, 60, 90)], [5, 15, 10, 15, 15])
        self.assertEqual([auto_long_break_minutes(m) for m in (25, 45, 60)], [15, 30, 30])

    def test_custom_focus_uses_formula_then_clamps(self):
        c = cfg()
        self.assertEqual(break_minutes(30, c), 10)          # formül: 30/4=7,5 -> 10
        self.assertEqual(break_minutes(15, c), 5)
        self.assertEqual(break_minutes(180, c), 15)         # formül 45 -> üst sınır 15
        self.assertEqual(break_minutes(5, c), 5)            # formül 0 -> alt sınır 5

    def test_bounds_clamp_table_values(self):
        c = cfg(break_min_lo=8, break_min_hi=12)
        self.assertEqual(break_minutes(25, c), 8)
        self.assertEqual(break_minutes(45, c), 12)
        self.assertEqual(break_minutes(50, c), 10)

    def test_manual_value_wins_and_is_clamped(self):
        self.assertEqual(break_minutes(25, cfg(break_manual_min=9)), 9)
        self.assertEqual(break_minutes(25, cfg(break_manual_min=40)), 15)      # üst sınıra sıkışır
        self.assertEqual(break_minutes(25, cfg(break_manual_min=2)), 5)        # alt sınıra sıkışır
        self.assertEqual(break_minutes(25, cfg(break_manual_min=0)), 5)        # 0 = otomatik

    def test_long_break_is_three_times_short_capped_at_thirty(self):
        c = cfg()
        self.assertEqual([break_minutes(m, c, long_break=True) for m in (25, 45, 50, 60)], [15, 30, 30, 30])
        c = cfg(break_min_lo=1, break_min_hi=4)
        self.assertEqual(break_minutes(45, c, long_break=True), 12)            # kısa 4 -> uzun 12
        c = cfg(break_manual_min=30, break_min_hi=60)
        self.assertEqual(break_minutes(25, c, long_break=True), 30)            # 3×30 -> tavan 30

    def test_formula_is_half_up_on_integers(self):
        c = cfg(break_min_lo=1, break_min_hi=60)
        self.assertEqual([break_minutes(m, c) for m in (10, 20, 30, 35, 40, 55, 70)], [5, 5, 10, 10, 10, 15, 20])


class BreakSettingsTests(unittest.TestCase):
    def test_defaults(self):
        c = st.normalize({})["focus"]
        self.assertEqual((c["break_min_lo"], c["break_min_hi"], c["break_manual_min"]), (5, 15, 0))
        self.assertEqual(c["break_plan"], {"25": 5, "45": 15, "50": 10, "60": 15, "90": 15})

    def test_old_settings_file_keeps_auto_preference(self):
        old = {"focus": {"focus_min": 45, "break_auto_len": False, "short_break_min": 7}}
        c = st.normalize(old)["focus"]
        self.assertFalse(c["break_auto_len"])
        self.assertEqual(c["short_break_min"], 7)
        self.assertEqual((c["break_min_lo"], c["break_min_hi"]), (5, 15))
        c = st.normalize({"focus": {"break_auto_len": True}})["focus"]
        self.assertTrue(c["break_auto_len"])

    def test_lo_greater_than_hi_raises_hi(self):
        c = st.normalize({"focus": {"break_min_lo": 20, "break_min_hi": 10}})["focus"]
        self.assertEqual((c["break_min_lo"], c["break_min_hi"]), (20, 20))
        self.assertEqual(break_bounds({"break_min_lo": 20, "break_min_hi": 10}), (20, 20))

    def test_absolute_limits_and_garbage(self):
        c = st.normalize({"focus": {"break_min_lo": 0, "break_min_hi": 999, "break_manual_min": 500}})["focus"]
        self.assertEqual((c["break_min_lo"], c["break_min_hi"], c["break_manual_min"]), (1, 60, 60))
        c = st.normalize({"focus": {"break_min_lo": "x", "break_min_hi": None, "break_manual_min": "?"}})["focus"]
        self.assertEqual((c["break_min_lo"], c["break_min_hi"], c["break_manual_min"]), (5, 15, 0))

    def test_plan_validation(self):
        c = st.normalize({"focus": {"break_plan": {"25": 7, "abc": 3, "45": 999, "2": 5, "60": True}}})["focus"]
        self.assertEqual(c["break_plan"], {"25": 7})
        self.assertEqual(st.normalize({"focus": {"break_plan": "x"}})["focus"]["break_plan"], DEFAULT_BREAK_PLAN_STR)
        self.assertEqual(st.normalize({"focus": {"break_plan": {}}})["focus"]["break_plan"], DEFAULT_BREAK_PLAN_STR)
        self.assertEqual(break_plan({"break_plan": {"25": 7}}), {25: 7})
        self.assertEqual(break_plan({"break_plan": 5}), DEFAULT_BREAK_PLAN)

    def test_settings_update_roundtrip(self):
        s, _ = st.Settings.load(None)
        s.update("focus", break_min_lo=8, break_min_hi=12, break_manual_min=40)
        c = s.get("focus")
        self.assertEqual((c["break_min_lo"], c["break_min_hi"], c["break_manual_min"]), (8, 12, 40))
        self.assertEqual(break_minutes(25, c), 12)           # elle 40 -> üst sınır 12


DEFAULT_BREAK_PLAN_STR = {"25": 5, "45": 15, "50": 10, "60": 15, "90": 15}


if __name__ == "__main__":
    unittest.main()
