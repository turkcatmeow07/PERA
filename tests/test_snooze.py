import datetime as dt
import unittest

from pera.core import snooze as sn


class SnoozeTests(unittest.TestCase):
    def test_short_reason_is_rejected_with_the_limit_shown(self):
        ok, msg = sn.validate_reason("çok kısa")
        self.assertFalse(ok)
        self.assertEqual(msg, "En az 30 karakter yaz.")

    def test_long_reason_is_rejected(self):
        ok, msg = sn.validate_reason("a" * 401)
        self.assertFalse(ok)
        self.assertEqual(msg, "En fazla 400 karakter yazabilirsin.")
        self.assertTrue(sn.validate_reason("a" * 400)[0])

    def test_only_length_matters_any_real_sentence_passes(self):
        for text in ("Bitirmem gereken iş var yarın teslim", "Yarın sabah teslim edeceğim bir rapor var",
                     "Hocama ödevimi göndermem gerekiyor", "Teslim edilecek rapor için çalışıyorum",
                     "Telefonla konuşurken bir şeye bakmam gerekti", "Bence şu an uyumak yerine bunu yapmalıyım",
                     "Sunumu bitirmeden yatamam çünkü sabah ilk ders"):
            self.assertTrue(sn.validate_reason(text)[0], text)

    def test_length_floor_counts_trimmed_text(self):
        self.assertFalse(sn.validate_reason("Ödevim var yarın", min_chars=20)[0])   # 16 karakter
        self.assertTrue(sn.validate_reason("Ödevim var yarın teslim ediyorum", min_chars=20)[0])

    def test_whitespace_does_not_count(self):
        self.assertFalse(sn.validate_reason("a" + " " * 40 + "b")[0])

    def test_gentle_mode_allows_empty(self):
        self.assertTrue(sn.validate_reason("", min_chars=0)[0])

    def test_today_ends_at_next_wake_not_midnight(self):
        now = dt.datetime(2026, 11, 6, 22, 0)
        plan = sn.plan_snooze(now, kind="today", minutes=None, wake=dt.time(7, 0),
                              reason="Teslim edilecek rapor için çalışıyorum")
        self.assertEqual(plan.until, dt.datetime(2026, 11, 7, 7, 0))

    def test_today_after_midnight_ends_same_morning(self):
        now = dt.datetime(2026, 11, 7, 1, 0)
        plan = sn.plan_snooze(now, kind="today", minutes=None, wake=dt.time(7, 0),
                              reason="Teslim edilecek rapor için çalışıyorum")
        self.assertEqual(plan.until, dt.datetime(2026, 11, 7, 7, 0))

    def test_minutes(self):
        now = dt.datetime(2026, 11, 6, 22, 0)
        plan = sn.plan_snooze(now, kind="minutes", minutes=30, wake=dt.time(7, 0),
                              reason="Teslim edilecek rapor için çalışıyorum")
        self.assertEqual(plan.until, now + dt.timedelta(minutes=30))

    def test_invalid_minutes(self):
        with self.assertRaises(ValueError):
            sn.plan_snooze(dt.datetime(2026, 1, 1), kind="minutes", minutes=0, wake=dt.time(7, 0),
                           reason="Teslim edilecek rapor için çalışıyorum")
        with self.assertRaises(ValueError):
            sn.plan_snooze(dt.datetime(2026, 1, 1), kind="minutes", minutes=9999, wake=dt.time(7, 0),
                           reason="Teslim edilecek rapor için çalışıyorum")


if __name__ == "__main__":
    unittest.main()
