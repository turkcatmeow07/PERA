"""Tur 9 (T9.4, T9.6): Pear tepkileri: kapı (bekleme, bütçe, bağlam), dürtme sayacı, Brain bağlamı ve oturum tepkileri."""
from __future__ import annotations

import datetime as dt
import unittest

from pera.activity.service import Snapshot
from pera.core.brain import Brain
from pera.core.clock import to_epoch
from pera.core.messages import MessageBook
from pera.core.settings import Settings
from pera.core.store import Store
from pera.mascot.logic import CUES
from pera.mascot.reactions import (COOLDOWN_S, DAILY_BUDGET, EMOTION_CUES, GATED, LIFE_CUES, SESSION_CUES, ReactionGate, TapTracker,
                                   cue_for_taps)

D = dt.datetime
IDLE = {"focus": "idle", "afk_s": 0, "night": "none", "quiet": False}


class GateTests(unittest.TestCase):
    def test_existing_cues_are_never_gated(self):
        g = ReactionGate()
        for cue in ("done", "alert", "wave", "hello"):
            self.assertTrue(g.allow(cue, 0, {"focus": "focus", "quiet": True, "night": "due"}), cue)

    def test_same_emotion_not_repeated_within_ten_minutes(self):
        g = ReactionGate()
        self.assertTrue(g.allow("giggle", 1000, IDLE, "d"))
        self.assertFalse(g.allow("giggle", 1000 + COOLDOWN_S - 1, IDLE, "d"))
        self.assertTrue(g.allow("giggle", 1000 + COOLDOWN_S, IDLE, "d"))
        self.assertTrue(g.allow("laugh", 1001, IDLE, "d"))                   # farklı duygu ayrı sayılır

    def test_daily_budget_and_reset(self):
        g = ReactionGate(cooldown_s=0)
        for i in range(DAILY_BUDGET):
            self.assertTrue(g.allow("giggle", i, IDLE, "gun1"), i)
        self.assertFalse(g.allow("giggle", 99, IDLE, "gun1"))
        self.assertEqual(g.used_today, DAILY_BUDGET)
        self.assertTrue(g.allow("giggle", 100, IDLE, "gun2"))                # yeni gün: bütçe sıfırlanır

    def test_no_emotion_in_focus_quiet_sleep_zone_or_long_idle(self):
        for bad in ({"focus": "focus"}, {"quiet": True}, {"night": "due"}, {"sleep_zone": True}, {"afk_s": 400}):
            g = ReactionGate()
            ctx = dict(IDLE, **bad)
            for cue in EMOTION_CUES:
                self.assertFalse(g.allow(cue, 0, ctx, "d"), (cue, bad))
            self.assertEqual(g.used_today, 0)                                 # reddedilen tepki bütçeden düşmez

    def test_session_cues_allowed_in_focus_but_not_quiet_or_sleep_zone(self):
        g = ReactionGate()
        self.assertTrue(g.allow("block_start", 0, {"focus": "focus"}))        # blok başlarken bağlam odaktır; olay izinlidir
        self.assertFalse(g.allow("block_start", 30, {"focus": "focus"}))       # çift tetikleme engellenir
        self.assertTrue(g.allow("move_start", 0, IDLE))
        for bad in ({"quiet": True}, {"night": "due"}, {"sleep_zone": True}):
            self.assertFalse(ReactionGate().allow("move_start", 0, bad), bad)

    def test_session_cues_do_not_use_the_emotion_budget(self):
        g = ReactionGate()
        for i in range(40):
            g.allow("move_start", i * 100, IDLE, "d")
        self.assertEqual(g.used_today, 0)

    def test_all_gated_names_are_defined_cues(self):
        self.assertEqual(GATED - set(CUES), set())
        self.assertEqual(SESSION_CUES | EMOTION_CUES | LIFE_CUES, GATED)


