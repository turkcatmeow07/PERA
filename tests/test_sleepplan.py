import datetime as dt
import unittest

from pera.core import sleepplan as sp

T = dt.time


class SleepPlanTests(unittest.TestCase):
    def test_default_shutdown_is_half_hour_before_bedtime(self):
        n = sp.build_night(dt.date(2026, 11, 6), T(23, 0), T(7, 0))
        self.assertEqual(n.shutdown, dt.datetime(2026, 11, 6, 22, 30))
        self.assertEqual(n.wake, dt.datetime(2026, 11, 7, 7, 0))
        self.assertFalse(n.clamped)

    def test_latest_shutdown_is_six_hours_before_wake(self):
        # Kullanıcının örneği: 05:00'te uyanılıyorsa en geç 23:00.
        n = sp.build_night(dt.date(2026, 11, 6), T(23, 30), T(5, 0))
        self.assertEqual(n.latest_shutdown, dt.datetime(2026, 11, 6, 23, 0))

    def test_shutdown_never_after_latest(self):
        n = sp.build_night(dt.date(2026, 11, 6), T(1, 0), T(5, 0))   # gece yarısından sonra yatma
        self.assertEqual(n.bedtime, dt.datetime(2026, 11, 7, 1, 0))
        self.assertEqual(n.shutdown, dt.datetime(2026, 11, 6, 23, 0))
        self.assertTrue(n.clamped)

    def test_bedtime_after_midnight_crosses_to_next_day(self):
        n = sp.build_night(dt.date(2026, 11, 6), T(0, 30), T(9, 0))
        self.assertEqual(n.bedtime, dt.datetime(2026, 11, 7, 0, 30))
        self.assertEqual(n.wake, dt.datetime(2026, 11, 7, 9, 0))

    def test_find_night_active_after_midnight(self):
        night, state = sp.find_night(dt.datetime(2026, 11, 7, 2, 0), T(23, 0), T(7, 0), set(range(7)))
        self.assertEqual(night.anchor, dt.date(2026, 11, 6))
        self.assertEqual(state, "active")

    def test_find_night_upcoming_during_day(self):
        night, state = sp.find_night(dt.datetime(2026, 11, 7, 10, 0), T(23, 0), T(7, 0), set(range(7)))
        self.assertEqual(night.anchor, dt.date(2026, 11, 7))
        self.assertEqual(state, "upcoming")

    def test_find_night_respects_weekdays(self):
        # 2026-11-07 Cumartesi (5). Yalnızca pazartesi (0) seçili.
        night, _ = sp.find_night(dt.datetime(2026, 11, 7, 10, 0), T(23, 0), T(7, 0), {0})
        self.assertEqual(night.anchor.weekday(), 0)

    def test_postpone_options_capped(self):
        n = sp.build_night(dt.date(2026, 11, 6), T(23, 30), T(5, 0))  # latest 23:00
        opts = sp.postpone_options(dt.datetime(2026, 11, 6, 22, 20), n)
        self.assertTrue(opts)
        self.assertTrue(all(o.until <= n.latest_shutdown for o in opts))
        self.assertEqual(opts[-1].until, n.latest_shutdown)

    def test_postpone_none_after_latest(self):
        n = sp.build_night(dt.date(2026, 11, 6), T(23, 30), T(5, 0))
        self.assertEqual(sp.postpone_options(dt.datetime(2026, 11, 6, 23, 0), n), [])

    def test_warning_when_clamped(self):
        notes = sp.sleep_warnings(T(1, 0), T(5, 0))
        self.assertTrue(any("sınırlandı" in x for x in notes))

    def test_equal_times_rejected(self):
        self.assertTrue(sp.sleep_warnings(T(7, 0), T(7, 0)))


if __name__ == "__main__":
    unittest.main()
