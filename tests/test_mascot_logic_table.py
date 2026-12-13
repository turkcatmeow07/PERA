"""Tur 9 (T9.1): bağlam × davranış mantık tablosu ve rastgele tarama (Clawd'dan alınan yöntem, K-25). Saf mantık, Linux'ta tam doğrulanır."""
from __future__ import annotations

import itertools
import json
import random
import unittest
from pathlib import Path

from pera.mascot import logic
from pera.mascot.logic import CUES, EXERCISE_ROUTINE, FOCUS_ANIMS, choose_ambient, rest_animation, step_interval_ms

MANIFEST = json.loads((Path(__file__).resolve().parents[1] / "assets" / "pear" / "sprites" / "manifest.json").read_text(encoding="utf-8"))["anims"]

# Bağlam bayrakları (09 §4): focus | break | move_break | night_pre | night_due | sleep_zone | hard_day | quiet
LIVELY = {"idle_dance", "cheer", "run", "excited", "laugh", "ex_jack", "ex_tuck", "ex_squat", "ex_arms", "ex_bend", "ex_curl",
          "ex_neck", "nudge", "beckon", "jump_air", "play_hopscotch_scene", "play_rope_scene"}
CTX_BASE = {"hour": 14, "wake_hour": 7, "focus": "idle", "afk_s": 0, "night": "none", "quiet": False}


def ctx(**kw) -> dict:
    out = dict(CTX_BASE)
    out.update(kw)
    return out


def all_rest(ambient) -> set[str]:
    return set(ambient.rest)


class ForbiddenPairTests(unittest.TestCase):
    def test_focus_only_works(self):
        for hard in (False, True):
            a = choose_ambient(ctx(focus="focus", hard_day=hard))
            self.assertEqual((a.mode, a.wander, a.speed), ("settled", False, 0.0))
            self.assertTrue(all_rest(a) <= FOCUS_ANIMS, all_rest(a))
            self.assertFalse(all_rest(a) & LIVELY)

    def test_quiet_context_is_still(self):
        for focus, night, hard in itertools.product(("idle", "focus", "break"), ("none", "pre", "due"), (False, True)):
            a = choose_ambient(ctx(quiet=True, focus=focus, night=night, hard_day=hard, move=focus == "break"))
            self.assertEqual((a.rest, a.wander), (("sit",), False))

    def test_sleep_zone_never_lively(self):
        a = choose_ambient(ctx(night="due"))
        self.assertFalse(all_rest(a) & (LIVELY | {"wave"}))
        self.assertEqual(a.rest, ("sleepy", "idle_yawn"))

    def test_hard_day_is_calm(self):
        for focus, hour in itertools.product(("idle", "break"), range(24)):
            a = choose_ambient(ctx(hard_day=True, focus=focus, hour=hour))
            self.assertNotIn("idle_dance", a.rest, (focus, hour))
            self.assertLessEqual(a.speed, 0.8)
        calm = choose_ambient(ctx(hard_day=True))
        normal = choose_ambient(ctx())
        self.assertLess(calm.speed, normal.speed)

    def test_normal_break_may_dance_but_not_on_hard_day(self):
        self.assertIn("idle_dance", choose_ambient(ctx(focus="break")).rest)
        self.assertNotIn("idle_dance", choose_ambient(ctx(focus="break", hard_day=True)).rest)

    def test_night_pre_is_sleepy_not_lively(self):
        a = choose_ambient(ctx(night="pre"))
        self.assertFalse(all_rest(a) & LIVELY)
        self.assertEqual(a.mode, "sleepy")

    def test_afk_states(self):
        self.assertEqual(choose_ambient(ctx(afk_s=20 * 60)).mode, "asleep")
        self.assertEqual(choose_ambient(ctx(afk_s=6 * 60)).mode, "sleepy")


class MoveBreakTests(unittest.TestCase):
    def test_exercise_during_move_break(self):
        a = choose_ambient(ctx(focus="break", move=True, move_left_s=240))
        self.assertEqual((a.mode, a.wander, a.speed), ("exercise", False, 0.0))
        self.assertEqual(a.rest, EXERCISE_ROUTINE)
        self.assertEqual(a.rotate_s, 20)

    def test_routine_rotates_every_20_seconds_and_covers_all(self):
        a = choose_ambient(ctx(focus="break", move=True, move_left_s=240))
        seen = [rest_animation(a, 0, t) for t in range(0, 20 * len(EXERCISE_ROUTINE), 20)]
        self.assertEqual(seen, list(EXERCISE_ROUTINE))
        self.assertEqual(rest_animation(a, 0, 20 * len(EXERCISE_ROUTINE)), EXERCISE_ROUTINE[0])      # döngü başa sarar

    def test_cooldown_at_the_end_pants_then_calms(self):
        a = choose_ambient(ctx(focus="break", move=True, move_left_s=20))
        self.assertEqual(a.rest, ("tired_pant", "calm_breath"))

    def test_cooldown_order_is_pant_then_calm(self):
        a = choose_ambient(ctx(focus="break", move=True, move_left_s=20))
        self.assertEqual([rest_animation(a, 0, t) for t in (0, 12, 13, 24)], ["tired_pant", "tired_pant", "calm_breath", "calm_breath"])

    def test_reduce_motion_means_no_exercise(self):
        a = choose_ambient(ctx(focus="break", move=True, move_left_s=200, reduce_motion=True))
        self.assertEqual(a.rest, ("idle_stretch",))
        self.assertFalse(all_rest(a) & LIVELY)

    def test_move_break_in_quiet_or_sleep_zone_is_not_exercise(self):
        self.assertEqual(choose_ambient(ctx(focus="break", move=True, quiet=True)).rest, ("sit",))
        self.assertEqual(choose_ambient(ctx(focus="break", move=True, night="due")).rest, ("sleepy", "idle_yawn"))

    def test_move_flag_without_break_is_ignored(self):
        self.assertNotEqual(choose_ambient(ctx(focus="idle", move=True)).mode, "exercise")
        self.assertEqual(choose_ambient(ctx(focus="focus", move=True)).rest, ("working", "sit"))


