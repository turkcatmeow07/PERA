"""Masa kurma ritüeli (T11.6): durum makinesi, zaman çizelgesi, sahne sınırları, yerleşim (saf mantık)."""
from __future__ import annotations

import unittest

from pera.mascot import ritual as r

FOCUS_ANIMS = {"push_walk_r", "push_walk_l", "idle", "jump_air", "working", "working_glasses", "run", "walk"}   # K-26: odakta duygu/tepki yok
REACT_ANIMS = set(r.REACT_ANIMS)                       # tek istisna (K-35): kullanıcı tıklarsa rahatsız etme tepkisi


def run(director: r.Director, want: str, start: float, end: float, reduce: bool = False, step: float = 0.02, edge: float = r.CANVAS_W):
    """Zamanı ilerlet; her adımın sahnesini döndür."""
    out, t = [], start
    while t <= end + 1e-9:
        out.append((t, director.update(t, want, reduce, edge)))
        t += step
    return out


def settled(want: str = "seated") -> r.Director:
    d = r.Director()
    d.update(0.0, want, True)           # hareketi azalt: hazır sahne
    return d


class WantStateTests(unittest.TestCase):
    def test_table(self):
        self.assertEqual(r.want_state({"focus": "focus"}, True), "seated")
        self.assertEqual(r.want_state({"focus": "break", "move": True}, True), "away")
        self.assertEqual(r.want_state({"focus": "break", "move": False}, True), "none")     # son/normal mola: masa kalkar
        self.assertEqual(r.want_state({"focus": "idle"}, True), "none")
        self.assertEqual(r.want_state({}, True), "none")
        self.assertEqual(r.want_state({"focus": "focus"}, False), "none")                   # ayar kapalı


