"""Tur 6 (4.15.0): oturum modu (K-21), odakta söz (K-22), nefes düzeni (T6.2). Saf mantık + FocusManager + Brain akışı."""
from __future__ import annotations

import datetime as dt
import unittest

from pera.activity.service import Snapshot
from pera.core import cornerview as cv
from pera.core import garden
from pera.core import settings as st
from pera.core.brain import Brain
from pera.core.clock import day_bounds, to_epoch
from pera.core.focus import SESSION_META_KEY, FocusManager
from pera.core.messages import MessageBook
from pera.core.session import plan_session, preview_text
from pera.core.settings import Settings
from pera.core.store import Store

D = dt.datetime

# 08_OTURUM_MODU.md §3 test vektörleri: T -> (bloklar, hareket molası, son mola, duvar saati)
VECTORS = {
    15: ([15], 0, 5, 20), 25: ([25], 0, 5, 30), 30: ([30], 0, 10, 40), 31: ([16, 15], 2, 10, 43),
    40: ([20, 20], 2, 10, 52), 45: ([23, 22], 2, 15, 62), 50: ([25, 25], 5, 10, 65), 60: ([30, 30], 5, 15, 80),
    75: ([25, 25, 25], 5, 15, 100), 90: ([30, 30, 30], 5, 15, 115), 100: ([25] * 4, 5, 15, 130),
    120: ([30] * 4, 5, 15, 150), 150: ([30] * 5, 5, 15, 185), 180: ([30] * 6, 5, 15, 220), 240: ([30] * 8, 5, 15, 290),
}


def focus_cfg(**over) -> dict:
    cfg = st.normalize({})["focus"]
    cfg["auto_break"] = False
    cfg.update(over)
    return cfg


class PlanSessionTests(unittest.TestCase):
    def test_vectors_match_spec_table(self):
        cfg = focus_cfg()
        for total, (blocks, move, final, wall) in VECTORS.items():
            plan = plan_session(total, cfg)
            self.assertEqual((list(plan.blocks), plan.move_break_min, plan.final_break_min, plan.wall_min),
                             (blocks, move, final, wall), f"T={total}")
            self.assertEqual(plan.total_focus_min, total)

    def test_owner_example_90_is_30_5_30_5_30_then_15(self):
        plan = plan_session(90, focus_cfg())
        self.assertEqual((plan.blocks, plan.move_breaks, plan.move_break_min, plan.final_break_min), ((30, 30, 30), 2, 5, 15))

    def test_no_block_shorter_than_15_for_any_total(self):
        cfg = focus_cfg()
        for total in range(1, 241):
            plan = plan_session(total, cfg)
            self.assertEqual(sum(plan.blocks), total)
            if plan.split:
                self.assertGreaterEqual(min(plan.blocks), 15, f"T={total}")
                self.assertLessEqual(max(plan.blocks) - min(plan.blocks), 1)

    def test_switch_off_keeps_single_block_and_final_break(self):
        plan = plan_session(90, focus_cfg(move_break=False))
        self.assertEqual((plan.blocks, plan.move_break_min, plan.final_break_min), ((90,), 0, 15))

    def test_manual_move_length_and_block_setting(self):
        plan = plan_session(90, focus_cfg(move_break_min=3, move_block_min=45))
        self.assertEqual((plan.blocks, plan.move_break_min), ((45, 45), 3))
        self.assertEqual(plan_session(90, focus_cfg(move_block_min=15)).blocks, (15,) * 6)

    def test_light_limit_is_configurable(self):
        self.assertEqual(plan_session(60, focus_cfg(move_light_upto_min=60)).move_break_min, 2)
        self.assertEqual(plan_session(60, focus_cfg(move_light_upto_min=45)).move_break_min, 5)

    def test_garbage_config_falls_back(self):
        plan = plan_session(90, {"move_break": True, "move_block_min": "x", "move_break_min": None})
        self.assertEqual(plan.blocks, (30, 30, 30))

    def test_preview_text(self):
        self.assertIn("3 × 30 dk, 2 hareket molası (5 dk), sonda 15 dk mola", preview_text(plan_session(90, focus_cfg())))
        self.assertIn("tek parça", preview_text(plan_session(25, focus_cfg())))
        self.assertIn("16 + 15 dk", preview_text(plan_session(31, focus_cfg())))


