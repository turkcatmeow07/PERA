"""4.23.0 (K-40): oturum sayacı (ana sayaç net süre), hareket molası uyarıları (5 ve 1 dk), sakin uyarı sesi, köşe görünümü."""
from __future__ import annotations

import datetime as dt
import io
import struct
import unittest
import wave

from pera.core import chime
from pera.core import cornerview as cv
from pera.core import sessionclock as sc
from pera.core.clock import to_epoch
from pera.core.session import plan_session
from pera.core.settings import DEFAULTS, Settings

from tests.test_session import make_brain

D = dt.datetime
PLAN90 = plan_session(90, DEFAULTS["focus"])        # [30, 30, 30], hareket molası 5 dk


def clock(**kw):
    base = dict(in_move=False, block_index=0, segment_remaining_s=1800)
    base.update(kw)
    return sc.session_clock(PLAN90, **base)


class SessionClockTests(unittest.TestCase):
    def test_plan_is_the_expected_one(self):
        self.assertEqual(PLAN90.blocks, (30, 30, 30))
        self.assertEqual(PLAN90.move_break_min, 5)

    def test_start_of_90_shows_90_and_next_move_in_30(self):
        c = clock()
        self.assertEqual(c.net_remaining_s, 90 * 60)
        self.assertEqual(c.next_move_in_s, 30 * 60)
        self.assertEqual(c.progress, 0.0)
        self.assertEqual(c.focus_end_in_s, 90 * 60 + 2 * 5 * 60)       # iki hareket molası araya girer
        self.assertFalse(c.final_block)

    def test_net_counts_down_across_blocks(self):
        self.assertEqual(clock(segment_remaining_s=600).net_remaining_s, 70 * 60)
        self.assertEqual(clock(block_index=1, segment_remaining_s=1800).net_remaining_s, 60 * 60)
        self.assertEqual(clock(block_index=1, segment_remaining_s=1800).next_move_in_s, 30 * 60)

    def test_move_break_freezes_net_and_swaps_roles(self):
        for seg in (300, 120, 1):
            c = clock(in_move=True, block_index=0, segment_remaining_s=seg)
            self.assertEqual(c.net_remaining_s, 60 * 60)             # donuk
            self.assertEqual(c.segment_remaining_s, seg)             # büyük sayı: molanın kalanı
            self.assertIsNone(c.next_move_in_s)
        c = clock(in_move=True, block_index=0, segment_remaining_s=300)
        self.assertEqual(c.focus_end_in_s, 300 + 60 * 60 + 5 * 60)     # mola + 2 blok + aradaki mola

    def test_second_move_break_has_one_block_left(self):
        c = clock(in_move=True, block_index=1, segment_remaining_s=300)
        self.assertEqual(c.net_remaining_s, 30 * 60)
        self.assertEqual(c.focus_end_in_s, 300 + 30 * 60)

    def test_last_block_has_no_next_move(self):
        c = clock(block_index=2, segment_remaining_s=900)
        self.assertTrue(c.final_block)
        self.assertIsNone(c.next_move_in_s)
        self.assertEqual(c.net_remaining_s, 900)
        self.assertEqual(c.focus_end_in_s, 900)

    def test_progress_and_marks(self):
        self.assertAlmostEqual(clock(segment_remaining_s=0).progress, 1 / 3)
        self.assertEqual(len(clock().marks), 2)
        self.assertAlmostEqual(clock().marks[0], 1 / 3)
        self.assertAlmostEqual(clock().marks[1], 2 / 3)

    def test_bad_input_is_clamped(self):
        c = clock(block_index=99, segment_remaining_s=-5)
        self.assertEqual(c.block_index, 2)
        self.assertEqual(c.net_remaining_s, 0)

    def test_uneven_blocks(self):
        plan = plan_session(31, DEFAULTS["focus"])                    # [16, 15], hareket molası 2 dk
        c = sc.session_clock(plan, in_move=False, block_index=0, segment_remaining_s=16 * 60)
        self.assertEqual(c.net_remaining_s, 31 * 60)
        self.assertEqual(c.focus_end_in_s, 31 * 60 + 2 * 60)

    def test_sub_line_texts(self):
        f = cv.format_clock
        self.assertEqual(sc.sub_line(clock(segment_remaining_s=1450), f), "Hareket molasına 24:10")
        self.assertEqual(sc.sub_line(clock(block_index=2, segment_remaining_s=900), f), "Son blok")
        self.assertEqual(sc.sub_line(clock(in_move=True, segment_remaining_s=200), f), "Odak 60:00 · bekliyor")
        for text in ("Hareket molasına 24:10", "Odak 60:00 · bekliyor"):
            self.assertNotIn("yürüdün", text)