class TimelineTests(unittest.TestCase):
    def test_durations_within_limit(self):
        for dur in (r.ENTER_DUR, r.LEAVE_DUR, r.LEAVE_AWAY_DUR):
            self.assertLessEqual(dur, r.MAX_RITUAL_S)
        self.assertLessEqual(r.ENTER_DUR, 14.0)
        self.assertGreater(r.ENTER_DUR, 8.0)                           # "tak diye" değil: dışarı çıkıp masayı getirir

    def test_enter_flow_ends_seated(self):
        d = r.Director()
        frames = run(d, "seated", 100.0, 100.0 + r.ENTER_DUR + 0.5)
        states = [f.state for _, f in frames]
        self.assertEqual(states[0], "entering")
        self.assertEqual(states[-1], "seated")
        self.assertEqual(d.state, "seated")
        self.assertEqual(frames[-1][1].pear.anim, "working_glasses")
        self.assertEqual(frames[-1][1].pear.x, r.SEAT_X)

    def test_enter_sequence_order(self):
        d = r.Director()
        anims = []
        for _, f in run(d, "seated", 0.0, r.ENTER_DUR + 0.2):
            if not anims or anims[-1] != f.pear.anim:
                anims.append(f.pear.anim)
        self.assertEqual(anims, ["idle", "run", "idle", "push_walk_l", "idle", "jump_air", "working", "working_glasses"])

    def test_enter_fades_in_and_chair_drops_then_book_opens(self):
        d = r.Director()
        frames = [f for _, f in run(d, "seated", 0.0, r.ENTER_DUR)]
        self.assertEqual(frames[0].pear.alpha, 0.0)                     # yumuşak giriş
        self.assertEqual(frames[25].pear.alpha, 1.0)
        chair_y = [next(l.y for l in f.layers if l.name == "chair_back") for f in frames if any(l.name == "chair_back" for l in f.layers)]
        self.assertLess(chair_y[0], 0)                                  # yukarıdan başlar
        self.assertEqual(chair_y[-1], 0)                                # yerine oturur
        book = [next(l.frame for l in f.layers if l.name == "book") for f in frames if any(l.name == "book" for l in f.layers)]
        self.assertEqual(book[0], 0)
        self.assertEqual(book[-1], 2)                                   # kitap açıldı
        self.assertEqual(sorted(set(book)), [0, 1, 2])

    def test_seated_uses_only_working_glasses(self):
        d = settled()
        for _, f in run(d, "seated", 1.0, 30.0, reduce=False, step=0.5):
            self.assertEqual(f.state, "seated")
            self.assertEqual(f.pear.anim, "working_glasses")

    def test_only_focus_animations_during_focus_flows(self):
        for want_chain in (("seated",), ("seated", "away", "seated", "none")):
            d, t = r.Director(), 0.0
            for want in want_chain:
                for _, f in run(d, want, t, t + 12.0):
                    if f is not None and f.pear.anim is not None and f.state != "away":
                        self.assertIn(f.pear.anim, FOCUS_ANIMS, f.state)
                t += 12.0

    def test_move_break_keeps_desk_pear_beside_it(self):
        d = r.Director()
        run(d, "seated", 0.0, r.ENTER_DUR + 0.1)
        t0 = r.ENTER_DUR + 1.0
        frames = run(d, "away", t0, t0 + r.LEAVE_SHORT_DUR + 0.5)
        self.assertEqual(frames[0][1].state, "leaving_short")
        last = frames[-1][1]
        self.assertEqual(last.state, "away")
        self.assertIsNone(last.pear.anim)                               # egzersizi pencere seçer
        self.assertEqual(last.pear.x, r.LEFT_SPOT)
        names = {l.name for l in last.layers}
        self.assertTrue({"desk_front", "chair_back", "book", "mat"} <= names)     # masa kalır, mat serilir
        # gözlük çıkar: çıkışın başında `working` + parıltı
        self.assertEqual(frames[0][1].pear.anim, "working")
        self.assertTrue(any(l.name == "sparkle" for l in frames[5][1].layers))
        # inerken Pear sola bakar
        hop_frames = [f for _, f in frames if f.pear.anim == "jump_air"]
        self.assertTrue(hop_frames and all(f.pear.mirrored for f in hop_frames))

    def test_return_to_desk_puts_glasses_back(self):
        d = r.Director()
        run(d, "seated", 0.0, r.ENTER_DUR + 0.5)
        run(d, "away", 12.0, 14.0)
        self.assertEqual(d.state, "away")
        frames = run(d, "seated", 20.0, 20.0 + r.RETURN_SHORT_DUR + 0.3)
        self.assertEqual(frames[0][1].state, "returning_short")
        self.assertEqual(frames[-1][1].state, "seated")
        self.assertEqual(frames[-1][1].pear.anim, "working_glasses")
        self.assertEqual(frames[-1][1].pear.x, r.SEAT_X)

    def test_full_exit_only_when_session_ends(self):
        d = r.Director()
        run(d, "seated", 0.0, r.ENTER_DUR + 0.5)
        run(d, "away", 12.0, 14.0)
        frames = run(d, "none", 30.0, 30.0 + r.LEAVE_AWAY_DUR + 0.3)
        self.assertEqual(frames[0][1].state, "leaving")
        self.assertIsNone(frames[-1][1])                                 # ritüel bitti, sahne yok
        self.assertEqual(d.state, "none")
        # hareket molası içinde 'leaving' hiç oynamaz
        d2 = r.Director()
        run(d2, "seated", 0.0, r.ENTER_DUR + 0.5)
        states = {f.state for _, f in run(d2, "away", 12.0, 25.0) if f}
        self.assertNotIn("leaving", states)

    def test_full_exit_from_seated_sequence(self):
        d = r.Director()
        run(d, "seated", 0.0, r.ENTER_DUR + 0.5)
        anims = []
        for _, f in run(d, "none", 12.0, 12.0 + r.LEAVE_DUR + 0.3):
            if f and (not anims or anims[-1] != f.pear.anim):
                anims.append(f.pear.anim)
        self.assertEqual(anims, ["working", "jump_air", "idle", "push_walk_l"])
        self.assertEqual(d.state, "none")

    def test_exit_closes_book_and_lifts_chair(self):
        d = r.Director()
        run(d, "seated", 0.0, r.ENTER_DUR + 0.5)
        frames = [f for _, f in run(d, "none", 12.0, 12.0 + r.LEAVE_DUR - 0.05) if f]
        book = [next(l.frame for l in f.layers if l.name == "book") for f in frames]
        self.assertEqual(book[0], 2)
        self.assertEqual(book[-1], 0)
        chair = [next((l for l in f.layers if l.name == "chair_back"), None) for f in frames]
        self.assertTrue(any(c is not None and c.y < 0 for c in chair))   # sandalye kalkar
        self.assertIsNone(chair[-1])

    def test_new_focus_during_exit_builds_again(self):
        d = r.Director()
        run(d, "seated", 0.0, r.ENTER_DUR + 0.5)
        run(d, "none", 12.0, 13.0)
        self.assertEqual(d.state, "leaving")
        frames = run(d, "seated", 13.0, 13.0 + r.LEAVE_DUR + 0.3)
        self.assertEqual(frames[-1][1].state, "entering")                # çıkış bitti, yeni oturum için yeniden kurulur

    def test_skip_finishes_transition(self):
        d = r.Director()
        d.update(0.0, "seated", False)
        self.assertTrue(d.transitional)
        d.skip()
        f = d.update(0.2, "seated", False)
        self.assertEqual(f.state, "seated")
        d2 = settled()
        d2.skip()                                                        # kararlı durumda etkisiz
        self.assertEqual(d2.state, "seated")

    def test_reduce_motion_is_static_and_instant(self):
        d = r.Director()
        f = d.update(0.0, "seated", True)
        self.assertEqual((f.state, f.pear.anim, f.pear.alpha), ("seated", "working_glasses", 1.0))
        f = d.update(1.0, "away", True)
        self.assertEqual(f.state, "away")
        f = d.update(2.0, "seated", True)
        self.assertEqual(f.state, "seated")
        self.assertIsNone(d.update(3.0, "none", True))
        self.assertEqual(d.state, "none")

    def test_reduce_motion_toggled_mid_ritual_finishes(self):
        d = r.Director()
        d.update(0.0, "seated", False)
        f = d.update(0.5, "seated", True)
        self.assertEqual(f.state, "seated")

    def test_long_hidden_gap_fast_forwards(self):
        d = r.Director()
        d.update(0.0, "seated", False)
        f = d.update(500.0, "seated", False)                             # uzun süre gizli kaldı
        self.assertEqual(f.state, "seated")

    def test_no_want_no_scene(self):
        d = r.Director()
        self.assertIsNone(d.update(0.0, "none", False))
        self.assertIsNone(d.update(1.0, "away", False))                  # masa kurulmadan hareket molası: ritüel yok
        self.assertFalse(d.active)