class SessionSettingsTests(unittest.TestCase):
    def test_defaults_and_bounds(self):
        f = st.normalize({})["focus"]
        self.assertEqual((f["move_break"], f["move_block_min"], f["move_break_min"], f["move_light_upto_min"]), (True, 30, 0, 45))
        f = st.normalize({"focus": {"move_break": "x", "move_block_min": 5, "move_break_min": 99, "move_light_upto_min": 1}})["focus"]
        self.assertEqual((f["move_break"], f["move_block_min"], f["move_break_min"], f["move_light_upto_min"]), (True, 15, 10, 15))

    def test_old_settings_file_gets_defaults(self):
        old = {"focus": {"focus_min": 45, "auto_break": True}}
        f = st.normalize(old)["focus"]
        self.assertTrue(f["move_break"])
        self.assertEqual(f["focus_min"], 45)
        c = st.normalize({"corner": {"corner": "tl"}})["corner"]
        self.assertEqual((c["quotes_focus"], c["breath_pattern"]), (True, "4-6"))

    def test_breath_pattern_validation(self):
        self.assertEqual(st.normalize({"corner": {"breath_pattern": "4-7-8"}})["corner"]["breath_pattern"], "4-7-8")
        self.assertEqual(st.normalize({"corner": {"breath_pattern": "9-9"}})["corner"]["breath_pattern"], "4-6")


