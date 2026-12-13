import unittest

from pera.mascot.body import FOOT_RATIO, PetBody
from pera.mascot.logic import choose_ambient, rest_animation, transition
from pera.mascot.rails import (Rail, choose_adjacent_rail, find_contact_rail, find_landing_rail,
                               gravity_step, merge_rails, subtract_occluded_segments)

SIZE = 132
BOUNDS = (0, 0, 1920, 1040)


def settle(body, seconds=3.0, **kw):
    kw.setdefault("wander", False)
    kw.setdefault("speed", 1.0)
    for _ in range(int(seconds * 60)):
        body.update(1 / 60, **kw)


class RailTests(unittest.TestCase):
    def test_subtract_keeps_both_exposed_segments(self):
        self.assertEqual(subtract_occluded_segments(0, 100, [(40, 60)]), [(0, 40), (60, 100)])

    def test_merge_keeps_levels_separate(self):
        out = merge_rails([Rail(0, 100, 100), Rail(90, 200, 102), Rail(0, 200, 300)])
        self.assertEqual(len(out), 2)

    def test_adjacent_rail_unreachable_when_too_far(self):
        cur = Rail(0, 400, 500)
        far = Rail(1200, 1600, 500)
        self.assertIsNone(choose_adjacent_rail(cur, [far], center_x=200, sprite_width=SIZE))

    def test_gravity_terminal_velocity(self):
        v = 0.0
        for _ in range(200):
            v, _ = gravity_step(v, 0.05)
        self.assertEqual(v, 1450.0)

    def test_landing_ignores_surface_above(self):
        r = Rail(0, 500, 100)
        self.assertIsNone(find_landing_rail([r], previous_foot_y=200, next_foot_y=260, center_x=250, sprite_width=SIZE))

    def test_contact_needs_overlap(self):
        r = Rail(0, 100, 300)
        self.assertIsNone(find_contact_rail([r], foot_y=300, center_x=900, sprite_width=SIZE))


class BodyTests(unittest.TestCase):
    def test_falls_to_floor_without_rails(self):
        b = PetBody(SIZE, BOUNDS)
        b.cx, b.foot = 900, 100
        settle(b)
        self.assertEqual(b.state, "rest")
        self.assertEqual(int(b.foot), 1040)

    def test_lands_on_window_ledge(self):
        b = PetBody(SIZE, BOUNDS)
        b.set_rails([Rail(600, 1200, 500)])
        b.cx, b.foot = 900, 100
        settle(b)
        self.assertEqual(int(b.foot), 500)

    def test_walks_only_within_rail(self):
        b = PetBody(SIZE, BOUNDS)
        rail = Rail(600, 1200, 500)
        b.set_rails([rail])
        b.place_on(rail, 900)
        xs = []
        for _ in range(60 * 60):
            b.update(1 / 60, wander=True, speed=1.0)
            xs.append(b.cx)
        self.assertGreater(max(xs) - min(xs), 50)
        self.assertGreaterEqual(min(xs), 600 + SIZE / 2)
        self.assertLessEqual(max(xs), 1200 - SIZE / 2)

    def test_no_wandering_when_disabled_or_reduced_motion(self):
        b = PetBody(SIZE, BOUNDS)
        rail = Rail(600, 1200, 500)
        b.set_rails([rail]); b.place_on(rail, 900)
        for kw in ({"wander": False}, {"wander": True, "reduced_motion": True}):
            for _ in range(60 * 30):
                b.update(1 / 60, speed=1.0, **kw)
            self.assertEqual(b.cx, 900)

    def test_falls_when_window_disappears_after_grace(self):
        b = PetBody(SIZE, BOUNDS)
        rail = Rail(600, 1200, 500)
        b.set_rails([rail]); b.place_on(rail, 900)
        b.set_rails([])
        for _ in range(20):
            b.update(1 / 60, wander=False, speed=1.0)
        self.assertEqual(b.state, "rest")          # tek taramalık eksikliğe tolerans
        settle(b, 2.0)
        self.assertEqual(int(b.foot), 1040)

    def test_follows_window_that_moved_slightly(self):
        b = PetBody(SIZE, BOUNDS)
        b.set_rails([Rail(600, 1200, 500)]); b.place_on(b.rails[0], 900)
        b.set_rails([Rail(610, 1210, 520)])
        self.assertEqual(int(b.foot), 520)

    def test_release_near_ledge_lands_else_falls(self):
        b = PetBody(SIZE, BOUNDS)
        b.set_rails([Rail(600, 1200, 500)])
        b.begin_drag(900, 300, 0.0)
        b.drag_to(900, 500 - SIZE * FOOT_RATIO + b._grab_off[1], 0.5)      # sprite ayakları raya iner (imleç basış noktasında kalır)
        self.assertEqual(b.release(0.6), "land")
        b.begin_drag(900, 100, 1.0)
        b.drag_to(900, 120, 1.5)
        self.assertEqual(b.release(1.6), "throw")

    def test_hops_to_adjacent_ledge(self):
        b = PetBody(SIZE, BOUNDS)
        low, high = Rail(100, 700, 600), Rail(560, 1160, 480)
        b.set_rails([low, high]); b.place_on(low, 400)
        seen = set()
        for _ in range(60 * 120):
            b.update(1 / 60, wander=True, speed=1.0)
            if b.rail: seen.add(b.rail.y)
        self.assertEqual(seen, {600, 480})