class BoundsTests(unittest.TestCase):
    def all_frames(self):
        d = r.Director()
        out = [f for _, f in run(d, "seated", 0.0, r.ENTER_DUR + 2.0)]
        out += [f for _, f in run(d, "away", 14.0, 14.0 + r.LEAVE_SHORT_DUR + 2.0)]
        out += [f for _, f in run(d, "seated", 20.0, 20.0 + r.RETURN_SHORT_DUR + 1.0)]
        out += [f for _, f in run(d, "none", 30.0, 30.0 + r.LEAVE_DUR + 0.2) if f]
        d = r.Director()
        run(d, "seated", 0.0, r.ENTER_DUR + 0.5)
        run(d, "away", 12.0, 15.0)
        out += [f for _, f in run(d, "none", 20.0, 20.0 + r.LEAVE_AWAY_DUR + 0.2) if f]
        return out

    def test_pear_and_props_stay_inside_canvas(self):
        for f in self.all_frames():
            p = f.pear
            fetch = f.state == "entering" and (p.anim in ("run", "walk", "push_walk_l") or p.x > r.CANVAS_W - r.BODY_HI)   # ekran dışından getirme: tuval sağ ucunu aşar (bilerek)
            self.assertGreaterEqual(p.x + r.BODY_LO, 0, f"{f.state} {p}")
            if not fetch:
                self.assertLessEqual(p.x + r.BODY_HI, r.CANVAS_W, f"{f.state} {p}")
            self.assertGreaterEqual(r.HEAD + p.y, 0, f"{f.state} sıçrama tuval dışına çıktı: {p}")
            for l in f.layers:
                if fetch:
                    continue
                if l.name in ("desk_front", "chair_back", "book"):
                    self.assertGreaterEqual(l.x + 12, 0)
                    self.assertLessEqual(l.x + 116, r.CANVAS_W)
                    self.assertGreaterEqual(r.HEAD + l.y, -1, f"{l}")
                self.assertTrue(0.0 <= l.alpha <= 1.0 and 0.0 <= p.alpha <= 1.0)

    def test_pear_stays_in_front_of_pushed_desk_and_behind_seated_desk(self):
        d = r.Director()
        pushing = next(f for _, f in run(d, "seated", 0.0, r.ENTER_DUR) if f.pear.anim == "push_walk_l")
        self.assertLess(next(l.z for l in pushing.layers if l.name == "desk_front"), 0)      # itilen masa Pear'ın arkasında
        seated = run(d, "seated", 20.0, 20.0)[0][1]
        self.assertGreater(next(l.z for l in seated.layers if l.name == "desk_front"), 0)    # oturunca masa Pear'ın önünde
        self.assertLess(next(l.z for l in seated.layers if l.name == "chair_back"), 0)

    def test_multi_frame_props_stay_in_range(self):
        for f in self.all_frames():
            for l in f.layers:
                self.assertLess(l.frame, r.MULTI_FRAME.get(l.name, 1))


