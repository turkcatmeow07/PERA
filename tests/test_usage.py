import datetime as dt
import unittest

from pera.core import usage
from pera.core.clock import day_bounds
from pera.core.store import Store

DAY = dt.date(2026, 11, 6)
LO, HI = day_bounds(DAY)
H = 3600


class UsageTests(unittest.TestCase):
    def setUp(self):
        self.s = Store(":memory:")
        self.addCleanup(self.s.close)

    def test_day_bounds_contain_early_epoch_timestamp(self):
        timestamp = 1000
        lo, hi = day_bounds(dt.datetime.fromtimestamp(timestamp).date())
        self.assertLessEqual(lo, timestamp)
        self.assertLess(timestamp, hi)

    def test_uptime_active_idle_are_separate(self):
        self.s.add_pc_on(LO + 8 * H, LO + 12 * H)
        self.s.add_activity("pera", "active", "code.exe", LO + 8 * H, LO + 10 * H)
        self.s.add_activity("pera", "idle", None, LO + 10 * H, LO + 11 * H)
        r = usage.day_report(self.s, DAY)
        self.assertEqual(r.uptime_s, 4 * H)
        self.assertEqual(r.active_s, 2 * H)
        self.assertEqual(r.idle_s, 1 * H)
        self.assertEqual(r.unknown_s, 1 * H)          # 11:00-12:00: PC açık ama kaynak bilgisi yok
        self.assertEqual(r.gaps, [(LO + 11 * H, LO + 12 * H)])

    def test_unknown_is_not_estimated_when_tracker_missing(self):
        r = usage.day_report(self.s, DAY)
        self.assertFalse(r.has_data)
        self.assertEqual((r.active_s, r.idle_s, r.unknown_s), (0, 0, 0))

    def test_no_double_counting_when_both_sources_overlap(self):
        self.s.add_pc_on(LO, LO + 2 * H)
        self.s.add_activity("pera", "active", "a.exe", LO, LO + 2 * H)
        self.s.add_activity("aw", "active", "b.exe", LO + H, LO + 2 * H)   # AW son saati kapsıyor
        r = usage.day_report(self.s, DAY)
        self.assertEqual(r.active_s, 2 * H)           # 3 saat değil
        self.assertEqual(dict(r.apps), {"a.exe": H, "b.exe": H})
        self.assertEqual(r.sources, {"aw", "pera"})

    def test_aw_wins_over_pera_on_same_interval(self):
        self.s.add_activity("pera", "idle", None, LO, LO + H)
        self.s.add_activity("aw", "active", "x.exe", LO, LO + H)
        r = usage.day_report(self.s, DAY)
        self.assertEqual((r.active_s, r.idle_s), (H, 0))

    def test_boundary_is_half_open(self):
        self.s.add_activity("pera", "active", "a.exe", LO, LO + H)
        self.s.add_activity("aw", "active", "b.exe", LO + H, LO + 2 * H)
        r = usage.day_report(self.s, DAY)
        self.assertEqual(r.active_s, 2 * H)

    def test_hourly_buckets_sum_to_active(self):
        self.s.add_activity("pera", "active", "a.exe", LO + 30 * 60, LO + 2 * H + 15 * 60)
        r = usage.day_report(self.s, DAY)
        self.assertEqual(sum(r.hourly_active), r.active_s)
        self.assertEqual(r.hourly_active[0], 30 * 60)
        self.assertEqual(r.hourly_active[1], H)
        self.assertEqual(r.hourly_active[2], 15 * 60)

    def test_now_clips_the_day(self):
        self.s.add_activity("pera", "active", "a.exe", LO, LO + 5 * H)
        r = usage.day_report(self.s, DAY, now_ts=LO + 2 * H)
        self.assertEqual(r.active_s, 2 * H)

    def test_activity_crossing_midnight_split_between_days(self):
        nxt = DAY + dt.timedelta(days=1)
        self.s.add_activity("pera", "active", "a.exe", HI - H, HI + H)
        self.assertEqual(usage.day_report(self.s, DAY).active_s, H)
        self.assertEqual(usage.day_report(self.s, nxt).active_s, H)

    def test_dst_days_have_23_and_25_hours(self):
        from zoneinfo import ZoneInfo
        berlin = ZoneInfo("Europe/Berlin")
        spring = dt.date(2026, 3, 29)
        autumn = dt.date(2026, 10, 25)
        lo, hi = day_bounds(spring, berlin)
        self.assertEqual(hi - lo, 23 * H)
        lo, hi = day_bounds(autumn, berlin)
        self.assertEqual(hi - lo, 25 * H)
        self.s.add_activity("pera", "active", "a.exe", lo, hi)
        r = usage.day_report(self.s, autumn, tz=berlin)
        self.assertEqual(r.active_s, 25 * H)
        self.assertEqual(sum(r.hourly_active), 25 * H)


if __name__ == "__main__":
    unittest.main()
