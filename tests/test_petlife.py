"""Tur 9b (K-27): Pear yaşamı: ihtiyaçlar, ruh hâli, yeme-içme, küsme, solma ve korkuluklar. Saf mantık; Linux'ta tam doğrulanır."""
from __future__ import annotations

import datetime as dt
import random
import unittest
from zoneinfo import ZoneInfo

from pera.activity.service import Snapshot
from pera.core import petlife as pl
from pera.core import settings as st
from pera.core.brain import Brain
from pera.core.clock import to_epoch
from pera.core.messages import MessageBook
from pera.core.settings import Settings
from pera.core.store import Store

D = dt.datetime
CALM = {"focus": "idle", "afk_s": 0, "night": "none", "quiet": False, "sleep_zone": False, "hard_day": False, "move": False}


def ctx(**kw) -> dict:
    out = dict(CALM)
    out.update(kw)
    return out


def run(state: pl.PetState, seconds: int, c: dict, start: int = 1000, step: int = 10, wilt_on: bool = False) -> int:
    """`seconds` saniye boyunca `step` adımlarla ilerlet; son zamanı döndür."""
    ts = start
    pl.advance(state, ts, c, wilt_on=wilt_on)
    for _ in range(seconds // step):
        ts += step
        pl.advance(state, ts, c, wilt_on=wilt_on)
    return ts


class TablesTests(unittest.TestCase):
    def test_daypart_table(self):
        got = {h: pl.daypart(h) for h in (0, 5, 6, 11, 12, 17, 18, 23)}
        self.assertEqual(got, {0: None, 5: None, 6: "sabah", 11: "sabah", 12: "ogleden_sonra", 17: "ogleden_sonra", 18: "aksam", 23: "aksam"})

    def test_season_table(self):
        got = [pl.season(m) for m in range(1, 13)]
        self.assertEqual(got, ["kis", "kis", "ilkbahar", "ilkbahar", "ilkbahar", "yaz", "yaz", "yaz", "sonbahar", "sonbahar", "sonbahar", "kis"])

    def test_every_snack_has_an_animation_cue(self):
        from pera.mascot.logic import CUES
        for options in pl.DAYPART_SNACKS.values():
            for cue in options:
                self.assertIn(cue, CUES)
        self.assertIn("shiver", CUES)

    def test_mood_rest_animations_exist_and_sad_is_not_blaming(self):
        import json
        from pathlib import Path
        m = json.loads((Path(__file__).resolve().parents[1] / "assets/pear/sprites/manifest.json").read_text(encoding="utf-8"))["anims"]
        for mood, rest in pl.MOOD_REST.items():
            self.assertTrue(set(rest) <= set(m), mood)
        self.assertNotIn("sad", pl.MOOD_REST["sad"])                       # üzgün çizim yerine sıkılma (suçluluk yaratmaz)
        self.assertEqual(set(pl.MOOD_REST), set(pl.MOODS))


class MoodTests(unittest.TestCase):
    def mood(self, now_ts=1000, c=None, **needs) -> str:
        s = pl.PetState(**{"energy": 80, "fullness": 80, "move": 80, "attention": 80, **needs})
        return pl.mood(s, c or ctx(), now_ts)

    def test_rule_table(self):
        self.assertEqual(self.mood(), "cheerful")
        self.assertEqual(self.mood(attention=55), "curious")
        self.assertEqual(self.mood(attention=30, energy=30), "calm")
        self.assertEqual(self.mood(energy=20), "sleepy")
        self.assertEqual(self.mood(c=ctx(night="pre")), "sleepy")
        self.assertEqual(self.mood(fullness=10), "grumpy")
        self.assertEqual(self.mood(move=10), "grumpy")
        self.assertEqual(self.mood(attention=10), "sad")
        self.assertEqual(self.mood(sulk_until=2000), "sulky")

    def test_priority_sulky_then_sleepy_then_grumpy(self):
        self.assertEqual(self.mood(sulk_until=2000, energy=5, fullness=1), "sulky")
        self.assertEqual(self.mood(energy=5, fullness=1), "sleepy")

    def test_same_input_same_output(self):
        for _ in range(3):
            self.assertEqual(self.mood(attention=55), "curious")


class AdvanceTests(unittest.TestCase):
    def test_decay_rates(self):
        s = pl.PetState(energy=100, fullness=100, move=100, attention=100)
        run(s, 3600, ctx())
        self.assertAlmostEqual(s.fullness, 80.0, delta=0.5)          # 5 saatte 100 → 0
        self.assertAlmostEqual(s.move, 75.0, delta=0.5)              # 4 saatte
        self.assertAlmostEqual(s.attention, 100 - 100 / 6, delta=0.5)
        self.assertAlmostEqual(s.energy, 100 - 100 / 16, delta=0.5)

    def test_needs_stay_within_bounds_for_long_runs(self):
        s = pl.PetState()
        run(s, 40 * 3600, ctx(), step=30)
        for need in (s.energy, s.fullness, s.move, s.attention):
            self.assertTrue(0.0 <= need <= 100.0)

    def test_away_time_does_not_drain_move_and_restores_energy(self):
        s = pl.PetState(energy=50, move=100)
        run(s, 3600, ctx(afk_s=600))
        self.assertEqual(s.move, 100.0)
        self.assertGreater(s.energy, 50)

    def test_closed_pera_means_no_progress(self):
        """Uzun boşluk (Pera kapalıydı, bilgisayar uyudu) ya da saat geri alma ilerleme üretmez."""
        s = pl.PetState(fullness=70)
        pl.advance(s, 1000, ctx())
        pl.advance(s, 1000 + 8 * 3600, ctx())
        self.assertEqual(s.fullness, 70.0)
        pl.advance(s, 1000 + 8 * 3600 - 500, ctx())                    # saat geri
        self.assertEqual(s.fullness, 70.0)
        pl.advance(s, 1000 + 8 * 3600 - 490, ctx())                    # normal adım: yeniden ilerler
        self.assertLess(s.fullness, 70.0)

    def test_first_step_only_sets_clock(self):
        s = pl.PetState(fullness=70)
        pl.advance(s, 5000, ctx())
        self.assertEqual((s.fullness, s.last_ts), (70.0, 5000))

    def test_dst_days_advance_by_real_elapsed_seconds(self):
        """DST geçişini kapsayan pencerede (23/25 saatlik gün) ihtiyaçlar duvar saatine değil geçen gerçek saniyeye göre ilerler."""
        tz = ZoneInfo("America/New_York")
        for start in (D(2026, 3, 8, 1, 0, tzinfo=tz), D(2026, 11, 1, 0, 30, tzinfo=tz)):     # ilkbahar ileri / sonbahar geri
            a = int(start.timestamp())
            b = int((start + dt.timedelta(hours=1, minutes=0)).timestamp())
            end = int((start.astimezone(dt.timezone.utc) + dt.timedelta(hours=3)).timestamp())
            self.assertEqual(end - a, 3 * 3600)                                               # gerçek 3 saat
            s = pl.PetState(fullness=100)
            ts = a
            pl.advance(s, ts, ctx())
            while ts < end:
                ts += 30
                pl.advance(s, ts, ctx())
            self.assertAlmostEqual(100 - s.fullness, 100 * 3 * 3600 / pl.FULLNESS_FULL_S, delta=0.05)
            self.assertLess(b, end)


class SnackTests(unittest.TestCase):
    def snack(self, local, c=None, now_ts=10**6, **kw):
        s = pl.PetState(fullness=kw.pop("fullness", 30), **kw)
        return pl.pick_snack(s, c or ctx(), now_ts, local, culture=kw.get("culture", True))

    def test_daypart_options(self):
        self.assertIn(self.snack(D(2026, 5, 4, 8, 0)), ("drink_tea", "eat_simit"))
        self.assertIn(self.snack(D(2026, 5, 4, 14, 0)), ("drink_tea", "sip_ayran"))
        self.assertIn(self.snack(D(2026, 5, 4, 20, 0)), ("crack_seeds", "drink_tea"))
        self.assertIsNone(self.snack(D(2026, 5, 4, 3, 0)))               # gece yemez

    def test_full_pear_does_not_eat(self):
        self.assertIsNone(self.snack(D(2026, 5, 4, 8, 0), fullness=80))

    def test_cooldown_between_snacks(self):
        s = pl.PetState(fullness=30, last_snack_ts=10**6 - 60 * 60)
        self.assertIsNone(pl.pick_snack(s, ctx(), 10**6, D(2026, 5, 4, 8, 0)))
        s.last_snack_ts = 10**6 - pl.SNACK_GAP_S
        self.assertIsNotNone(pl.pick_snack(s, ctx(), 10**6, D(2026, 5, 4, 8, 0)))

    def test_blocked_contexts(self):
        for bad in ({"focus": "focus"}, {"focus": "break"}, {"quiet": True}, {"sleep_zone": True}, {"night": "due"}, {"afk_s": 400}):
            self.assertIsNone(self.snack(D(2026, 5, 4, 8, 0), c=ctx(**bad)), bad)
        self.assertIsNone(self.snack(D(2026, 5, 4, 8, 0), sulk_until=10**6 + 50))    # küskünken yemez

    def test_culture_off_means_no_snack_or_shiver(self):
        s = pl.PetState(fullness=10)
        self.assertIsNone(pl.pick_snack(s, ctx(), 10**6, D(2026, 1, 10, 8, 0), culture=False))

    def test_winter_shivers_summer_does_not(self):
        s = pl.PetState(fullness=90)
        self.assertEqual(pl.pick_snack(s, ctx(), 10**6, D(2026, 1, 10, 9, 0)), "shiver")
        self.assertIsNone(pl.pick_snack(s, ctx(), 10**6, D(2026, 7, 10, 9, 0)))
        pl.apply_snack(s, "shiver", 10**6)
        self.assertIsNone(pl.pick_snack(s, ctx(), 10**6 + 600, D(2026, 1, 10, 9, 10)))   # 60 dk aralık

    def test_apply_snack_fills_and_rotates(self):
        s = pl.PetState(fullness=20)
        first = pl.pick_snack(s, ctx(), 10**6, D(2026, 5, 4, 8, 0))
        pl.apply_snack(s, first, 10**6)
        self.assertEqual((s.fullness, s.snack_count), (100.0, 1))
        s.fullness = 20
        second = pl.pick_snack(s, ctx(), 10**6 + pl.SNACK_GAP_S, D(2026, 5, 4, 9, 40))
        self.assertNotEqual(first, second)                                  # sıralı rotasyon: aynı şey üst üste gelmez

    def test_deterministic(self):
        a = self.snack(D(2026, 5, 4, 8, 0))
        self.assertEqual(a, self.snack(D(2026, 5, 4, 8, 0)))


class SulkTests(unittest.TestCase):
    def neglected(self, **kw) -> pl.PetState:
        return pl.PetState(attention=5, last_interact_ts=1000, **kw)

    def test_long_neglect_triggers(self):
        s = self.neglected()
        self.assertTrue(pl.maybe_sulk(s, ctx(), 1000 + 2 * 3600, "d"))
        self.assertEqual(s.sulk_until, 1000 + 2 * 3600 + pl.SULK_MAX_S)

    def test_short_neglect_or_high_attention_does_not(self):
        self.assertFalse(pl.maybe_sulk(self.neglected(), ctx(), 1000 + 3600, "d"))
        s = pl.PetState(attention=50, last_interact_ts=1000)
        self.assertFalse(pl.maybe_sulk(s, ctx(), 1000 + 5 * 3600, "d"))

    def test_three_skips_in_a_row_trigger_but_one_or_two_do_not(self):
        for n, expect in ((1, False), (2, False), (3, True), (5, True)):
            s = pl.PetState(skips_in_row=n)
            self.assertEqual(pl.maybe_sulk(s, ctx(), 5000, "d"), expect, n)

    def test_single_skip_changes_nothing_and_completed_break_resets_count(self):
        s = pl.PetState()
        pl.note_move_finished(s, completed=False)
        self.assertEqual(s.skips_in_row, 1)
        self.assertFalse(pl.maybe_sulk(s, ctx(), 5000, "d"))
        pl.note_move_finished(s, completed=False)
        pl.note_move_finished(s, completed=True)
        self.assertEqual((s.skips_in_row, s.move), (0, 100.0))

    def test_never_in_blocked_contexts(self):
        for bad in ({"focus": "focus"}, {"focus": "break"}, {"quiet": True}, {"sleep_zone": True}, {"night": "due"}, {"afk_s": 400}):
            s = pl.PetState(skips_in_row=3)
            self.assertFalse(pl.maybe_sulk(s, ctx(**bad), 5000, "d"), bad)
        self.assertFalse(pl.maybe_sulk(pl.PetState(skips_in_row=3), ctx(), 5000, "d", hard_day=True))

    def test_thirty_minute_gap_and_daily_budget(self):
        s = pl.PetState(skips_in_row=3)
        self.assertTrue(pl.maybe_sulk(s, ctx(), 5000, "d"))
        s.sulk_until, s.skips_in_row = 0, 3
        self.assertFalse(pl.maybe_sulk(s, ctx(), 5000 + pl.SULK_GAP_S - 1, "d"))
        self.assertTrue(pl.maybe_sulk(s, ctx(), 5000 + pl.SULK_GAP_S, "d"))
        s.sulk_until, s.skips_in_row = 0, 3
        self.assertTrue(pl.maybe_sulk(s, ctx(), 5000 + 2 * pl.SULK_GAP_S, "d"))          # üçüncü
        s.sulk_until, s.skips_in_row = 0, 3
        self.assertFalse(pl.maybe_sulk(s, ctx(), 5000 + 3 * pl.SULK_GAP_S, "d"))         # günlük 3 doldu
        self.assertTrue(pl.maybe_sulk(s, ctx(), 5000 + 4 * pl.SULK_GAP_S, "d2"))         # yeni gün

    def test_interaction_ends_sulk_immediately(self):
        s = pl.PetState(sulk_until=9999, attention=10)
        self.assertTrue(pl.note_interaction(s, 5000))
        self.assertEqual((s.sulk_until, s.attention), (0, 25.0))
        self.assertFalse(pl.note_interaction(s, 5001))


class WiltTests(unittest.TestCase):
    def test_no_progress_before_ninety_minutes(self):
        s = pl.PetState()
        run(s, 89 * 60, ctx(), wilt_on=True, step=30)
        self.assertEqual(s.wilt, 0.0)

    def test_progress_after_ninety_minutes_and_cap_at_four_hours(self):
        s = pl.PetState()
        run(s, 3 * 3600, ctx(), wilt_on=True, step=30)
        self.assertGreater(s.wilt, 0)
        self.assertLess(s.wilt, 100)
        run(s, 3 * 3600, ctx(), wilt_on=True, step=30, start=20_000)
        self.assertEqual(s.wilt, 100.0)                                      # tavan; ölmez, kalıcı kayıp yok

    def test_off_means_never(self):
        s = pl.PetState()
        run(s, 6 * 3600, ctx(), wilt_on=False, step=30)
        self.assertEqual(s.wilt, 0.0)

    def test_guardrails_no_progress(self):
        for bad in ({"sleep_zone": True}, {"night": "due"}, {"hard_day": True}, {"quiet": True}, {"focus": "focus"},
                    {"focus": "break"}, {"afk_s": 600}):
            s = pl.PetState(since_move_s=pl.WILT_START_S + 10)
            run(s, 3 * 3600, ctx(**bad), wilt_on=True, step=30)
            self.assertEqual(s.wilt, 0.0, bad)

    def test_single_move_break_recovers_within_ten_minutes(self):
        s = pl.PetState(wilt=100.0, since_move_s=4 * 3600)
        self.assertTrue(pl.note_move_started(s))
        self.assertEqual(s.since_move_s, 0.0)
        run(s, pl.WILT_RECOVER_S + 30, ctx(), wilt_on=True, step=10)
        self.assertEqual((s.wilt, s.recovering), (0.0, False))

    def test_recovery_is_progressive_not_instant(self):
        s = pl.PetState(wilt=80.0)
        pl.note_move_started(s)
        run(s, 120, ctx(), wilt_on=True, step=10)
        self.assertTrue(0 < s.wilt < 80)

    def test_move_start_without_wilt_gives_no_recovery_cue(self):
        s = pl.PetState(wilt=0.0)
        self.assertFalse(pl.note_move_started(s))

    def test_levels(self):
        self.assertEqual([pl.wilt_level(w) for w in (0, 24.9, 25, 49.9, 50, 74.9, 75, 100)], [0, 0, 1, 1, 2, 2, 3, 3])


class StateRecordTests(unittest.TestCase):
    def test_roundtrip(self):
        s = pl.PetState(energy=33.5, fullness=12, wilt=40, skips_in_row=2, last_ts=77)
        self.assertEqual(pl.PetState.from_dict(s.to_dict()), s)

    def test_corrupt_records_fall_back_safely(self):
        for bad in (None, "x", [], {"energy": "abc"}, {"energy": 999, "wilt": -5, "since_move_s": -9, "skips_in_row": "q"}):
            s = pl.PetState.from_dict(bad)
            for need in (s.energy, s.fullness, s.move, s.attention, s.wilt):
                self.assertTrue(0.0 <= need <= 100.0)
            self.assertGreaterEqual(s.since_move_s, 0.0)
            self.assertIsInstance(s.skips_in_row, int)


class FakeActivity:
    def __init__(self):
        self.snap = Snapshot(ts=1, user_active=True, notification="ok")

    def snapshot(self):
        return self.snap


def make_brain(testcase, **pet):
    s, _ = Settings.load(None)
    s.update("sleep", bedtime="23:00", wake="07:00")
    s.update("mascot", enabled=True)
    if pet:
        s.update("pet", **pet)
    store = Store(":memory:")
    testcase.addCleanup(store.close)
    return Brain(s, store, FakeActivity(), messages=MessageBook(None)), s, store


BASE = 1_800_000_000          # gerçekçi epoch (küsme/yeme bekleme sayaçları 0'dan başladığı için küçük değerler bekleme sayılır)


class PetLifeServiceTests(unittest.TestCase):
    def test_defaults_wilt_off_everything_else_on(self):
        self.assertEqual(st.normalize({})["pet"], {"enabled": True, "life": True, "wilt": False, "sulk": True, "culture": True, "peek": True, "desk": True})
        self.assertEqual(st.normalize({"pet": {"wilt": "x", "life": 0}})["pet"]["wilt"], False)

    def test_state_persists_and_wilt_halves_on_open(self):
        brain, settings, store = make_brain(self, wilt=True)
        brain.petlife.state.wilt, brain.petlife.state.fullness = 80.0, 33.0
        brain.petlife.save(BASE + 1000)
        again = Brain(settings, store, FakeActivity(), messages=MessageBook(None))
        self.assertEqual(again.petlife.state.wilt, 40.0)                     # Pera açılınca yarıya iner
        self.assertEqual(again.petlife.state.fullness, 33.0)
        self.assertIsNone(again.petlife.state.last_ts)                        # kapalıyken zaman akmadı

    def test_mascot_off_or_life_off_freezes_time(self):
        brain, settings, _ = make_brain(self)
        local = D(2026, 5, 4, 8, 0)
        brain.petlife.tick(BASE + 1000, ctx(), local)
        brain.petlife.tick(BASE + 1010, ctx(), local)
        f = brain.petlife.state.fullness
        self.assertEqual(brain.petlife.tick(BASE + 1020, ctx(), local, mascot_on=False), [])
        self.assertIsNone(brain.petlife.state.last_ts)
        brain.petlife.tick(BASE + 9000, ctx(), local)
        self.assertEqual(brain.petlife.state.fullness, f)
        settings.update("pet", life=False)
        self.assertEqual(brain.petlife.tick(BASE + 9010, ctx(), local), [])
        self.assertEqual(brain.petlife.view(ctx(), BASE + 9010).on, False)

    def test_store_failure_does_not_crash(self):
        brain, _s, _st = make_brain(self)
        brain.petlife.store = None
        brain.petlife.save(1)

    def test_tick_emits_snack_then_waits(self):
        brain, _s, _st = make_brain(self)
        local = D(2026, 5, 4, 8, 0)
        brain.petlife.state.fullness = 10
        cues = brain.petlife.tick(BASE + 1000, ctx(), local)              # ilk adımda aç Pear hemen yer
        self.assertEqual(len(cues), 1)
        self.assertIn(cues[0], ("drink_tea", "eat_simit"))
        self.assertEqual(brain.petlife.state.fullness, 100.0)
        self.assertEqual(brain.petlife.tick(BASE + 1020, ctx(), local), [])

    def test_sulk_cycle_emits_end_cue_once_and_pet_ends_it_early(self):
        brain, _s, _st = make_brain(self)
        local = D(2026, 5, 4, 14, 0)
        s = brain.petlife.state
        s.skips_in_row = 3
        brain.petlife.tick(BASE + 1000, ctx(), local)
        brain.petlife.tick(BASE + 1010, ctx(), local)
        self.assertGreater(s.sulk_until, BASE + 1010)
        self.assertEqual(brain.petlife.view(ctx(), BASE + 1020).mood, "sulky")
        ends = []
        for t in range(BASE + 1020, BASE + 1010 + pl.SULK_MAX_S + 40, 10):
            ends += brain.petlife.tick(t, ctx(), local)
        self.assertEqual(ends.count("sulk_end"), 1)
        self.assertEqual(brain.petlife.view(ctx(), BASE + 5000).sulking, False)
        # barış: okşayınca hemen biter ve sulk_end gelmez
        brain2, _s2, _st2 = make_brain(self)
        brain2.petlife.state.skips_in_row = 3
        brain2.petlife.tick(BASE + 1000, ctx(), local)
        brain2.petlife.tick(BASE + 1010, ctx(), local)
        self.assertEqual(brain2.petlife.interact(BASE + 1020), ["sulk_pet"])
        self.assertEqual(brain2.petlife.tick(BASE + 1030, ctx(), local), [])

    def test_sulk_setting_off(self):
        brain, _s, _st = make_brain(self, sulk=False)
        brain.petlife.state.skips_in_row = 3
        brain.petlife.tick(BASE + 1000, ctx(), D(2026, 5, 4, 14, 0))
        brain.petlife.tick(BASE + 1010, ctx(), D(2026, 5, 4, 14, 0))
        self.assertEqual(brain.petlife.state.sulk_until, 0)

    def test_move_break_cues_only_when_wilt_is_on(self):
        brain, _s, _st = make_brain(self, wilt=True)
        brain.petlife.state.wilt = 60.0
        self.assertEqual(brain.petlife.move_started(), ["recover_perk"])
        self.assertEqual(brain.petlife.move_started(), [])                  # zaten toparlanıyor
        brain2, _s2, _st2 = make_brain(self)
        brain2.petlife.state.wilt = 60.0
        self.assertEqual(brain2.petlife.move_started(), [])                 # solma kapalıyken tepki yok

    def test_100k_random_steps_keep_every_invariant(self):
        rnd = random.Random(20261129)
        brain, _s, _st = make_brain(self, wilt=True)
        s = brain.petlife.state
        ts = 1_000_000
        local = D(2026, 12, 1, 6, 0)
        longest = 0
        sulk_start = None
        for i in range(100_000):
            ts += rnd.choice((1, 5, 10, 30, 60, 400))
            local = local + dt.timedelta(seconds=rnd.choice((1, 5, 10, 30, 60)))
            c = ctx(focus=rnd.choice(("idle", "idle", "focus", "break")), afk_s=rnd.choice((0, 0, 0, 200, 900)),
                    night=rnd.choice(("none", "none", "pre", "due")), quiet=rnd.random() < 0.05,
                    sleep_zone=rnd.random() < 0.05, hard_day=rnd.random() < 0.1)
            if rnd.random() < 0.01:
                s.skips_in_row += 3
            if rnd.random() < 0.01:
                brain.petlife.move_started()
                brain.petlife.move_finished(completed=rnd.random() < 0.5)
            if rnd.random() < 0.01:
                brain.petlife.interact(ts)
            was_sulking = s.sulk_until > ts
            cues = brain.petlife.tick(ts, c, local)
            for need in (s.energy, s.fullness, s.move, s.attention, s.wilt):
                self.assertTrue(0.0 <= need <= 100.0)
            blocked = c["focus"] in ("focus", "break") or c["quiet"] or c["sleep_zone"] or c["night"] == "due" or c["afk_s"] >= pl.AFK_SLEEP_S
            for cue in cues:
                if cue in pl.DAYPART_SNACKS["sabah"] + pl.DAYPART_SNACKS["aksam"] + ("shiver",):
                    self.assertFalse(blocked, (cue, c))                       # odakta/sessizde/uykuda yeme-içme yok
            if s.sulk_until > ts and not was_sulking:
                self.assertFalse(blocked or c["hard_day"], c)                 # küsme yasak bağlamlarda başlamaz
                sulk_start = ts
                self.assertLessEqual(s.sulk_until - ts, pl.SULK_MAX_S)        # ≤ 2 dk
                longest = max(longest, s.sulk_until - ts)
            if c["hard_day"] or c["sleep_zone"] or c["quiet"] or c["focus"] in ("focus", "break"):
                pass
        self.assertGreater(longest, 0)                                         # tarama gerçekten küsme üretti
        self.assertLessEqual(longest, pl.SULK_MAX_S)
        self.assertIsNotNone(sulk_start)


class BrainIntegrationTests(unittest.TestCase):
    def test_context_has_pet_keys_when_enabled_and_not_when_life_off(self):
        brain, settings, _ = make_brain(self)
        c = brain.mascot_context(D(2026, 5, 4, 14, 0))
        self.assertTrue(c["pet_on"])
        self.assertIn(c["pet_mood"], pl.MOODS)
        self.assertEqual((c["wilt_level"], c["sulking"]), (0, False))
        settings.update("pet", life=False)
        self.assertFalse(brain.mascot_context(D(2026, 5, 4, 14, 0))["pet_on"])

    def test_tick_emits_snack_cue_as_mascot_effect_without_cards(self):
        brain, _s, _st = make_brain(self)
        brain.petlife.state.fullness = 5
        base = D(2026, 5, 4, 9, 0)
        got = []
        for m in range(0, 5):
            got += brain.tick(base + dt.timedelta(seconds=30 * m))
        cues = [e.data["cue"] for e in got if e.kind == "mascot_cue"]
        self.assertTrue(set(cues) & {"drink_tea", "eat_simit"}, cues)
        self.assertEqual([e for e in got if e.kind == "toast"], [])           # Pear kendi başına yer: kart/bildirim yok

    def test_pet_never_acts_during_focus(self):
        brain, _s, _st = make_brain(self)
        brain.petlife.state.fullness = 5
        brain.petlife.state.skips_in_row = 3
        base = D(2026, 5, 4, 9, 0)
        brain.focus.start_focus(to_epoch(base), 25)
        cues = []
        for m in range(0, 20):
            cues += [e.data["cue"] for e in brain.tick(base + dt.timedelta(seconds=30 * m)) if e.kind == "mascot_cue"]
        self.assertEqual(cues, [])
        self.assertEqual(brain.petlife.state.sulk_until, 0)

    def test_three_skipped_move_breaks_make_pear_sulk_after_focus(self):
        brain, _s, _st = make_brain(self)
        for _ in range(3):
            brain.pet_move_skipped()
        base = D(2026, 5, 4, 14, 0)
        brain.tick(base)
        brain.tick(base + dt.timedelta(seconds=10))
        self.assertTrue(brain.mascot_context(base + dt.timedelta(seconds=11))["sulking"])

    def test_natural_move_done_resets_skip_count_and_start_recovers_wilt(self):
        brain, _s, _st = make_brain(self, wilt=True)
        brain.petlife.state.skips_in_row = 2
        brain.petlife.state.wilt = 70.0
        base = D(2026, 5, 4, 10, 0)
        brain.focus.start_focus(to_epoch(base), 90)
        cues = []
        for m in range(0, 37):
            cues += [e.data["cue"] for e in brain.tick(base + dt.timedelta(minutes=m)) if e.kind == "mascot_cue"]
        self.assertIn("recover_perk", cues)
        self.assertEqual(brain.petlife.state.skips_in_row, 0)
        self.assertTrue(brain.petlife.state.recovering or brain.petlife.state.wilt < 70.0)

    def test_pet_interact_returns_cues_only_when_soothing(self):
        brain, _s, _st = make_brain(self)
        self.assertEqual(brain.pet_interact(D(2026, 5, 4, 14, 0)), [])
        brain.petlife.state.sulk_until = 10**12
        self.assertEqual(brain.pet_interact(D(2026, 5, 4, 14, 0)), ["sulk_pet"])


if __name__ == "__main__":
    unittest.main()