class SiteTests(unittest.TestCase):
    AREA = (0, 0, 1920, 1040)

    def test_right_corner_stage_left_of_widget(self):
        widget = (1920 - 16 - 396, 1040 - 16 - 160, 1920 - 16, 1040 - 16)
        s = r.plan_site([self.AREA], widget, "br", 1.375, 1700)
        self.assertFalse(s.mirrored)
        self.assertEqual(s.left + s.width, widget[0] - 8)
        self.assertEqual(s.floor_y, 1040)
        self.assertGreaterEqual(s.left, 0)

    def test_left_corner_mirrors_to_widget_right(self):
        widget = (16, 1040 - 16 - 160, 16 + 396, 1040 - 16)
        s = r.plan_site([self.AREA], widget, "bl", 1.375, 200)
        self.assertTrue(s.mirrored)
        self.assertEqual(s.left, widget[2] + 8)

    def test_top_corner_stage_stays_on_floor(self):
        widget = (1920 - 16 - 396, 16, 1920 - 16, 16 + 160)
        s = r.plan_site([self.AREA], widget, "tr", 1.0, 100)
        self.assertEqual(s.floor_y, 1040)
        self.assertEqual(s.top + s.height, 1040 + round(7 * 1.0))

    def test_no_widget_uses_bottom_right(self):
        s = r.plan_site([self.AREA], None, None, 1.0, 100)
        self.assertEqual(s.left + s.width, 1920 - 16)
        self.assertFalse(s.mirrored)

    def test_stage_never_leaves_work_area(self):
        for corner, widget in (("br", (200, 900, 500, 1000)), ("bl", (1700, 900, 1900, 1000))):
            for scale in (0.65, 1.0, 1.5, 3.0):
                s = r.plan_site([self.AREA], widget, corner, scale, 960)
                if s.width <= 1920:
                    self.assertGreaterEqual(s.left, 0)
                    self.assertLessEqual(s.left + s.width, 1920)

    def test_second_monitor_picked_by_widget(self):
        areas = [self.AREA, (1920, 0, 3840, 1080)]
        widget = (3840 - 16 - 300, 1080 - 16 - 120, 3840 - 16, 1080 - 16)
        s = r.plan_site(areas, widget, "br", 1.0, 100)
        self.assertEqual(s.area, areas[1])
        self.assertEqual(s.floor_y, 1080)
        self.assertGreaterEqual(s.left, 1920)

    def test_no_areas(self):
        self.assertIsNone(r.plan_site([], None, None, 1.0, 0))

    def test_canvas_to_screen_x(self):
        s = r.plan_site([self.AREA], (1500, 900, 1800, 1000), "br", 2.0, 100)
        self.assertEqual(r.canvas_to_screen_x(s, 0), s.left)
        m = r.plan_site([self.AREA], (100, 900, 400, 1000), "bl", 2.0, 100)
        self.assertEqual(r.canvas_to_screen_x(m, 0), m.left + r.CANVAS_W * 2.0)    # aynalı: tuvalin sol ucu ekranın sağ ucu