class PetLifeContextTests(unittest.TestCase):
    """Tur 9b: somurtma, solma, ruh hâli ve mahalle oyunları bağlam kuralları (10 §2, §3, §5, §7)."""

    def test_sulking_only_in_free_contexts(self):
        a = choose_ambient(ctx(sulking=True))
        self.assertEqual((a.mode, a.rest, a.wander), ("sulk", ("sulk_back", "sulk_cheeks"), False))
        for bad in (dict(focus="focus"), dict(quiet=True), dict(night="due"), dict(focus="break", move=True, move_left_s=200)):
            self.assertFalse(all_rest(choose_ambient(ctx(sulking=True, **bad))) & {"sulk_back", "sulk_cheeks"}, bad)
        self.assertNotEqual(choose_ambient(ctx(sulking=True, afk_s=400)).mode, "sulk")           # uzun boştayken küsmez

    def test_wilt_shows_when_free_but_never_while_working_or_exercising(self):
        for level in (1, 2, 3):
            a = choose_ambient(ctx(wilt_level=level))
            self.assertEqual((a.mode, a.rest, a.wander), ("settled", (f"wilt_{level}",), False))
            self.assertEqual(choose_ambient(ctx(focus="break", wilt_level=level)).rest, (f"wilt_{level}",))
            self.assertEqual(choose_ambient(ctx(focus="focus", wilt_level=level)).rest, ("working", "sit"))
            self.assertEqual(choose_ambient(ctx(focus="break", move=True, move_left_s=200, wilt_level=level)).mode, "exercise")
            self.assertEqual(choose_ambient(ctx(quiet=True, wilt_level=level)).rest, ("sit",))
            self.assertEqual(choose_ambient(ctx(night="due", wilt_level=level)).rest, ("sleepy", "idle_yawn"))

    def test_mood_changes_rest_but_calm_and_pet_off_keep_default(self):
        default = choose_ambient(ctx()).rest
        self.assertEqual(choose_ambient(ctx(pet_on=True, pet_mood="calm")).rest, default)
        self.assertEqual(choose_ambient(ctx(pet_on=False, pet_mood="grumpy")).rest, default)         # yaşam kapalıysa eski davranış
        self.assertIn("grumpy", choose_ambient(ctx(pet_on=True, pet_mood="grumpy")).rest)
        self.assertIn("sleepy", choose_ambient(ctx(pet_on=True, pet_mood="sleepy")).rest)
        self.assertIn("curious", choose_ambient(ctx(pet_on=True, pet_mood="curious")).rest)

    def test_hard_day_removes_hum_dance_from_cheerful(self):
        a = choose_ambient(ctx(pet_on=True, pet_mood="cheerful", hard_day=True))
        self.assertNotIn("idle_hum", a.rest)
        self.assertNotIn("idle_dance", a.rest)
        self.assertLessEqual(a.speed, 0.6)

    def test_games_only_in_move_break_and_only_when_culture_on(self):
        with_games = choose_ambient(ctx(focus="break", move=True, move_left_s=200, games=True))
        self.assertEqual(with_games.rest, EXERCISE_ROUTINE + logic.GAME_ROUTINE)
        self.assertEqual(choose_ambient(ctx(focus="break", move=True, move_left_s=200, games=False)).rest, EXERCISE_ROUTINE)
        self.assertFalse(all_rest(choose_ambient(ctx(games=True))) & set(logic.GAME_ROUTINE))
        self.assertFalse(all_rest(choose_ambient(ctx(focus="focus", games=True))) & set(logic.GAME_ROUTINE))
        self.assertFalse(all_rest(choose_ambient(ctx(focus="break", move=True, move_left_s=10, games=True))) & set(logic.GAME_ROUTINE))

    def test_every_life_name_exists_in_manifest_and_cues(self):
        names = set(logic.GAME_ROUTINE) | {"sulk_back", "sulk_cheeks", "wilt_1", "wilt_2", "wilt_3"}
        for cue in ("drink_tea", "eat_simit", "sip_ayran", "crack_seeds", "shiver", "recover_perk", "sulk_end", "sulk_pet"):
            names |= set(CUES[cue])
        self.assertEqual(names - set(MANIFEST), set())