class FocusManagerSessionTests(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.close)
        self.cfg = focus_cfg()
        self.fm = FocusManager(self.store, lambda: self.cfg)

    def test_90_minute_flow_blocks_move_breaks_and_final(self):
        fm, t0 = self.fm, 10_000
        fm.start_focus(t0, minutes=90, purpose="Rapor")
        self.assertTrue(fm.in_session)
        self.assertEqual((fm.state.kind, fm.state.block_index, fm.state.block_total, fm.state.planned_s), ("focus", 0, 3, 1800))
        self.assertEqual(fm.last_focus_min, 90)
        self.assertIsNone(fm.tick(t0 + 1799))
        self.assertEqual(fm.tick(t0 + 1800), "block_done")                      # blok 1 bitti -> hareket molası, sayaç durur
        self.assertEqual((fm.state.kind, fm.state.move, fm.state.planned_s), ("break", True, 300))
        self.assertEqual(fm.last_done, ("block_done", t0 + 1800))
        self.assertEqual(fm.tick(t0 + 2100), "move_done")
        self.assertEqual((fm.state.kind, fm.state.block_index, fm.state.planned_s), ("focus", 1, 1800))
        self.assertEqual(fm.tick(t0 + 2100 + 1800), "block_done")
        self.assertEqual(fm.tick(t0 + 3900 + 300), "move_done")
        self.assertEqual(fm.state.block_index, 2)
        self.assertIsNone(fm.last_completed_session_id)                          # oturum bitmedi: yansıma kutusu yok
        self.assertEqual(fm.tick(t0 + 4200 + 1800), "focus_done")
        self.assertFalse(fm.running)
        self.assertFalse(fm.in_session)
        self.assertEqual(fm.completed_in_row, 1)                                  # tüm oturum tek odak turu
        self.assertIsNotNone(fm.last_completed_session_id)
        self.assertEqual(self.store.get_meta(SESSION_META_KEY), "")

    def test_rows_net_minutes_and_one_pear(self):
        fm, t0 = self.fm, to_epoch(D(2026, 11, 27, 10, 0))
        fm.start_focus(t0, minutes=90, purpose="Rapor")
        now = t0
        for _ in range(5):
            now += 1800 if fm.state.kind == "focus" else 300
            fm.tick(now)
        rows = self.store.focus_rows(t0 - 1, now + 1)
        self.assertEqual([r["kind"] for r in rows], ["focus_part", "break", "focus_part", "break", "focus"])
        self.assertEqual([r["status"] for r in rows], ["completed"] * 5)
        self.assertTrue(all(r["purpose"] == "Rapor" for r in rows if r["kind"] != "break"))
        self.assertEqual(garden.focus_minutes_for_day(self.store, D(2026, 11, 27).date()), 90)     # net çalışma, hareket molası dışında
        self.assertEqual(garden.pears_for_day(self.store, D(2026, 11, 27).date()), 1)              # bölünmüş oturum tek armut

    def test_stopped_midway_gives_minutes_but_no_pear(self):
        fm, t0 = self.fm, to_epoch(D(2026, 11, 27, 10, 0))
        fm.start_focus(t0, minutes=90)
        fm.tick(t0 + 1800)
        fm.tick(t0 + 2100)
        fm.stop(t0 + 2100 + 600)
        day = D(2026, 11, 27).date()
        self.assertEqual(garden.focus_minutes_for_day(self.store, day), 40)
        self.assertEqual(garden.pears_for_day(self.store, day), 0)
        self.assertFalse(fm.in_session)

    def test_short_focus_is_unchanged(self):
        fm, t0 = self.fm, 5_000
        fm.start_focus(t0, minutes=25)
        self.assertFalse(fm.in_session)
        self.assertEqual((fm.state.block_total, fm.state.planned_s), (1, 1500))
        self.assertEqual(fm.tick(t0 + 1500), "focus_done")
        self.assertEqual(self.store.get_meta(SESSION_META_KEY), None)

    def test_switch_off_is_single_block(self):
        self.cfg["move_break"] = False
        self.fm.start_focus(0, minutes=90)
        self.assertFalse(self.fm.in_session)
        self.assertEqual(self.fm.state.planned_s, 5400)

    def test_final_break_uses_total_not_block_minutes(self):
        self.cfg["auto_break"] = True
        fm, t0 = self.fm, 0
        fm.start_focus(t0, minutes=90)
        now = t0
        while fm.tick(now) != "focus_done":
            now += 60
        self.assertEqual((fm.state.kind, fm.state.planned_s, fm.state.move), ("break", 15 * 60, False))        # K-03: 90 -> 15

    def test_skip_move_break_starts_next_block(self):
        fm, t0 = self.fm, 0
        fm.start_focus(t0, minutes=90)
        self.assertFalse(fm.skip_move_break(t0 + 10))                              # blok sırasında atlanacak mola yok
        fm.tick(t0 + 1800)
        self.assertTrue(fm.skip_move_break(t0 + 1850))
        self.assertEqual((fm.state.kind, fm.state.block_index), ("focus", 1))
        self.assertEqual(fm.last_done, ("move_done", t0 + 1850))
        self.assertEqual(self.store.focus_rows(0, 10_000)[1]["status"], "stopped")

    def test_manual_break_or_new_focus_ends_session(self):
        fm = self.fm
        fm.start_focus(0, minutes=90)
        fm.start_break(100, minutes=5)
        self.assertFalse(fm.in_session)
        self.assertEqual(self.store.get_meta(SESSION_META_KEY), "")
        fm.start_focus(200, minutes=90)
        fm.start_focus(300, minutes=25)
        self.assertFalse(fm.in_session)

    def test_resume_continues_block_and_move_break(self):
        t0 = 100_000
        self.fm.start_focus(t0, minutes=90)
        self.fm.tick(t0 + 1800)                                                     # hareket molasında kapandı
        fm2 = FocusManager(self.store, lambda: self.cfg)
        self.assertEqual(fm2.resume(t0 + 1900), "break")
        self.assertTrue(fm2.in_session)
        self.assertEqual((fm2.state.move, fm2.state.block_index, fm2.state.block_total), (True, 0, 3))
        self.assertEqual(fm2.last_focus_min, 90)
        self.assertEqual(fm2.tick(t0 + 2100), "move_done")
        self.assertEqual(fm2.state.block_index, 1)

    def test_resume_after_expiry_ends_session_quietly(self):
        t0 = 100_000
        self.fm.start_focus(t0, minutes=90)
        fm2 = FocusManager(self.store, lambda: self.cfg)
        self.assertIsNone(fm2.resume(t0 + 5000))                                    # blok süresi dolmuş: kendiliğinden sürmez
        self.assertFalse(fm2.running)
        self.assertFalse(fm2.in_session)
        self.assertEqual(self.store.get_meta(SESSION_META_KEY), "")

    def test_resume_ignores_foreign_or_corrupt_session_record(self):
        t0 = 100_000
        self.fm.start_focus(t0, minutes=90)
        for bad in ('{"row": 999}', "not json", '{"row": 1, "blocks": [30], "move": 5, "final": 15, "index": 0, "phase": "block"}', "[]"):
            self.store.set_meta(SESSION_META_KEY, bad)
            fm2 = FocusManager(self.store, lambda: self.cfg)
            self.assertEqual(fm2.resume(t0 + 100), "focus")
            self.assertFalse(fm2.in_session, bad)

    def test_session_record_holds_no_text(self):
        self.fm.start_focus(0, minutes=90, purpose="gizli amaç metni")
        self.assertNotIn("gizli", self.store.get_meta(SESSION_META_KEY))