class SeatLiftTests(unittest.TestCase):
    """Sandalyede oturan Pear ayakta duran Pear'dan yüksektedir (K-35)."""

    def test_seated_poses_are_lifted(self):
        d = settled()
        f = d.update(1.0, "seated", True)
        self.assertEqual(f.pear.y, -r.SEAT_LIFT)
        d = r.Director()
        for t, f in run(d, "seated", 0.0, r.ENTER_DUR + 1.0):
            if f.pear.anim in ("working", "working_glasses"):
                self.assertEqual(f.pear.y, -r.SEAT_LIFT, f"{t}")

    def test_hop_endpoints(self):
        x, y = r.hop(0.0, 0.0, 10.0, y1=-r.SEAT_LIFT)
        self.assertEqual(y, 0.0)
        x, y = r.hop(1.0, 0.0, 10.0, y1=-r.SEAT_LIFT)
        self.assertEqual((x, y), (10.0, -r.SEAT_LIFT))

    def test_standing_poses_stay_on_floor(self):
        d = r.Director()
        for _, f in run(d, "seated", 0.0, r.ENTER_DUR):
            if f.pear.anim in ("push_walk_l", "run", "walk", "idle"):
                self.assertEqual(f.pear.y, 0.0, f.pear)

    def test_head_fits_canvas_when_lifted(self):
        d = r.Director()
        for _, f in run(d, "seated", 0.0, r.ENTER_DUR + 1.0):
            self.assertGreaterEqual(r.HEAD + f.pear.y, 0)


class FetchTests(unittest.TestCase):
    """Giriş: Pear ekran dışına çıkar, masayı iterek getirir (K-35)."""

    EDGE = 480.0

    def frames(self):
        return [f for _, f in run(r.Director(), "seated", 0.0, r.ENTER_DUR + 0.1, edge=self.EDGE)]

    def test_pear_leaves_through_edge_then_desk_comes_in(self):
        fr = self.frames()
        hidden = [f for f in fr if f.pear.x >= self.EDGE and not f.layers]
        self.assertTrue(hidden, "Pear tamamen ekran dışında kalmalı")           # masayı almaya gittiği an
        first_desk = next(f for f in fr if any(l.name == "desk_front" for l in f.layers))
        desk = next(l for l in first_desk.layers if l.name == "desk_front")
        self.assertGreaterEqual(desk.x, self.EDGE)                               # masa kenarın dışından başlar
        self.assertGreaterEqual(first_desk.pear.x, self.EDGE)
        self.assertEqual(first_desk.pear.anim, "push_walk_l")
        end = fr[-1]
        self.assertEqual(end.state, "seated")

    def test_pear_always_with_desk_while_pushing(self):
        for f in self.frames():
            if f.pear.anim == "push_walk_l":
                d = next(l for l in f.layers if l.name == "desk_front")
                self.assertAlmostEqual(f.pear.x - d.x, r.PUSH_OUT_DX, places=6)   # eller masaya değer
                self.assertLess(d.z, 0)

    def test_desk_ends_at_final_spot(self):
        d = next(l for l in self.frames()[-1].layers if l.name == "desk_front")
        self.assertEqual(d.x, r.DX_FINAL)

    def test_total_within_limit_and_click_skips(self):
        self.assertLessEqual(r.ENTER_DUR, r.MAX_RITUAL_S)
        d = r.Director()
        d.update(0.0, "seated", False, self.EDGE)
        d.skip()
        self.assertEqual(d.update(0.1, "seated", False, self.EDGE).state, "seated")

    def test_narrow_edge_fades_instead_of_cutting(self):
        for _, f in run(r.Director(), "seated", 0.0, r.ENTER_DUR):
            if f.state == "entering" and f.pear.x > r.CANVAS_W:
                self.assertLess(f.pear.alpha, 1.0 + 1e-9)