class RestAnimationCompatTests(unittest.TestCase):
    def test_default_rotation_is_three_minutes(self):
        a = choose_ambient(ctx())
        self.assertEqual(rest_animation(a, 0), a.rest[0])
        self.assertEqual(rest_animation(a, 2), a.rest[0])
        self.assertEqual(rest_animation(a, 3), a.rest[1])
        self.assertEqual(rest_animation(a, 3 * len(a.rest)), a.rest[0])

    def test_step_interval(self):
        self.assertEqual(step_interval_ms(False, "free", False), 80)
        self.assertEqual(step_interval_ms(True, "free", False), 500)             # gizliyken seyrek
        self.assertEqual(step_interval_ms(False, "asleep", False), 160)
        self.assertEqual(step_interval_ms(True, "asleep", True), 80)             # sürüklerken her zaman akıcı


class ManifestConsistencyTests(unittest.TestCase):
    def test_every_name_used_by_logic_exists(self):
        names = set()
        for c in (ctx(), ctx(focus="focus"), ctx(focus="break"), ctx(focus="break", move=True, move_left_s=200),
                  ctx(focus="break", move=True, move_left_s=10), ctx(focus="break", move=True, reduce_motion=True),
                  ctx(night="due"), ctx(night="pre"), ctx(quiet=True), ctx(hard_day=True), ctx(afk_s=400), ctx(afk_s=1200),
                  ctx(hour=8), ctx(focus="break", hard_day=True)):
            names |= all_rest(choose_ambient(c))
        for cue in CUES.values():
            names |= set(cue)
        names |= set(EXERCISE_ROUTINE)
        self.assertEqual(names - set(MANIFEST), set())

    def test_negative_emotions_always_recover(self):
        """09 §10: negatif duygu (scared, cry) kendi toparlanma animasyonuyla biter; kalıcı etki yok."""
        self.assertEqual(CUES["scared"][-1], "calm_breath")
        self.assertEqual(CUES["cry"][-1], "calm_breath_closed")
        self.assertEqual(CUES["grumpy"][-1], "calm_breath")
        for name in ("scared", "cry", "grumpy"):
            self.assertGreaterEqual(len(CUES[name]), 2)


class RandomScanTests(unittest.TestCase):
    def test_100k_random_contexts_have_no_error_and_no_forbidden_pair(self):
        rnd = random.Random(20261129)
        checked = 0
        for _ in range(100_000):
            c = {"hour": rnd.randrange(24), "wake_hour": rnd.randrange(24), "focus": rnd.choice(("idle", "focus", "break")),
                 "afk_s": rnd.choice((0, 0, 100, 400, 1000, 5000)), "night": rnd.choice(("none", "evening", "pre", "due")),
                 "quiet": rnd.random() < 0.1, "hard_day": rnd.random() < 0.3, "move": rnd.random() < 0.4,
                 "move_left_s": rnd.choice((5, 20, 26, 100, 300, 999)), "reduce_motion": rnd.random() < 0.2,
                 "sulking": rnd.random() < 0.15, "wilt_level": rnd.choice((0, 0, 1, 2, 3)), "pet_on": rnd.random() < 0.7,
                 "pet_mood": rnd.choice(("cheerful", "calm", "curious", "sleepy", "grumpy", "sad", "sulky")),
                 "games": rnd.random() < 0.5}
            a = choose_ambient(c)
            rest = all_rest(a)
            self.assertTrue(rest and rest <= set(MANIFEST), c)
            self.assertGreater(a.rotate_s, 0)
            for t in (0, 7, 19, 20, 61):
                self.assertIn(rest_animation(a, rnd.randrange(1440), t), rest)
            wilted = any(x.startswith("wilt_") for x in rest)
            sulky = bool(rest & {"sulk_back", "sulk_cheeks"})
            if c["quiet"]:
                self.assertEqual(a.rest, ("sit",), c)
            elif c["night"] == "due":
                self.assertFalse(rest & (LIVELY | {"wave"}), c)
            elif c["focus"] == "focus":
                self.assertTrue(rest <= FOCUS_ANIMS, c)
            else:
                if c["hard_day"]:
                    self.assertNotIn("idle_dance", rest, c)
                if c["focus"] != "break" or not c["move"]:
                    self.assertFalse(rest & set(EXERCISE_ROUTINE), c)       # egzersiz yalnızca hareket molasında
                    self.assertFalse(rest & set(logic.GAME_ROUTINE), c)     # mahalle oyunları yalnızca hareket molasında
            if c["quiet"] or c["night"] == "due" or c["focus"] == "focus":
                self.assertFalse(wilted or sulky, c)                       # odakta/sessizde/uyku bölgesinde solma ve küsme görünmez
            if c["focus"] == "break" and c["move"]:
                self.assertFalse(wilted or sulky, c)
            if sulky:
                self.assertTrue(c["sulking"] and c["afk_s"] < 300, c)
            checked += 1
        self.assertEqual(checked, 100_000)


if __name__ == "__main__":
    unittest.main()