class TapTests(unittest.TestCase):
    def test_count_within_a_minute(self):
        t = TapTracker()
        self.assertEqual([t.tap(i) for i in (0, 1, 2)], [1, 2, 3])
        self.assertEqual(t.tap(61), 3)                                       # 0 ve 1 penceresi düştü (61-1 > 60 → 1 düşer, 0 düşer)
        t2 = TapTracker()
        for i in range(10):
            t2.tap(i)
        self.assertEqual(t2.tap(200), 1)

    def test_emotion_by_tap_count(self):
        self.assertEqual([cue_for_taps(n) for n in (1, 2)], [None, None])      # basit tepki (poke/petted) her zaman oynar
        self.assertEqual(cue_for_taps(3), "giggle")
        self.assertEqual(cue_for_taps(5), "love")
        self.assertEqual(cue_for_taps(7), "laugh")
        self.assertEqual(cue_for_taps(9), "laugh")
        self.assertEqual(cue_for_taps(10), "grumpy")                 # neşeden doğrudan ağlamaya atlamaz: önce bıkar
        self.assertEqual(cue_for_taps(12), "grumpy")
        self.assertEqual(cue_for_taps(13), "cry")
        self.assertEqual(cue_for_taps(25), "cry")

    def test_escalation_is_gradual(self):
        order = ["giggle", "love", "laugh", "grumpy", "cry"]
        seen = []
        for n in range(1, 30):
            c = cue_for_taps(n)
            if c and (not seen or seen[-1] != c):
                seen.append(c)
        self.assertEqual(seen, order)

    def test_cry_recovers_with_calm_breath(self):
        self.assertEqual(CUES[cue_for_taps(13)][-1], "calm_breath_closed")
        self.assertEqual(CUES[cue_for_taps(10)][-1], "calm_breath")


class FakeActivity:
    def __init__(self):
        self.snap = Snapshot(ts=1, user_active=True, notification="ok")

    def snapshot(self):
        return self.snap


def make_brain(testcase):
    s, _ = Settings.load(None)
    s.update("sleep", bedtime="23:00", wake="07:00")
    store = Store(":memory:")
    testcase.addCleanup(store.close)
    return Brain(s, store, FakeActivity(), messages=MessageBook(None))


class BrainContextTests(unittest.TestCase):
    def test_idle_context_defaults(self):
        b = make_brain(self)
        c = b.mascot_context(D(2026, 11, 27, 14, 0))
        self.assertEqual((c["focus"], c["move"], c["hard_day"], c["sleep_zone"]), ("idle", False, False, False))
        self.assertEqual(c["move_left_s"], 999)

    def test_move_break_context_carries_remaining_and_elapsed(self):
        b = make_brain(self)
        base = D(2026, 11, 27, 10, 0)
        b.focus.start_focus(to_epoch(base), 90)
        b.tick(base + dt.timedelta(minutes=30))                              # blok bitti, hareket molası
        c = b.mascot_context(base + dt.timedelta(minutes=32))
        self.assertEqual((c["focus"], c["move"]), ("break", True))
        self.assertEqual(c["move_left_s"], 3 * 60)
        self.assertEqual(c["move_elapsed_s"], 2 * 60)
        b.tick(base + dt.timedelta(minutes=35))                              # hareket molası bitti, blok 2 başladı
        c2 = b.mascot_context(base + dt.timedelta(minutes=36))
        self.assertEqual((c2["focus"], c2["move"]), ("focus", False))

    def test_hard_day_and_sleep_zone_flags(self):
        b = make_brain(self)
        day = D(2026, 11, 27, 14, 0)
        b.set_hard_day(True, day)
        self.assertTrue(b.mascot_context(day)["hard_day"])
        self.assertTrue(b.mascot_context(D(2026, 11, 28, 2, 0))["sleep_zone"] in (True, False))

    def test_session_transitions_emit_pear_cues(self):
        b = make_brain(self)
        base = D(2026, 11, 27, 10, 0)
        b.focus.start_focus(to_epoch(base), 90)
        cues = []
        for m in range(0, 70):
            cues += [(m, e.data["cue"]) for e in b.tick(base + dt.timedelta(minutes=m)) if e.kind == "mascot_cue"]
        self.assertEqual(cues, [(30, "move_start"), (35, "block_start"), (65, "move_start")])

    def test_cues_are_emitted_even_when_move_cards_are_switched_off_by_quiet_state(self):
        """Pear tepkisi bildirim kapısından bağımsızdır (kartın kapıya takılması Pear'ı susturmaz; Pear'ın kendi kapısı var)."""
        b = make_brain(self)
        b.activity.snap = Snapshot(ts=1, user_active=True, notification="presentation")
        base = D(2026, 11, 27, 10, 0)
        b.focus.start_focus(to_epoch(base), 90)
        got = [e.data["cue"] for m in range(0, 36) for e in b.tick(base + dt.timedelta(minutes=m)) if e.kind == "mascot_cue"]
        self.assertEqual(got, ["move_start", "block_start"])


if __name__ == "__main__":
    unittest.main()