class FakeActivity:
    def __init__(self):
        self.snap = Snapshot(ts=1, user_active=True, notification="ok")

    def snapshot(self):
        return self.snap


def make_brain(testcase, **focus):
    s, _ = Settings.load(None)
    s.update("sleep", bedtime="23:00", wake="07:00")
    if focus:
        s.update("focus", **focus)
    store = Store(":memory:")
    testcase.addCleanup(store.close)
    return Brain(s, store, FakeActivity(), messages=MessageBook(None)), s, store


def toast_kinds(effects):
    return [e.data.get("kind") for e in effects if e.kind == "toast"]


class BrainSessionTests(unittest.TestCase):
    def run_session(self, brain, base, minutes, step=60):
        out = []
        brain.focus.start_focus(to_epoch(base), minutes)
        for m in range(0, minutes + 60, 1):
            out.append((m, brain.tick(base + dt.timedelta(minutes=m))))
        return out

    def test_move_break_cards_and_one_focus_done(self):
        b, _s, _st = make_brain(self)
        base = D(2026, 11, 27, 10, 0)
        b.focus.start_focus(to_epoch(base), 90)
        seen = []
        for m in range(0, 130):
            effects = b.tick(base + dt.timedelta(minutes=m))
            for kind in toast_kinds(effects):
                seen.append((m, kind))
        kinds = [k for _m, k in seen]
        self.assertEqual(kinds.count("move_break"), 2)
        self.assertEqual(kinds.count("move_done"), 2)
        self.assertEqual(kinds.count("focus_done"), 1)
        self.assertEqual([m for m, k in seen if k == "move_break"], [30, 65])
        self.assertEqual([m for m, k in seen if k == "focus_done"], [100])

    def test_move_break_card_has_skip_and_does_not_claim_movement(self):
        b, _s, _st = make_brain(self)
        base = D(2026, 11, 27, 10, 0)
        b.focus.start_focus(to_epoch(base), 90)
        card = None
        for m in range(0, 32):
            for e in b.tick(base + dt.timedelta(minutes=m)):
                if e.kind == "toast" and e.data["kind"] == "move_break":
                    card = e.data
        self.assertIsNotNone(card)
        self.assertIn(("skip_move", "Atla"), card["actions"])
        text = (card["title"] + " " + card["body"]).lower()
        self.assertNotIn("yaptın", text)
        self.assertNotIn("yürüdün", text)

    def test_no_pera_reminders_during_move_break(self):
        b, s, _st = make_brain(self, smart_break_after_min=20)
        s.update("focus", eye_break=True, eye_every_min=10, water=True, water_every_min=20)
        base = D(2026, 11, 27, 10, 0)
        b.focus.start_focus(to_epoch(base), 90)
        got = []
        for m in range(0, 100):
            got += [(m, k) for k in toast_kinds(b.tick(base + dt.timedelta(minutes=m)))]
        self.assertEqual([k for _m, k in got if k in ("smart_break", "eye", "water", "walk")], [])

    def test_short_focus_done_says_stand_up_but_long_does_not(self):
        b, _s, _st = make_brain(self)
        base = D(2026, 11, 27, 10, 0)
        b.focus.start_focus(to_epoch(base), 25)
        body = ""
        for m in range(0, 27):
            for e in b.tick(base + dt.timedelta(minutes=m)):
                if e.kind == "toast" and e.data["kind"] == "focus_done":
                    body = e.data["title"] + " " + e.data["body"]
        self.assertTrue(any(w in body.lower() for w in ("kalk", "yürü", "su", "adım")), body)
        b2, _s2, _st2 = make_brain(self)
        b2.focus.start_focus(to_epoch(base), 60)
        body2 = ""
        for m in range(0, 80):
            for e in b2.tick(base + dt.timedelta(minutes=m)):
                if e.kind == "toast" and e.data["kind"] == "focus_done":
                    body2 = e.data["title"] + " " + e.data["body"]
        self.assertNotIn("kalk, yürü", body2.lower())

    def test_focus_done_minutes_use_actual_total(self):
        b, _s, _st = make_brain(self)
        base = D(2026, 11, 27, 10, 0)
        b.focus.start_focus(to_epoch(base), 45)
        body = ""
        for m in range(0, 70):
            for e in b.tick(base + dt.timedelta(minutes=m)):
                if e.kind == "toast" and e.data["kind"] == "focus_done":
                    body = e.data["title"] + " " + e.data["body"]
        self.assertNotIn("25 dakika", body)

    def test_switch_off_means_no_move_cards(self):
        b, _s, _st = make_brain(self, move_break=False)
        base = D(2026, 11, 27, 10, 0)
        b.focus.start_focus(to_epoch(base), 90)
        got = []
        for m in range(0, 100):
            got += toast_kinds(b.tick(base + dt.timedelta(minutes=m)))
        self.assertNotIn("move_break", got)
        self.assertEqual(got.count("focus_done"), 1)

    def test_session_does_not_touch_night_lock_state(self):
        b, _s, _st = make_brain(self)
        base = D(2026, 11, 27, 10, 0)
        before = b.night_info(base).latest
        b.focus.start_focus(to_epoch(base), 90)
        for m in range(0, 130):
            b.tick(base + dt.timedelta(minutes=m))
        self.assertEqual(b.night_info(base).latest, before)