class AlertTests(unittest.TestCase):
    def test_each_level_fires_once_at_the_threshold(self):
        fired: frozenset = frozenset()
        out = []
        for r in range(1800, 0, -1):
            due, fired = sc.due_alerts(r, fired)
            out += [(r, lv) for lv in due]
        self.assertEqual(out, [(300, 300), (60, 60)])

    def test_late_discovery_is_silent(self):
        due, fired = sc.due_alerts(200, frozenset())                  # uygulama sonradan açıldı: 5 dk eşiği geçmiş
        self.assertEqual(due, [])
        self.assertIn(300, fired)
        due, fired = sc.due_alerts(58, fired)                         # 60 sn'de 2 sn geç: hâlâ yakalanır
        self.assertEqual(due, [60])
        due, fired = sc.due_alerts(30, frozenset())                   # bilgisayar uyudu, 1 dk eşiği de geçmiş
        self.assertEqual(due, [])
        self.assertEqual(fired, frozenset({300, 60}))

    def test_disabled_levels_stay_silent(self):
        fired: frozenset = frozenset()
        out = []
        for r in range(1800, 0, -1):
            due, fired = sc.due_alerts(r, fired, enabled=(60,))
            out += due
        self.assertEqual(out, [60])
        due, fired = sc.due_alerts(300, frozenset(), enabled=())
        self.assertEqual(due, [])

    def test_no_alert_without_next_move(self):
        self.assertEqual(sc.due_alerts(None, frozenset())[0], [])
        self.assertEqual(sc.due_alerts(0, frozenset())[0], [])

    def test_alert_level_for_visual_emphasis(self):
        self.assertEqual(sc.alert_level(clock(segment_remaining_s=1800)), 0)
        self.assertEqual(sc.alert_level(clock(segment_remaining_s=300)), 1)
        self.assertEqual(sc.alert_level(clock(segment_remaining_s=61)), 1)
        self.assertEqual(sc.alert_level(clock(segment_remaining_s=60)), 2)
        self.assertEqual(sc.alert_level(clock(segment_remaining_s=60), enabled=(300,)), 1)
        self.assertEqual(sc.alert_level(clock(segment_remaining_s=200), enabled=()), 0)
        self.assertEqual(sc.alert_level(clock(in_move=True, segment_remaining_s=50)), 0)
        self.assertEqual(sc.alert_level(None), 0)


class WarnSoundTests(unittest.TestCase):
    @staticmethod
    def pcm(data: bytes):
        w = wave.open(io.BytesIO(data))
        n = w.getnframes()
        return w.getframerate(), struct.unpack(f"<{n}h", w.readframes(n))

    def test_warnings_are_short_quiet_and_distinct_from_the_done_chime(self):
        rate, done = self.pcm(chime.make_wav())
        rate5, five = self.pcm(chime.make_warn_wav(300))
        rate1, one = self.pcm(chime.make_warn_wav(60))
        self.assertLess(len(five) / rate5, 1.0)
        self.assertLess(len(one) / rate1, 1.3)
        self.assertLess(len(five), len(done))
        self.assertLess(max(map(abs, five)), 0.6 * max(map(abs, done)))
        self.assertLess(max(map(abs, one)), 0.6 * max(map(abs, done)))
        self.assertNotEqual(five, one)

    def test_one_minute_warning_has_two_tones_separated_by_a_gap(self):
        rate, one = self.pcm(chime.make_warn_wav(60))
        gap = int(chime.WARN_GAP_S * rate)
        first = int(chime.WARN_TONES[60][0][1] * rate)
        self.assertTrue(all(x == 0 for x in one[first:first + gap]))
        self.assertTrue(any(x != 0 for x in one[first + gap:]))
        self.assertAlmostEqual(len(one) / rate, chime.warn_duration_s(60), places=2)

    def test_soft_attack_no_click(self):
        _rate, five = self.pcm(chime.make_warn_wav(300))
        self.assertLess(abs(five[0]), 50)
        self.assertLess(abs(five[-1]), 200)