class LogicTests(unittest.TestCase):
    def ctx(self, **kw):
        base = {"hour": 14, "wake_hour": 7, "focus": "idle", "afk_s": 0, "night": "none", "quiet": False}
        base.update(kw)
        return base

    def test_priorities(self):
        self.assertEqual(choose_ambient(self.ctx(quiet=True)).mode, "settled")
        self.assertEqual(choose_ambient(self.ctx(night="due", focus="focus")).mode, "alert")
        self.assertFalse(choose_ambient(self.ctx(focus="focus")).wander)
        self.assertTrue(choose_ambient(self.ctx(focus="break")).wander)
        self.assertEqual(choose_ambient(self.ctx(afk_s=1200)).mode, "asleep")
        self.assertEqual(choose_ambient(self.ctx(night="pre")).mode, "sleepy")
        self.assertEqual(choose_ambient(self.ctx(hour=8)).rest[0], "idle_stretch")

    def test_rest_animation_is_deterministic(self):
        a = choose_ambient(self.ctx())
        self.assertEqual(rest_animation(a, 100), rest_animation(a, 101))
        self.assertNotEqual(rest_animation(a, 0), rest_animation(a, 3))

    def test_transitions(self):
        self.assertEqual(transition("free", "asleep"), "fall_asleep")
        self.assertEqual(transition("asleep", "free"), "wake_up")
        self.assertIsNone(transition("free", "free"))

    def test_sprite_manifest_and_png_assets_are_complete(self):
        import json
        import struct
        from pathlib import Path
        root = Path(__file__).resolve().parents[1] / "assets" / "pear" / "sprites"
        data = json.loads((root / "manifest.json").read_text(encoding="utf-8"))["anims"]
        self.assertEqual(len(data), 119)                  # 73 mevcut + 46 yeni (4.16.1, K-24/K-26/K-27)
        for name, meta in data.items():
            path = root / f"{name}.png"
            self.assertTrue(path.is_file(), name)
            with path.open("rb") as fh:
                header = fh.read(24)
            self.assertEqual(header[:8], b"\x89PNG\r\n\x1a\n", name)
            width, height = struct.unpack(">II", header[16:24])
            self.assertGreaterEqual(width, int(meta.get("frame_w", 96)) * int(meta["frames"]), name)
            self.assertGreaterEqual(height, 96, name)
        listed = {p.stem for p in root.glob("*.png")}
        self.assertEqual(listed - set(data), set(), "manifestte olmayan şerit PNG")

    def test_new_pear_animations_and_props_are_present(self):
        import json
        import struct
        from pathlib import Path
        pear = Path(__file__).resolve().parents[1] / "assets" / "pear"
        data = json.loads((pear / "sprites" / "manifest.json").read_text(encoding="utf-8"))["anims"]
        for name in ("ex_jack", "ex_tuck", "ex_squat", "ex_arms", "ex_bend", "ex_curl", "ex_neck", "drink_water", "calm_breath",
                     "calm_breath_closed", "working_glasses", "held_body", "held_body_l", "held_body_r", "push_walk_l", "push_walk_r",
                     "desk_nod", "beckon", "giggle", "proud", "nudge", "excited", "awe", "scared", "cry", "love", "determined",
                     "impatient", "tired_pant", "laugh", "drink_tea", "eat_simit", "sip_ayran", "crack_seeds", "shiver",
                     "sulk_back", "sulk_cheeks", "wilt_1", "wilt_2", "wilt_3", "recover_perk", "peek_bottom", "peek_left",
                     "peek_right", "play_hopscotch_scene", "play_rope_scene"):
            self.assertIn(name, data)
        self.assertEqual(data["held_body"]["hold"], [48, 60])                     # gövdeden tutma noktası (09 §2)
        self.assertEqual({data[n]["frame_w"] for n in ("play_hopscotch_scene", "play_rope_scene")}, {128})
        self.assertTrue(all("frame_w" not in m for n, m in data.items() if not n.startswith("play_")))
        self.assertEqual(data["calm_breath"]["frames"], 120)                        # 4 sn al + 6 sn ver, 12 fps
        props = pear / "props"
        names = {p.stem for p in props.glob("*.png")}
        self.assertTrue({"desk_front", "chair_back", "book", "mat", "dust_front", "dust_back", "dust_streak", "sweat", "sparkle",
                         "dumbbell", "bottle", "mug_steam", "lamp", "tea_set", "simit_0", "ayran_glass", "hopscotch"} <= names)
        for path in props.glob("*.png"):
            header = path.read_bytes()[:24]
            self.assertEqual(header[:8], b"\x89PNG\r\n\x1a\n", path.name)
            width, height = struct.unpack(">II", header[16:24])
            self.assertGreater(width * height, 0, path.name)

    def test_new_animations_are_not_used_by_ambient_logic_yet(self):
        """Yeni assetler Tur 9–12'de bağlanır; o zamana kadar mevcut davranış değişmez (bağlam mantığı yeni adı seçmez)."""
        import json
        from pera.mascot import logic
        with open("assets/pear/sprites/manifest.json", encoding="utf-8") as fh:
            names = set(json.load(fh)["anims"])
        new = {n for n in names if n.startswith(("ex_", "wilt_", "peek_", "play_", "held_", "sulk_"))}
        used = {a for c in (self.ctx(), self.ctx(quiet=True), self.ctx(night="due"), self.ctx(focus="focus"), self.ctx(focus="break"),
                            self.ctx(afk_s=1200), self.ctx(night="pre"), self.ctx(hour=8)) for a in choose_ambient(c).rest}
        for cue in logic.CUES.values():
            used |= set(cue)
        self.assertEqual(used & new, set())

    def test_all_animation_names_exist_in_manifest(self):
        import json
        from pera.mascot import logic
        with open("assets/pear/sprites/manifest.json", encoding="utf-8") as fh:
            names = set(json.load(fh)["anims"])
        used = {a for c in (self.ctx(), self.ctx(quiet=True), self.ctx(night="due"), self.ctx(focus="focus"),
                            self.ctx(focus="break"), self.ctx(afk_s=1200), self.ctx(afk_s=400),
                            self.ctx(night="pre"), self.ctx(hour=8)) for a in choose_ambient(c).rest}
        for cue in logic.CUES.values(): used |= set(cue)
        used |= {"fall_asleep", "wake_up", "walk", "land_soft", "land_hard", "jump_air", "dragged", "thrown", "fall"}
        self.assertEqual(used - names, set())


if __name__ == "__main__":
    unittest.main()