class BotherTests(unittest.TestCase):
    """Odakta masadaki Pear'a tıklama: rahatsız etme tepkisi (K-35)."""

    def seated(self):
        d = settled()
        d.update(1.0, "seated", False)
        self.assertEqual(d.state, "seated")
        return d

    def test_escalation_and_cap(self):
        d = self.seated()
        got, t = [], 10.0
        for _ in range(5):
            got.append(d.bother(t))
            t += r.REACT_DUR + r.GLASSES + 0.1
            d.update(t, "seated", False)
        self.assertEqual(got, ["impatient", "grumpy", "sulk_back", "sulk_back", "sulk_back"])    # 3. basamakta durur

    def test_window_resets_counter(self):
        d = self.seated()
        self.assertEqual(d.bother(10.0), "impatient")
        d.update(10.0 + r.REACT_DUR + r.GLASSES + 0.1, "seated", False)
        self.assertEqual(d.bother(10.0 + r.REACT_WINDOW + 1.0), "impatient")

    def test_clicks_during_reaction_ignored(self):
        d = self.seated()
        self.assertEqual(d.bother(10.0), "impatient")
        self.assertIsNone(d.bother(10.5))
        self.assertIsNone(d.bother(10.0 + r.REACT_DUR + 0.2))              # gözlük takılırken de yok sayılır

    def test_frames_reaction_then_glasses_back(self):
        d = self.seated()
        d.bother(10.0)
        f = d.update(10.5, "seated", False)
        self.assertEqual((f.state, f.pear.anim, f.pear.y), ("seated", "impatient", -r.SEAT_LIFT))
        f = d.update(10.0 + r.REACT_DUR + 0.2, "seated", False)
        self.assertEqual(f.pear.anim, "working")
        self.assertTrue(any(l.name == "sparkle" for l in f.layers))
        f = d.update(10.0 + r.REACT_DUR + r.GLASSES + 0.2, "seated", False)
        self.assertEqual(f.pear.anim, "working_glasses")

    def test_only_when_seated_and_not_reduced(self):
        d = r.Director()
        self.assertIsNone(d.bother(1.0))                                      # sahne yok
        d.update(0.0, "seated", False)
        self.assertIsNone(d.bother(0.5))                                      # geçiş sürerken tıklama atlamadır
        d = self.seated()
        self.assertIsNone(d.bother(10.0, reduce_motion=True))                 # hareketi azalt: tepki yok
        d.update(20.0, "away", False)
        self.assertIsNone(d.bother(20.5))                                     # hareket molasında yok

    def test_reaction_ends_when_leaving(self):
        d = self.seated()
        d.bother(10.0)
        f = d.update(10.3, "away", False)
        self.assertEqual(f.state, "leaving_short")
        self.assertIsNone(d._react)

    def test_reaction_anims_are_existing_non_cry(self):
        self.assertEqual(r.REACT_ANIMS, ("impatient", "grumpy", "sulk_back"))
        self.assertNotIn("cry", r.REACT_ANIMS)


class PlaceSceneTests(unittest.TestCase):
    """Sahne yalnızca Odak Köşesi pencereye değerse kayar (K-39)."""
    AREA = (0, 0, 1920, 1040)
    SC = 1.375
    W = int(round(r.CANVAS_W * 1.375))                                  # 360 px

    def widget(self, left, bottom=True, w=288, h=116):
        top = 1040 - 16 - h if bottom else 16
        return (left, top, left + w, top + h)

    def place(self, widget, prev=None):
        return r.place_scene(self.AREA, widget, self.SC, self.W, prev)

    def test_initial_home(self):
        self.assertEqual(self.place(self.widget(1920 - 16 - 288)), 1920 - 16 - 288 - 8 - self.W)          # alt sağ: köşenin soluna
        self.assertEqual(self.place(self.widget(16)), 16 + 288 + 8)                                      # alt sol: köşenin sağına
        self.assertEqual(self.place(self.widget(1920 - 16 - 288, bottom=False)), 1920 - 16 - self.W)     # üst sağ: sağ alt köşe dibi
        self.assertEqual(self.place(self.widget(16, bottom=False)), 16)
        self.assertEqual(self.place(None), 1920 - 16 - self.W)

    def test_top_corner_moves_never_move_scene(self):
        home = self.place(self.widget(1500, bottom=False))
        for x in range(1500, -1, -150):                                 # üstteki köşe sola gitse de sahne yerinde
            self.assertEqual(self.place(self.widget(x, bottom=False), home), home, x)

    def test_bottom_corner_far_from_scene_does_not_move_it(self):
        home = self.place(self.widget(1920 - 16 - 288))                 # sahne 1248..1608
        for x in (1700, 1650, 1620):                                    # köşe sahneye değmiyor (sağında, boşluk ≥ 8)
            self.assertEqual(self.place(self.widget(x), home), home, x)

    def test_bottom_corner_pushes_scene_left_only_when_touching(self):
        home = self.place(self.widget(1920 - 16 - 288))
        pushed = self.place(self.widget(1500), home)                    # köşe sahneye girdi
        self.assertEqual(pushed, 1500 - 8 - self.W)
        self.assertLess(pushed, home)                                   # yalnızca sola kaydı
        again = self.place(self.widget(1500), pushed)                   # aynı konumda tekrar hesap: oynamaz
        self.assertEqual(again, pushed)
        back = self.place(self.widget(1800), pushed)                    # köşe uzaklaşınca sahne geri gelmez, yerinde kalır
        self.assertEqual(back, pushed)

    def test_pushed_all_the_way_flips_to_other_side(self):
        scene = self.place(self.widget(1920 - 16 - 288))
        for x in range(1500, 0, -60):                                   # köşe sola doğru sürüklenir
            scene = self.place(self.widget(x), scene)
            self.assertGreaterEqual(scene, 0)
            self.assertLessEqual(scene + self.W, 1920)
            self.assertFalse(scene < x + 288 + 8 and scene + self.W > x - 8, f"köşe sahneye biniyor x={x}")
        # sol kenara dayanınca sahne köşenin sağına geçmiş olmalı
        self.assertGreaterEqual(scene, 60 + 288 + 8 - 1)

    def test_scene_flips_right_after_crossing_half(self):
        scene = self.place(self.widget(1920 - 16 - 288))
        for x in range(1500, 700, -50):
            scene = self.place(self.widget(x), scene)
        self.assertLessEqual(scene + self.W, 750 - 8 + 1)                # hâlâ köşenin solunda
        scene = self.place(self.widget(300), self.place(self.widget(300 + 40), scene))
        self.assertFalse(scene < 300 + 288 + 8 and scene + self.W > 300 - 8)

    def test_mirrored_follows_screen_half_not_corner_name(self):
        right = r.plan_site([self.AREA], self.widget(1920 - 16 - 288), "br", self.SC, 1700)
        left = r.plan_site([self.AREA], self.widget(16), "bl", self.SC, 200)
        self.assertFalse(right.mirrored)
        self.assertTrue(left.mirrored)
        top_left = r.plan_site([self.AREA], self.widget(16, bottom=False), "tl", self.SC, 200)
        self.assertTrue(top_left.mirrored)
        self.assertEqual(top_left.scene_left, 16)

    def test_site_remembers_scene_left_and_prev_keeps_it(self):
        s1 = r.plan_site([self.AREA], self.widget(1500, bottom=False), "tr", self.SC, 1700)
        s2 = r.plan_site([self.AREA], self.widget(300, bottom=False), "tl", self.SC, 200, prev_left=s1.scene_left)
        self.assertEqual(s2.scene_left, s1.scene_left)
        self.assertEqual(s2.left, s1.left)

    def test_always_inside_area(self):
        for wl in range(0, 1700, 97):
            for bottom in (True, False):
                sc = None
                for x in (wl, wl + 40, wl):
                    sc = self.place(self.widget(x, bottom=bottom), sc)
                    self.assertGreaterEqual(sc, 0)
                    self.assertLessEqual(sc + self.W, 1920)