class FocusManagerClockTests(unittest.TestCase):
    def test_clock_through_the_whole_90_minute_session(self):
        b, _s, _st = make_brain(self)
        base = D(2026, 11, 27, 10, 0)
        fm = b.focus
        self.assertIsNone(fm.clock(to_epoch(base)))
        fm.start_focus(to_epoch(base), 90)
        t0 = to_epoch(base)
        c = fm.clock(t0)
        self.assertEqual((c.net_remaining_s, c.next_move_in_s), (5400, 1800))
        fm.tick(t0 + 1800)                                             # blok 1 bitti -> hareket molası
        c = fm.clock(t0 + 1800)
        self.assertTrue(c.in_move)
        self.assertEqual(c.net_remaining_s, 3600)
        self.assertEqual(c.segment_remaining_s, 300)
        c = fm.clock(t0 + 1800 + 200)
        self.assertEqual((c.net_remaining_s, c.segment_remaining_s), (3600, 100))      # odak süresi donuk
        fm.tick(t0 + 2100)                                             # hareket molası bitti -> kaldığı yerden
        c = fm.clock(t0 + 2100)
        self.assertFalse(c.in_move)
        self.assertEqual((c.net_remaining_s, c.next_move_in_s), (3600, 1800))
        fm.stop(t0 + 2200)
        self.assertIsNone(fm.clock(t0 + 2200))

    def test_unsplit_focus_has_no_clock(self):
        b, _s, _st = make_brain(self)
        base = to_epoch(D(2026, 11, 27, 10, 0))
        b.focus.start_focus(base, 25)
        self.assertIsNone(b.focus.clock(base))


class BrainAlertTests(unittest.TestCase):
    def alerts(self, brain, base, start_s, end_s):
        out = []
        for sec in range(start_s, end_s):
            for e in brain.tick(base + dt.timedelta(seconds=sec)):
                if e.kind == "move_alert":
                    out.append((sec, e.data["level"]))
        return out

    def test_alerts_at_five_and_one_minute_before_the_move_break(self):
        b, _s, _st = make_brain(self)
        base = D(2026, 11, 27, 10, 0)
        b.focus.start_focus(to_epoch(base), 90)
        self.assertEqual(self.alerts(b, base, 0, 1), [])
        self.assertEqual(self.alerts(b, base, 1480, 1810), [(1500, 300), (1740, 60)])

    def test_second_block_alerts_again(self):
        b, _s, _st = make_brain(self)
        base = D(2026, 11, 27, 10, 0)
        b.focus.start_focus(to_epoch(base), 90)
        got = self.alerts(b, base, 1790, 4000)
        self.assertEqual([lv for _t, lv in got], [300, 60])
        self.assertEqual([t for t, _lv in got], [2100 + 1500, 2100 + 1740])   # 30 dk + 5 dk hareket molası sonrası

    def test_no_alert_during_move_break_or_last_block_or_unsplit(self):
        b, _s, _st = make_brain(self)
        base = D(2026, 11, 27, 10, 0)
        b.focus.start_focus(to_epoch(base), 90)
        got = self.alerts(b, base, 1790, 2100)                         # hareket molası
        self.assertEqual(got, [])
        b2, _s2, _st2 = make_brain(self)
        b2.focus.start_focus(to_epoch(base), 25)
        self.assertEqual(self.alerts(b2, base, 0, 1500), [])

    def test_toggles_and_sound_setting(self):
        base = D(2026, 11, 27, 10, 0)
        b, _s, _st = make_brain(self, move_warn_5=False)
        b.focus.start_focus(to_epoch(base), 90)
        self.assertEqual(self.alerts(b, base, 1480, 1810), [(1740, 60)])
        b, _s, _st = make_brain(self, move_warn_1=False)
        b.focus.start_focus(to_epoch(base), 90)
        self.assertEqual(self.alerts(b, base, 1480, 1810), [(1500, 300)])
        b, _s, _st = make_brain(self, move_warn_sound=False)
        b.focus.start_focus(to_epoch(base), 90)
        self.assertEqual(self.alerts(b, base, 1480, 1810), [])

    def test_late_start_inside_the_window_is_silent(self):
        b, _s, _st = make_brain(self)
        base = D(2026, 11, 27, 10, 0)
        b.focus.start_focus(to_epoch(base), 90)
        self.assertEqual(self.alerts(b, base, 1650, 1700), [])         # 5 dk eşiği çoktan geçmiş, ilk tick'te sessiz
        self.assertEqual(self.alerts(b, base, 1700, 1810), [(1740, 60)])

    def test_no_alert_toast_is_ever_produced(self):
        b, _s, _st = make_brain(self)
        base = D(2026, 11, 27, 10, 0)
        b.focus.start_focus(to_epoch(base), 90)
        for sec in range(1480, 1800):               # 1800'de hareket molası başlar (kendi kartı); ondan önce kart yok
            for e in b.tick(base + dt.timedelta(seconds=sec)):
                self.assertNotIn(e.kind, ("toast", "shutdown_prompt"))