class CornerViewTests(unittest.TestCase):
    CFG = {"enabled": True, "size": "auto", "pinned": False, "hide_time": False, "quotes_focus": True}

    def view(self, **cfg):
        c = dict(self.CFG, **cfg)
        return cv.compute_view(kind="focus", remaining_s=1500, progress=0.0, last_done=None, now_ts=0, cfg=c)

    def test_focus_quote_rules(self):
        self.assertTrue(self.view().focus_quote)
        self.assertFalse(self.view(quotes_focus=False).focus_quote)
        self.assertFalse(self.view(size="mini").focus_quote)                    # mini: gizli
        self.assertFalse(self.view(hide_time=True).focus_quote)                 # süre gizliyken gizli
        brk = cv.compute_view(kind="break", remaining_s=100, progress=0.1, last_done=None, now_ts=0, cfg=self.CFG)
        self.assertFalse(brk.focus_quote)

    def test_quote_interval(self):
        self.assertEqual(cv.quote_interval("focus"), 300)
        self.assertEqual(cv.quote_interval("break"), 120)
        self.assertIsNone(cv.quote_interval("focus", reduce_motion=True))        # hareketi azalt: oturum boyunca sabit
        self.assertEqual(cv.quote_interval("break", reduce_motion=True), 120)

    def test_normal_height_grows_for_quote_lines(self):
        self.assertEqual(cv.normal_height(True, 0), 116)
        self.assertEqual(cv.normal_height(False, 1), 118)               # amaçsız tek satır: 80+2+15+21
        self.assertGreater(cv.normal_height(True, 2), cv.normal_height(True, 1))
        self.assertEqual(cv.normal_height(True, 9), cv.normal_height(True, 2))

    def test_breath_cycle_lengths(self):
        self.assertEqual(cv.breath_cycle_s("4-6"), 10.0)
        self.assertEqual(cv.breath_cycle_s("4-7-8"), 19.0)
        self.assertEqual(cv.breath_cycle_s("bilinmeyen"), 10.0)

    def test_breath_478_phases(self):
        self.assertEqual(cv.breath_state(1, False, "4-7-8")[0], "Nefes al")
        label, scale, opacity = cv.breath_state(6, False, "4-7-8")
        self.assertEqual((label, scale, opacity), ("Nefes tut", 1.0, 1.0))
        self.assertEqual(cv.breath_state(15, False, "4-7-8")[0], "Nefes ver")
        self.assertEqual(cv.breath_state(19 + 1, False, "4-7-8")[0], "Nefes al")     # 19 sn'de döngü yinelenir
        self.assertEqual(cv.breath_state(3, True, "4-7-8"), ("Nefes", 0.75, 0.7))     # hareketi azalt: sabit

    def test_night_breath_hint_text(self):
        self.assertIn("4 tur", cv.night_breath_hint("4-7-8"))
        self.assertIn("≈ 76 sn", cv.night_breath_hint("4-7-8"))                 # 4 × 19 sn
        self.assertIn("≈ 40 sn", cv.night_breath_hint("4-6"))
        self.assertIn("Başın dönerse bırak", cv.night_breath_hint("4-7-8"))
        self.assertTrue(st.normalize({})["corner"]["night_breath"])

    def test_default_breath_unchanged(self):
        label, scale, _o = cv.breath_state(4.0)
        self.assertEqual((label, round(scale, 3)), ("Nefes ver", 1.0))
        self.assertEqual(cv.breath_state(2.0), cv.breath_state(2.0, False, "4-6"))


if __name__ == "__main__":
    unittest.main()