class RealStartTests(unittest.TestCase):
    """Pear sahneye bulunduğu yerden koşarak çıkar (ışınlanma yok), pencere onu kapsar."""
    AREA = (0, 0, 1920, 1040)
    WIDGET = (1920 - 16 - 288, 1040 - 16 - 116, 1920 - 16, 1040 - 16)

    def test_lead_covers_far_pear_and_scene_stays_put(self):
        plain = r.plan_site([self.AREA], self.WIDGET, "br", 1.375, 300, bleed=True)
        far = r.plan_site([self.AREA], self.WIDGET, "br", 1.375, 300, bleed=True, reach_x=300)
        self.assertEqual(plain.lead, 0.0)
        self.assertGreater(far.lead, 0)
        self.assertLessEqual(far.left, 300 - 56 * 1.375 + 1)
        self.assertEqual(far.left + far.width, 1920)
        self.assertAlmostEqual(r.canvas_to_screen_x(far, 0), r.canvas_to_screen_x(plain, 0), delta=1.0)      # masa yeri değişmez
        self.assertAlmostEqual(r.canvas_to_screen_x(far, r.DX_FINAL), r.canvas_to_screen_x(plain, r.DX_FINAL), delta=1.0)

    def test_no_lead_when_pear_inside(self):
        near = r.plan_site([self.AREA], self.WIDGET, "br", 1.375, 1500, bleed=True, reach_x=1700)
        self.assertEqual(near.lead, 0.0)

    def test_mirrored_lead_on_the_right(self):
        widget = (16, 1040 - 16 - 116, 16 + 288, 1040 - 16)
        far = r.plan_site([self.AREA], widget, "bl", 1.375, 1700, bleed=True, reach_x=1700)
        self.assertGreater(far.lead, 0)
        self.assertEqual(far.left, 0)
        self.assertGreaterEqual(far.left + far.width, 1700 + 56 * 1.375 - 1)

    def test_screen_canvas_roundtrip(self):
        for corner, widget in (("br", self.WIDGET), ("bl", (16, 900, 304, 1024))):
            s = r.plan_site([self.AREA], widget, corner, 1.375, 800, bleed=True, reach_x=800)
            for x in (-300.0, 0.0, 120.0, 400.0):
                self.assertAlmostEqual(r.screen_to_canvas_x(s, r.canvas_to_screen_x(s, x)), x, places=6)

    def test_director_starts_from_given_position_without_fade(self):
        d = r.Director()
        f = d.update(0.0, "seated", False, 480.0, 150.0)
        self.assertEqual((f.state, f.pear.x, f.pear.alpha), ("entering", 150.0, 1.0))
        self.assertIn(f.pear.anim, ("run", "walk"))
        self.assertAlmostEqual(d.enter_duration(), r.ENTER_DUR - r.FADE_IN - r.WALK_OUT + d._walk_out, places=6)

    def test_run_time_scales_with_distance_and_stays_in_limit(self):
        near, far = r.Director(), r.Director()
        near.update(0.0, "seated", False, 480.0, 460.0)
        far.update(0.0, "seated", False, 480.0, -1200.0)
        self.assertEqual(near._walk_out, r.WALK_OUT_RANGE[0])
        self.assertEqual(far._walk_out, r.WALK_OUT_RANGE[1])
        self.assertLessEqual(far.enter_duration(), r.MAX_RITUAL_S)
        self.assertGreater(far.enter_duration(), near.enter_duration())

    def test_pear_runs_continuously_from_start_to_edge(self):
        d = r.Director()
        xs = []
        t = 0.0
        while t < d.enter_duration() if xs else t < 0.1:
            f = d.update(t, "seated", False, 480.0, 100.0)
            if f.pear.anim in ("run", "walk"):
                xs.append(f.pear.x)
            t += 0.04
        self.assertEqual(xs[0], 100.0)
        self.assertTrue(all(b >= a for a, b in zip(xs, xs[1:])))                  # kenara doğru tek yönlü, ışınlanma yok
        self.assertGreaterEqual(xs[-1], 400.0)

    def test_no_start_keeps_fade_in(self):
        d = r.Director()
        f = d.update(0.0, "seated", False)
        self.assertEqual(f.pear.alpha, 0.0)
        self.assertAlmostEqual(d.enter_duration(), r.ENTER_DUR, places=6)