class SettingsTests(unittest.TestCase):
    def test_defaults_on_and_validated(self):
        for key in ("move_warn_5", "move_warn_1", "move_warn_sound"):
            self.assertIs(DEFAULTS["focus"][key], True)
        s, _ = Settings.load(None)
        s.update("focus", move_warn_5=False)
        self.assertIs(s.get("focus")["move_warn_5"], False)

    def test_old_settings_file_gets_defaults(self):
        import json
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "settings.json"
            path.write_text(json.dumps({"focus": {"focus_min": 45}}), encoding="utf-8")
            s, _ = Settings.load(path)
            self.assertEqual(s.get("focus")["focus_min"], 45)
            self.assertIs(s.get("focus")["move_warn_1"], True)


FCFG = {"hide_time": False, "quotes_focus": True}


def view(kind, remaining, progress, clk=None, end="Bitiş 11:55", cfg=None):
    return cv.compute_view(kind=kind, remaining_s=remaining, progress=progress, last_done=None, now_ts=1000,
                           cfg=cfg or FCFG, clock=clk, end_text=end)


class CornerViewTests(unittest.TestCase):
    def test_focus_shows_total_net_time_and_next_move(self):
        v = view("focus", 1500, 0.1667, clock(segment_remaining_s=1500))
        self.assertEqual(v.time_text, "85:00")
        self.assertEqual(v.sub_text, "Hareket molasına 25:00")
        self.assertEqual(v.end_text, "Bitiş 11:55")
        self.assertEqual(len(v.marks), 2)
        self.assertAlmostEqual(v.progress, 1 - 5100 / 5400)
        self.assertFalse(v.move)

    def test_move_break_label_and_roles(self):
        v = view("break", 200, 0.3, clock(in_move=True, segment_remaining_s=200))
        self.assertEqual((v.label, v.time_text, v.move), ("Hareket", "03:20", True))
        self.assertEqual(v.sub_text, "Odak 60:00 · bekliyor")
        self.assertEqual(v.phase, "break")
        self.assertEqual(v.end_text, "")

    def test_unsplit_focus_unchanged(self):
        v = view("focus", 1500, 0.2)
        self.assertEqual((v.time_text, v.sub_text, v.end_text, v.marks), ("25:00", "", "", ()))
        self.assertEqual(view("break", 300, 0.1).label, "Mola")

    def test_final_minute_pulse_follows_total_net_time(self):
        self.assertFalse(view("focus", 1500, 0.9, clock(block_index=1, segment_remaining_s=50)).pulse)    # 30 dk net kaldı
        self.assertTrue(view("focus", 50, 0.99, clock(block_index=2, segment_remaining_s=50)).pulse)

    def test_alert_emphasis_in_view(self):
        self.assertEqual(view("focus", 1000, 0.5, clock(segment_remaining_s=200)).sub_alert, 1)
        self.assertEqual(view("focus", 1000, 0.5, clock(segment_remaining_s=40)).sub_alert, 2)
        self.assertEqual(view("focus", 1000, 0.5, clock(segment_remaining_s=40), ).sub_alert, 2)
        v = cv.compute_view(kind="focus", remaining_s=40, progress=0.5, last_done=None, now_ts=1, cfg=FCFG,
                            clock=clock(segment_remaining_s=40), warn_levels=())
        self.assertEqual(v.sub_alert, 0)

    def test_normal_height_with_sub_line(self):
        self.assertEqual(cv.normal_height(False, 0), cv.NORMAL_HEIGHT)
        self.assertEqual(cv.normal_height(True, 0), 116)                       # eski davranış aynen
        self.assertEqual(cv.normal_height(True, 2), cv.normal_height(True, 2, False))
        self.assertGreater(cv.normal_height(True, 0, True), cv.normal_height(True, 0))
        self.assertGreater(cv.normal_height(False, 2, True), cv.normal_height(False, 2))
        self.assertEqual(cv.normal_height(False, 0, True), 116)                # yalnız sayaç satırı 116'ya sığar
        sub, purpose, quote = cv.normal_tops(True, True)
        self.assertLess(sub, purpose)
        self.assertLess(purpose, quote)
        self.assertEqual(cv.normal_tops(True, False)[2], 98)                   # K-22 koordinatı değişmedi
        self.assertEqual(cv.normal_tops(False, False)[2], 82)


if __name__ == "__main__":
    unittest.main()