class BleedSiteTests(unittest.TestCase):
    AREA = (0, 0, 1920, 1040)

    def test_right_corner_window_reaches_screen_edge(self):
        widget = (1920 - 16 - 396, 1040 - 16 - 160, 1920 - 16, 1040 - 16)
        n = r.plan_site([self.AREA], widget, "br", 1.375, 1700)
        b = r.plan_site([self.AREA], widget, "br", 1.375, 1700, bleed=True)
        self.assertEqual(b.left, n.left)
        self.assertEqual(b.left + b.width, 1920)
        self.assertGreater(b.canvas_w, r.CANVAS_W)
        self.assertEqual(b.floor_y, n.floor_y)
        self.assertEqual(r.canvas_to_screen_x(b, 0), b.left)

    def test_left_corner_mirrored_window_reaches_left_edge(self):
        widget = (16, 1040 - 16 - 160, 16 + 396, 1040 - 16)
        n = r.plan_site([self.AREA], widget, "bl", 1.375, 200)
        b = r.plan_site([self.AREA], widget, "bl", 1.375, 200, bleed=True)
        self.assertEqual(b.left, 0)
        self.assertEqual(b.left + b.width, n.left + n.width)
        # sahne kısmı (canvas x 0..CANVAS_W) normal konumla aynı yerde kalır
        self.assertAlmostEqual(r.canvas_to_screen_x(b, 0), r.canvas_to_screen_x(n, 0), delta=1.0)

    def test_bleed_off_is_unchanged(self):
        widget = (1500, 900, 1800, 1000)
        a = r.plan_site([self.AREA], widget, "br", 2.0, 100)
        self.assertFalse(a.bleed)
        self.assertEqual(a.canvas_w, r.CANVAS_W)

    def test_no_widget_bleed_small(self):
        b = r.plan_site([self.AREA], None, None, 1.0, 100, bleed=True)
        self.assertLessEqual(b.left + b.width, 1920)


if __name__ == "__main__":
    unittest.main()
