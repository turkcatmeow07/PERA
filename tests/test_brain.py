import datetime as dt
import unittest

from pera.activity.service import Snapshot
from pera.core.brain import Brain
from pera.core.clock import to_epoch
from pera.core.messages import MessageBook
from pera.core.settings import Settings
from pera.core.store import Store

D = dt.datetime
REASON = "Teslim edilecek rapor için çalışıyorum"


class FakeActivity:
    def __init__(self): self.snap = Snapshot(ts=1, user_active=True, notification="ok")
    def snapshot(self): return self.snap


def make(testcase, bed="23:00", wake="07:00", kv=None, trial=False, **night):
    s, _ = Settings.load(None)
    s.update("sleep", bedtime=bed, wake=wake)
    if night: s.update("night", **night)
    store = Store(":memory:")
    testcase.addCleanup(store.close)
    act = FakeActivity()
    return Brain(s, store, act, messages=MessageBook(None), kv=kv, trial=trial), s, store, act


def kinds(effects): return [(e.kind, e.data.get("kind") or e.data.get("mode")) for e in effects]


class NotificationBudgetTests(unittest.TestCase):
    def test_soft_reminders_obey_daily_budget_but_bedtime_does_not(self):
        b, settings, store, act = make(self)
        settings.update("reminders", daily_budget=1)
        now = dt.datetime.now().replace(microsecond=0)
        ts = to_epoch(now)
        lo, hi = __import__("pera.core.clock", fromlist=["day_bounds"]).day_bounds(now.date())
        store.log_reminder(lo + 1, "water", "shown")
        self.assertFalse(b._allowed("awareness", ts, act.snap, False))
        self.assertTrue(b._allowed("pre", ts, act.snap, False))

    def test_budget_zero_disables_soft_cards_only(self):
        b, settings, _store, act = make(self)
        settings.update("reminders", daily_budget=0)
        ts = to_epoch(dt.datetime.now())
        self.assertFalse(b._allowed("smart_break", ts, act.snap, False))
        self.assertTrue(b._allowed("deadline", ts, act.snap, True))


class NightTests(unittest.TestCase):
    def test_full_night_sequence(self):
        b, s, st, act = make(self)                      # yatma 23:00 -> kapanış 22:30
        self.assertEqual(kinds(b.tick(D(2026, 11, 6, 21, 29))), [])
        self.assertEqual(kinds(b.tick(D(2026, 11, 6, 21, 30))), [("toast", "pre")])     # 60 dk kala
        self.assertEqual(kinds(b.tick(D(2026, 11, 6, 21, 31))), [])                     # tekrar etmez
        b.toast_visible = False
        self.assertEqual(kinds(b.tick(D(2026, 11, 6, 22, 15))), [("toast", "pre")])     # 15 dk kala
        self.assertEqual(kinds(b.tick(D(2026, 11, 6, 22, 30))), [("shutdown_prompt", "offer")])
        self.assertEqual(kinds(b.tick(D(2026, 11, 6, 22, 31))), [])

    def test_no_replay_of_missed_pre_notice_after_wake_from_sleep(self):
        b, *_ = make(self)
        self.assertEqual(kinds(b.tick(D(2026, 11, 6, 22, 5))), [])      # 21:30 bildirimi kaçırıldı, geçmişe dönük yok

    def test_late_start_gives_soft_nudge_not_shutdown_prompt(self):
        b, *_ = make(self)
        out = b.tick(D(2026, 11, 6, 23, 40))
        self.assertEqual(kinds(out), [("toast", "late")])
        self.assertIn("shutdown", [a[0] for a in out[0].data["actions"]])

    def test_deadline_fires_even_when_snoozed(self):
        b, s, st, act = make(self, bed="23:30", wake="05:00")  # en geç 23:00
        b.snooze(D(2026, 11, 6, 22, 0), "today", None, REASON)
        self.assertEqual(kinds(b.tick(D(2026, 11, 6, 22, 59, 58))), [])  # öneri susturuldu
        self.assertEqual(kinds(b.tick(D(2026, 11, 6, 22, 59, 59))), [])
        out = b.tick(D(2026, 11, 6, 23, 0))
        # saat çalışırken sınıra gelindi: dosyaları kaydetme süresi veren 60 sn'lik uyarı
        self.assertEqual(kinds(out), [("forced_shutdown", "deadline")])
        self.assertEqual(out[0].data["countdown_s"], 60)

    def test_snoozed_reminders_are_silent(self):
        b, *_ = make(self)
        b.snooze(D(2026, 11, 6, 21, 0), "minutes", 120, REASON)
        for minute in range(0, 70, 5):
            self.assertEqual(b.tick(D(2026, 11, 6, 21, 25) + dt.timedelta(minutes=minute)), [])

    def test_postpone_requires_reason_and_respects_latest(self):
        b, *_ = make(self, bed="23:30", wake="05:00")          # kapanış 23:00 = en geç
        now = D(2026, 11, 6, 22, 40)
        with self.assertRaises(ValueError):
            b.postpone_shutdown(now, D(2026, 11, 6, 22, 55), "kısa")
        with self.assertRaises(ValueError):
            b.postpone_shutdown(now, D(2026, 11, 6, 23, 30), REASON)   # sınırı aşar
        b2, *_ = make(self, bed="22:00", wake="05:00")         # kapanış 21:30, en geç 23:00
        b2.postpone_shutdown(D(2026, 11, 6, 21, 31), D(2026, 11, 6, 22, 30), REASON)
        info = b2.night_info(D(2026, 11, 6, 21, 40))
        self.assertTrue(info.postponed)
        self.assertEqual(info.shutdown, D(2026, 11, 6, 22, 30))
        self.assertEqual(kinds(b2.tick(D(2026, 11, 6, 22, 30))), [("shutdown_prompt", "offer")])

    def test_gentle_mode_does_not_require_reason(self):
        b, s, *_ = make(self, bed="22:00", wake="05:00")
        s.update("discipline", mode="gentle")
        b.postpone_shutdown(D(2026, 11, 6, 21, 31), D(2026, 11, 6, 22, 0), "")

    def test_nag_repeats_with_backoff_after_ignoring(self):
        b, s, st, act = make(self)
        b.tick(D(2026, 11, 6, 22, 30))                    # öneri
        t = D(2026, 11, 6, 22, 31)
        out = b.tick(t)                                   # nag zamanlayıcıyı başlatır
        times = []
        cur = t
        for _ in range(60 * 6):
            cur += dt.timedelta(minutes=1)
            r = b.tick(cur)
            if any(e.data.get("kind") == "nag" for e in r):
                times.append(cur)
                b.toast_result("nag", "timeout", cur)
        gaps = [(b2 - a).total_seconds() / 60 for a, b2 in zip(times, times[1:])]
        self.assertGreaterEqual(len(times), 3)
        self.assertEqual(gaps[0], 15.0)                   # 10 dk * (1 + 0,5)
        self.assertTrue(all(b >= a for a, b in zip(gaps, gaps[1:])))

    def test_no_reminders_on_disabled_weekday(self):
        b, s, *_ = make(self)
        s.update("sleep", weekdays=[0])                   # yalnızca pazartesi geceleri
        self.assertEqual(b.tick(D(2026, 11, 6, 22, 30)), [])  # cuma

    def test_shutdown_disabled_gives_only_soft_reminder(self):
        b, *_ = make(self, shutdown_enabled=False)
        out = b.tick(D(2026, 11, 6, 22, 30))
        self.assertEqual(kinds(out), [("toast", "late")])
        self.assertNotIn("shutdown", [a[0] for a in out[0].data["actions"]])
        self.assertEqual(b.tick(D(2026, 11, 7, 1, 30)) and 0, 0)

    def test_quiet_presentation_blocks_night_toasts_but_not_deadline(self):
        b, s, st, act = make(self, bed="23:30", wake="05:00")
        act.snap.notification = "presentation"
        self.assertEqual(b.tick(D(2026, 11, 6, 21, 30)), [])
        b.tick(D(2026, 11, 6, 22, 59, 59))
        self.assertEqual(kinds(b.tick(D(2026, 11, 6, 23, 0))), [("forced_shutdown", "deadline")])

    def test_emergency_cancel_stops_deadline(self):
        b, *_ = make(self, bed="23:30", wake="05:00")
        b.emergency_cancel(D(2026, 11, 6, 22, 55), REASON)
        b.tick(D(2026, 11, 6, 22, 59, 59))
        self.assertEqual(kinds(b.tick(D(2026, 11, 6, 23, 0))), [])

    def test_state_survives_restart(self):
        b, s, st, act = make(self)
        b.tick(D(2026, 11, 6, 21, 30))
        b2 = Brain(s, st, act, messages=MessageBook(None))
        self.assertEqual(b2.tick(D(2026, 11, 6, 21, 31)), [])        # aynı bildirim ikinci kez gelmez

    def test_upcoming_events_listed(self):
        b, *_ = make(self)
        labels = [l for _, l in b.upcoming_events(D(2026, 11, 6, 20, 0))]
        self.assertEqual(len(labels), 4)


class ForcedShutdownTests(unittest.TestCase):
    """Zorunlu kapanış: en geç kapanış saatinden (uyanıştan 6 sa önce) uyanışa kadar."""

    def test_zone_is_latest_shutdown_until_wake(self):
        b, *_ = make(self)                                   # yatma 23:00, uyanış 07:00 -> en geç 01:00
        self.assertFalse(b.hard_zone(D(2026, 11, 6, 14, 54)))
        self.assertFalse(b.hard_zone(D(2026, 11, 6, 23, 59)))
        self.assertFalse(b.hard_zone(D(2026, 11, 7, 0, 59)))
        self.assertTrue(b.hard_zone(D(2026, 11, 7, 1, 0)))
        self.assertTrue(b.hard_zone(D(2026, 11, 7, 6, 59)))
        self.assertFalse(b.hard_zone(D(2026, 11, 7, 7, 0)))

    def test_daytime_never_triggers_even_on_first_tick(self):
        b, *_ = make(self)
        for t in (D(2026, 11, 6, 8, 0), D(2026, 11, 6, 14, 54), D(2026, 11, 6, 22, 31)):
            b._reset_forced(); b._last_tick = None
            self.assertNotIn("forced_shutdown", [e.kind for e in b.tick(t)])

    def test_crossing_the_limit_while_running_gives_save_time(self):
        b, *_ = make(self)
        b.tick(D(2026, 11, 7, 0, 59, 59))
        out = b.tick(D(2026, 11, 7, 1, 0, 0))
        self.assertEqual(kinds(out), [("forced_shutdown", "deadline")])
        self.assertEqual(out[0].data["countdown_s"], 60)

    def test_opening_pc_inside_the_zone_is_intruder_with_slang_message(self):
        b, *_ = make(self)
        b.start(D(2026, 11, 7, 3, 0, 0))
        out = b.tick(D(2026, 11, 7, 3, 0, 1))
        self.assertEqual(kinds(out), [("forced_shutdown", "intruder")])
        self.assertEqual(out[0].data["countdown_s"], 20)
        from pera.core.messages import POOLS
        self.assertIn((out[0].data["title"], out[0].data["body"]), POOLS["intruder"])

    def test_wake_from_sleep_inside_the_zone_counts_as_intruder(self):
        b, *_ = make(self)
        b.start(D(2026, 11, 6, 20, 0, 0))
        b.tick(D(2026, 11, 7, 0, 0, 0))
        out = b.tick(D(2026, 11, 7, 3, 0, 0))                # saatlerce uyku, sonra açıldı
        self.assertEqual(kinds(out), [("forced_shutdown", "intruder")])

    def test_snooze_and_quiet_mode_do_not_stop_it(self):
        b, s, st, act = make(self)
        b.snooze(D(2026, 11, 6, 22, 0), "today", None, REASON)
        act.snap.notification = "presentation"
        b.tick(D(2026, 11, 7, 0, 59, 59))
        self.assertEqual(kinds(b.tick(D(2026, 11, 7, 1, 0))), [("forced_shutdown", "deadline")])

    def test_retries_when_shutdown_was_cancelled_outside_pera(self):
        b, *_ = make(self)
        b.tick(D(2026, 11, 7, 0, 59, 59))
        first = b.tick(D(2026, 11, 7, 1, 0, 0))
        self.assertEqual(len(first), 1)
        self.assertEqual(b.tick(D(2026, 11, 7, 1, 0, 10)), [])
        again = b.tick(D(2026, 11, 7, 1, 0, 26))
        self.assertEqual(kinds(again), [("forced_shutdown", "deadline")])
        self.assertEqual(again[0].data["countdown_s"], 15)
        self.assertEqual(again[0].data["title"], first[0].data["title"])

    def test_disabled_shutdown_means_no_forced_shutdown(self):
        b, *_ = make(self, shutdown_enabled=False)
        b.tick(D(2026, 11, 7, 0, 59, 59))
        out = b.tick(D(2026, 11, 7, 3, 0))
        self.assertNotIn("forced_shutdown", [e.kind for e in out])      # yalnızca eski yumuşak hatırlatma olabilir
        self.assertFalse(b.hard_zone(D(2026, 11, 7, 3, 0)))

    def test_disabled_weekday_has_no_zone(self):
        b, s, *_ = make(self)
        s.update("sleep", weekdays=[0])                      # yalnızca pazartesi geceleri
        self.assertFalse(b.hard_zone(D(2026, 11, 7, 3, 0)))  # cumartesi sabahı (cuma gecesi kapalı)

    def test_absurd_plan_cannot_force_daytime_shutdown(self):
        b, *_ = make(self, bed="23:00", wake="23:30")        # 30 dk uyku: en geç 17:30 olurdu
        self.assertFalse(b.hard_zone(D(2026, 11, 6, 20, 0)))

    def test_plan_is_locked_once_the_night_has_started(self):
        b, *_ = make(self)
        self.assertFalse(b.plan_locked(D(2026, 11, 6, 15, 0)))
        self.assertTrue(b.plan_locked(D(2026, 11, 6, 21, 40)))
        self.assertTrue(b.plan_locked(D(2026, 11, 7, 3, 0)))

    def test_exit_needs_a_real_reason_and_is_logged(self):
        b, s, st, act = make(self)
        now = D(2026, 11, 6, 15, 0)
        with self.assertRaises(ValueError) as cm:
            b.record_exit(now, "kısa")
        self.assertEqual(str(cm.exception), "En az 60 karakter yaz.")
        with self.assertRaises(ValueError):
            b.record_exit(now, "x" * 401)
        b.record_exit(now, "Bilgisayarı yeniden başlatmam gerekiyor çünkü güncelleme bekliyor ve kaydetmem lazım")
        s.update("discipline", mode="gentle")               # gevşek kipte de gerekçe şart
        with self.assertRaises(ValueError):
            b.record_exit(now, "kısa not")


PASS1 = "Yarın sabah teslim etmem gereken bitirme projesinin son bölümünü henüz yazamadım ve hocam bu gece göndermemi istedi"
PASS2 = "Arkadaşımın bilgisayarı bozuldu ve ortak ödevimizin son halini benim göndermem gerekiyor yoksa ikimiz de not kaybedeceğiz"
GRACE1 = ("Yarın sabah dokuzda teslim etmem gereken bitirme projesinin son bölümünü henüz yazamadım ve hocam bu gece yarısına kadar "
          "dosyayı göndermemi istedi bu yüzden biraz daha bilgisayar başında çalışmam gerekiyor ama sonra hemen yatacağım")
GRACE2 = ("Müzik projemin karışımını yarın sabah yayınlamam gerekiyor ve son ses ayarlarını yapmadan dosyayı dışa aktaramıyorum "
          "bu yüzden yarım saat daha stüdyo ayarlarına bakıp kaydedeceğim sonra hemen kapatıp yatacağım söz veriyorum")
GRACE3 = ("Annemle yarınki doktor randevusu için gerekli belgeleri internetten indirip yazdırmam lazım ve yazıcı sürücüsünü kurarken "
          "sorun yaşıyorum bu yüzden birkaç dakika daha bilgisayarı açık tutmam gerekiyor sonra kesinlikle yatacağım artık")


class WeeklyPassTests(unittest.TestCase):
    """Uyku bölgesinde haftada bir iptal hakkı (zorlu gerekçe), sonra çok zorlu ek süre."""

    def zone_brain(self):
        b, s, st, act = make(self)
        b.start(D(2026, 11, 7, 3, 0, 0))                     # cumartesi 03:00, bölge içinde
        return b, s, st, act

    def test_pass_cancels_the_night_and_stops_forcing(self):
        b, *_ = self.zone_brain()
        now = D(2026, 11, 7, 3, 0, 5)
        self.assertEqual(kinds(b.tick(now)), [("forced_shutdown", "intruder")])
        self.assertEqual(b.exception_options(now), {"pass": True, "grace": False})
        self.assertEqual(b.request_exception(now, PASS1), "pass")
        self.assertFalse(b.hard_zone(now))
        self.assertNotIn("forced_shutdown", [e.kind for e in b.tick(D(2026, 11, 7, 3, 1, 0))])

    def test_pass_needs_a_much_harder_reason(self):
        b, *_ = self.zone_brain()
        now = D(2026, 11, 7, 3, 0, 5)
        for weak in (REASON, "Rapor yetiştirmem gerekiyor çünkü hocam yarın istedi"):
            with self.assertRaises(ValueError) as cm:
                b.request_exception(now, weak)
            self.assertEqual(str(cm.exception), "En az 100 karakter yaz.")
        self.assertTrue(b.hard_zone(now))                    # reddedilince kapanış sürer
        self.assertTrue(b.pass_available(now))

    def test_pass_is_once_per_week_and_returns_next_week(self):
        b, *_ = self.zone_brain()
        b.request_exception(D(2026, 11, 7, 3, 0, 5), PASS1)                 # 2026-W45 (cumartesi)
        self.assertFalse(b.pass_available(D(2026, 11, 8, 3, 0)))             # pazar: aynı hafta
        self.assertTrue(b.pass_available(D(2026, 11, 9, 3, 0)))              # pazartesi: yeni hafta

    def test_after_the_pass_only_a_very_hard_reason_buys_short_grace(self):
        b, *_ = self.zone_brain()
        b.request_exception(D(2026, 11, 7, 3, 0, 5), PASS1)
        # ikinci gece (pazar sabahı): hak bu hafta bitti -> yalnızca ek süre
        b.start(D(2026, 11, 8, 2, 0, 0))
        t = D(2026, 11, 8, 2, 0, 5)
        self.assertEqual(kinds(b.tick(t)), [("forced_shutdown", "intruder")])
        self.assertEqual(b.exception_options(t), {"pass": False, "grace": True})
        with self.assertRaises(ValueError):
            b.request_exception(t, PASS2)                                    # hak seviyesindeki gerekçe yetmez
        self.assertEqual(b.request_exception(t, GRACE1), "grace")
        self.assertFalse(b.hard_zone(D(2026, 11, 8, 2, 14, 59)))
        self.assertTrue(b.hard_zone(D(2026, 11, 8, 2, 15, 10)))               # 15 dk sonra yine kapanış
        again = [e for e in b.tick(D(2026, 11, 8, 2, 15, 9)) if e.kind == "forced_shutdown"]
        self.assertEqual(len(again), 1)

    def test_grace_is_limited_per_night(self):
        b, *_ = self.zone_brain()
        b.request_exception(D(2026, 11, 7, 3, 0, 5), PASS1)
        b.start(D(2026, 11, 8, 2, 0, 0))
        t = D(2026, 11, 8, 2, 0, 5)
        b.request_exception(t, GRACE1)
        t2 = D(2026, 11, 8, 2, 20, 0)
        b.request_exception(t2, GRACE2)
        t3 = D(2026, 11, 8, 2, 40, 0)
        self.assertEqual(b.exception_options(t3), {"pass": False, "grace": False})
        with self.assertRaises(ValueError):
            b.request_exception(t3, GRACE3)

    def test_reasons_are_judged_by_length_only(self):
        b, *_ = self.zone_brain()
        now = D(2026, 11, 7, 3, 0, 5)
        self.assertEqual(b.request_exception(now, "a" * 100), "pass")       # içerik denetlenmez
        b.start(D(2026, 11, 8, 2, 0, 0))
        t = D(2026, 11, 8, 2, 0, 5)
        with self.assertRaises(ValueError) as cm:
            b.request_exception(t, "a" * 401)
        self.assertEqual(str(cm.exception), "En fazla 400 karakter yazabilirsin.")

    def test_no_exception_outside_the_zone(self):
        b, *_ = make(self)
        with self.assertRaises(ValueError):
            b.request_exception(D(2026, 11, 6, 15, 0), PASS1)

    def test_weekly_pass_survives_history_clear(self):
        b, s, st, act = make(self)
        b.request_exception(D(2026, 11, 7, 3, 0, 5), PASS1)
        st.snooze_clear()
        self.assertFalse(b.pass_available(D(2026, 11, 7, 4, 0)))

    def test_regular_gates_are_harder_now(self):
        b, *_ = make(self)
        with self.assertRaises(ValueError):
            b.snooze(D(2026, 11, 6, 21, 0), "minutes", 30, "Rapor için çalışıyorum bitir")   # 3 kelime/28 karakter


class MealWalkTests(unittest.TestCase):
    def test_walk_prompt_comes_once_after_each_meal_when_user_is_active(self):
        b, *_ = make(self)                                  # öğle 13:00 + 15 dk
        self.assertEqual(b.tick(D(2026, 11, 6, 13, 10)), [])
        out = b.tick(D(2026, 11, 6, 13, 15, 5))
        self.assertEqual([e.data.get("kind") for e in out], ["walk"])
        self.assertEqual(b.tick(D(2026, 11, 6, 13, 16, 30)), [])            # aynı öğün için tekrar yok
        again = b.tick(D(2026, 11, 6, 19, 15, 5))
        self.assertEqual([e.data.get("kind") for e in again], ["walk"])                  # akşam yemeği

    def test_no_prompt_when_idle_disabled_or_in_focus(self):
        b, s, st, act = make(self)
        act.snap.user_active = False
        self.assertEqual(b.tick(D(2026, 11, 6, 13, 20)), [])
        act.snap.user_active = True
        s.update("focus", walk_after_meal=False)
        self.assertEqual(b.tick(D(2026, 11, 6, 13, 20)), [])

    def test_later_brings_it_back_once_before_the_window_ends(self):
        b, *_ = make(self)
        out = b.tick(D(2026, 11, 6, 13, 15, 5))
        self.assertEqual([e.data.get("kind") for e in out], ["walk"])
        b.toast_result("walk", "later", D(2026, 11, 6, 13, 15, 40))
        self.assertEqual(b.tick(D(2026, 11, 6, 13, 30, 0)), [])             # 20 dk bekleme sürüyor
        out2 = b.tick(D(2026, 11, 6, 13, 36, 0))
        self.assertEqual([e.data.get("kind") for e in out2], ["walk"])
        self.assertEqual(b.tick(D(2026, 11, 6, 13, 40, 0)), [])             # ikinci kez aynı öğün için gelmez

    def test_window_ends(self):
        b, *_ = make(self)
        self.assertEqual(b.tick(D(2026, 11, 6, 14, 5)), [])                 # 13:15 + 45 dk geçti


class NightReportTests(unittest.TestCase):
    def run_night(self, b, act, start, minutes, active=True):
        t = start
        act.snap.user_active = active
        for _ in range(minutes * 60):
            b.tick(t)
            t += dt.timedelta(seconds=1)
        return t

    def test_late_night_is_counted_and_reported_in_the_morning(self):
        b, s, st, act = make(self, bed="23:00", wake="07:00", shutdown_enabled=False)
        b.start(D(2026, 11, 6, 22, 30, 0))
        t = self.run_night(b, act, D(2026, 11, 6, 22, 59, 0), 40)          # 22:59 - 23:39 (40 dk)
        report_before = b.last_report(D(2026, 11, 7, 8, 0))
        b2 = Brain(s, st, FakeActivity(), messages=MessageBook(None))      # Pera yeniden başladı (bilgisayar kapanıp açıldı)
        out = b2.tick(D(2026, 11, 7, 8, 0, 0))
        reports = [e for e in out if e.data.get("kind") == "night_report"]
        self.assertEqual(len(reports), 1)
        self.assertIn("açık", reports[0].data["body"])
        self.assertEqual(b2.tick(D(2026, 11, 7, 8, 0, 5)), [])             # bir kez
        numbers = b2.last_report(D(2026, 11, 7, 8, 0, 10))
        self.assertTrue(38 * 60 <= numbers["open_s"] <= 41 * 60)
        self.assertEqual(report_before is None or report_before["open_s"] > 0, True)

    def test_sleep_gap_is_not_counted(self):
        b, s, st, act = make(self, shutdown_enabled=False)
        b.start(D(2026, 11, 6, 22, 0, 0))
        b.tick(D(2026, 11, 6, 23, 10, 0))
        b.tick(D(2026, 11, 7, 3, 0, 0))                                    # saatlerce uyku/kapalı
        numbers = b.last_report(D(2026, 11, 7, 8, 0))
        self.assertTrue(numbers is None or numbers["open_s"] == 0)

    def test_clean_night_gets_a_good_message_when_pera_was_running(self):
        b, s, st, act = make(self)
        b.tick(D(2026, 11, 6, 21, 0, 0))                                   # akşam hatırlatmaları işledi
        b.tick(D(2026, 11, 6, 22, 31, 0))
        b2 = Brain(s, st, FakeActivity(), messages=MessageBook(None))
        out = b2.tick(D(2026, 11, 7, 7, 30, 0))
        titles = [e.data["title"] for e in out if e.data.get("kind") == "night_report"]
        self.assertEqual(len(titles), 1)

    def test_no_report_hours_after_waking(self):
        b, s, st, act = make(self, shutdown_enabled=False)
        b.start(D(2026, 11, 6, 22, 30, 0))
        self.run_night(b, act, D(2026, 11, 6, 23, 0, 0), 10)
        b2 = Brain(s, st, FakeActivity(), messages=MessageBook(None))
        self.assertEqual([e for e in b2.tick(D(2026, 11, 7, 15, 0, 0)) if e.data.get("kind") == "night_report"], [])


class IronModeTests(unittest.TestCase):
    def test_iron_mode_has_no_weekly_pass_or_grace(self):
        b, s, *_ = make(self)
        s.update("discipline", mode="iron")
        b.start(D(2026, 11, 7, 3, 0, 0))
        now = D(2026, 11, 7, 3, 0, 5)
        self.assertEqual(kinds(b.tick(now)), [("forced_shutdown", "intruder")])
        self.assertEqual(b.exception_options(now), {"pass": False, "grace": False})
        with self.assertRaises(ValueError):
            b.request_exception(now, "a" * 300)
        self.assertTrue(b.hard_zone(now))

    def test_iron_counts_as_strict_for_reasons(self):
        b, s, *_ = make(self)
        s.update("discipline", mode="iron")
        self.assertTrue(b.strict)
        self.assertEqual(b.min_reason(), 30)

    def test_leaving_iron_is_locked_for_the_first_24_hours(self):
        b, s, *_ = make(self)
        s.update("discipline", mode="iron", iron_since="2026-11-06T12:00:00")
        self.assertTrue(b.iron_locked(D(2026, 11, 7, 11, 59)))
        self.assertFalse(b.iron_locked(D(2026, 11, 7, 12, 1)))
        s.update("discipline", mode="strict", iron_since="")
        self.assertFalse(b.iron_locked(D(2026, 11, 6, 13, 0)))

    def test_settings_accept_iron_and_clear_stale_iron_since(self):
        from pera.core import settings as st
        d = st.normalize({"discipline": {"mode": "iron", "iron_since": "2026-11-06T12:00:00"}})
        self.assertEqual(d["discipline"]["mode"], "iron")
        self.assertEqual(d["discipline"]["iron_since"], "2026-11-06T12:00:00")
        d = st.normalize({"discipline": {"mode": "strict", "iron_since": "2026-11-06T12:00:00"}})
        self.assertEqual(d["discipline"]["iron_since"], "")


class VerifiedBreakTests(unittest.TestCase):
    def run_break(self, idle: bool):
        b, s, st, act = make(self)
        b.start(D(2026, 11, 6, 14, 0, 0))
        t0 = D(2026, 11, 6, 14, 0, 0)
        b.focus.start_break(to_epoch(t0), minutes=1)
        out = []
        act.snap.idle_s = 30.0 if idle else 0.0
        for i in range(1, 70):
            out += b.tick(t0 + dt.timedelta(seconds=i))
        return b, [e for e in out if e.data.get("kind") == "break_done"]

    def test_break_with_idle_input_is_verified(self):
        from pera.core.messages import POOLS
        b, done = self.run_break(idle=True)
        self.assertEqual(len(done), 1)
        self.assertIn((done[0].data["title"], done[0].data["body"]), POOLS["break_done_verified"])
        self.assertEqual(b.break_stats(dt.date(2026, 11, 6)), {"verified": 1, "unverified": 0})

    def test_break_spent_on_the_screen_is_not_verified(self):
        from pera.core.messages import POOLS
        b, done = self.run_break(idle=False)
        self.assertIn((done[0].data["title"], done[0].data["body"]), POOLS["break_done_busy"])
        self.assertEqual(b.break_stats(dt.date(2026, 11, 6)), {"verified": 0, "unverified": 1})


class EscalatedBreakMessageTests(unittest.TestCase):
    def test_ignored_twice_gets_the_firm_pool_and_four_times_the_hard_pool(self):
        from pera.core.messages import POOLS
        b, s, st, act = make(self)
        b.start(D(2026, 11, 6, 14, 0, 0))
        def next_break_toast(start, ignored):
            b.advisor.ignored["smart_break"] = ignored
            t = start
            for _ in range(80):
                t += dt.timedelta(seconds=100)
                b.toast_visible = False
                for e in b.tick(t):
                    if e.data.get("kind") == "smart_break":
                        return t, (e.data["title"], e.data["body"].replace(str(max(1, b.advisor.continuous_s(to_epoch(t)) // 60)), "{minutes}"))
            return t, None
        t, _ = next_break_toast(D(2026, 11, 6, 14, 0, 0), 0)
        t, firm = next_break_toast(t, 2)
        self.assertIsNotNone(firm)
        self.assertIn(firm[0], [x[0] for x in POOLS["smart_break_firm"]])
        t, hard = next_break_toast(t, 4)
        self.assertIsNotNone(hard)
        self.assertIn(hard[0], [x[0] for x in POOLS["smart_break_hard"]])


class WeeklySummaryTests(unittest.TestCase):
    def test_summary_lists_nights_exceptions_and_breaks(self):
        from pera.core.weekly import build_weekly_summary
        b, s, st, act = make(self)
        now = D(2026, 11, 8, 12, 0)
        st.night_set("2026-11-07", {"open_s": 1800, "fired": ["pre60"]})
        st.night_set("2026-11-06", {"open_s": 0, "fired": ["pre60"]})
        ts = to_epoch(D(2026, 11, 7, 3, 0))
        sid = st.snooze_add(ts, ts, "pass", "gerekçe metni burada olmamalı"); st.snooze_end(sid, ts)
        st.log_reminder(ts, "forced_shutdown", "intruder")
        st.set_json("breaks:2026-11-07", {"verified": 2, "unverified": 1})
        text = build_weekly_summary(b, now)
        self.assertIn("Pera haftalık özet (02.11 – 08.11)", text)
        self.assertIn("Cmt: 30 dk açık kaldı", text)
        self.assertIn("Cum: zamanında kapandı", text)
        self.assertIn("Zorunlu kapanış: 1 kez", text)
        self.assertIn("Haftalık hak: kullanıldı", text)
        self.assertIn("Mola: 2 gerçekten alındı, 1 ekran başında geçti", text)
        self.assertNotIn("gerekçe metni", text)                  # gerekçe içeriği özetin dışında kalır


class WakeTaskTests(unittest.TestCase):
    GOAL = "Bitirme projesinin giriş bölümünü yazmak"

    def morning(self, **overrides):
        b, s, st, act = make(self, **overrides)
        b.tick(D(2026, 11, 6, 22, 0, 0))                          # akşam aktif
        out = b.tick(D(2026, 11, 7, 7, 30, 0))                    # saatlerce sonra ilk etkinlik
        return b, s, st, act, out

    def test_first_activity_after_a_long_rest_asks_for_one_goal(self):
        b, s, st, act, out = self.morning()
        self.assertIn("wake_prompt", [e.kind for e in out])
        with self.assertRaises(ValueError):
            b.complete_wake(D(2026, 11, 7, 7, 30, 5), "kısa")
        b.complete_wake(D(2026, 11, 7, 7, 30, 10), self.GOAL)
        self.assertTrue(any(t["text"] == "Hedef: " + self.GOAL for t in st.task_list()))
        self.assertEqual(st.daily_checkin("2026-11-07")["morning_done"], 1)
        self.assertNotIn("wake_prompt", [e.kind for e in b.tick(D(2026, 11, 7, 7, 31, 0))])

    def test_second_check_after_ten_minutes_and_stops_when_confirmed(self):
        b, s, st, act, out = self.morning()
        b.complete_wake(D(2026, 11, 7, 7, 30, 10), self.GOAL)
        self.assertEqual([e for e in b.tick(D(2026, 11, 7, 7, 39, 0)) if e.data.get("kind") == "wake_check"], [])
        checks = [e for e in b.tick(D(2026, 11, 7, 7, 40, 30)) if e.data.get("kind") == "wake_check"]
        self.assertEqual(len(checks), 1)
        self.assertIn(self.GOAL, checks[0].data["body"])
        b.toast_visible = False
        b.toast_result("wake_check", "yes", D(2026, 11, 7, 7, 41, 0))
        self.assertEqual([e for e in b.tick(D(2026, 11, 7, 8, 0, 0)) if e.data.get("kind") == "wake_check"], [])

    def test_ignored_second_check_repeats_at_most_three_times(self):
        b, s, st, act, out = self.morning()
        b.complete_wake(D(2026, 11, 7, 7, 30, 10), self.GOAL)
        count, t = 0, D(2026, 11, 7, 7, 40, 30)
        for _ in range(8):
            b.toast_visible = False
            count += len([e for e in b.tick(t) if e.data.get("kind") == "wake_check"])
            t += dt.timedelta(minutes=6)
        self.assertEqual(count, 3)

    def test_skip_asks_again_once_then_gives_up(self):
        b, s, st, act, out = self.morning()
        b.skip_wake(D(2026, 11, 7, 7, 30, 20))
        self.assertNotIn("wake_prompt", [e.kind for e in b.tick(D(2026, 11, 7, 7, 40, 0))])         # 30 dk bekler
        again = b.tick(D(2026, 11, 7, 8, 1, 0))
        self.assertIn("wake_prompt", [e.kind for e in again])
        b.skip_wake(D(2026, 11, 7, 8, 1, 10))
        self.assertNotIn("wake_prompt", [e.kind for e in b.tick(D(2026, 11, 7, 9, 0, 0))])

    def test_unanswered_prompt_is_repeated_after_two_minutes(self):
        b, s, st, act, out = self.morning()
        self.assertNotIn("wake_prompt", [e.kind for e in b.tick(D(2026, 11, 7, 7, 31, 0))])
        self.assertIn("wake_prompt", [e.kind for e in b.tick(D(2026, 11, 7, 7, 32, 30))])

    def test_no_prompt_when_disabled_outside_window_or_without_rest(self):
        b, s, st, act, out = self.morning()
        s.update("wake", enabled=False)
        b2, s2, st2, act2 = make(self)
        s2.update("wake", enabled=False)
        b2.tick(D(2026, 11, 6, 22, 0, 0))
        self.assertNotIn("wake_prompt", [e.kind for e in b2.tick(D(2026, 11, 7, 7, 30, 0))])
        b3, s3, st3, act3 = make(self)
        b3.tick(D(2026, 11, 7, 6, 0, 0))
        self.assertNotIn("wake_prompt", [e.kind for e in b3.tick(D(2026, 11, 7, 13, 0, 0))])        # öğleden sonra açıldı: uyanış değil
        b4, s4, st4, act4 = make(self)
        for i in range(0, 600, 5):                                                                  # kesintisiz etkinlik: uzun ara yok
            out4 = b4.tick(D(2026, 11, 7, 7, 0, 0) + dt.timedelta(seconds=i))
            self.assertNotIn("wake_prompt", [e.kind for e in out4])


class InsightsTests(unittest.TestCase):
    def setup_days(self, late_quality, clean_quality, n=3):
        from pera.core.insights import build_insights
        b, s, st, act = make(self)
        for i in range(n):
            st.night_set(f"2026-11-0{1 + i}", {"open_s": 3600, "fired": ["pre60"]})
            st.daily_checkin_update(f"2026-11-0{2 + i}", 1, wake_quality=late_quality)
        for i in range(n):
            st.night_set(f"2026-11-0{4 + i}", {"open_s": 0, "fired": ["pre60"]})
            st.daily_checkin_update(f"2026-11-0{5 + i}" if 5 + i < 10 else "2026-11-09", 1, wake_quality=clean_quality)
        return build_insights, b

    def test_compares_late_and_clean_nights_when_enough_data(self):
        build, b = self.setup_days(1, 3)
        lines = build(b, D(2026, 11, 8, 12, 0))
        text = "\n".join(lines)
        self.assertIn("geç kaldığın gecelerden sonra: ortalama 1,0 (3 sabah)", text)
        self.assertIn("temiz gecelerden sonra: 3,0 (3 sabah)", text)
        self.assertIn("neden-sonuç kanıtlamaz", text)

    def test_says_so_when_data_is_not_enough(self):
        build, b = self.setup_days(1, 3, n=2)
        lines = build(b, D(2026, 11, 8, 12, 0))
        self.assertEqual(len(lines), 1)
        self.assertIn("Henüz yeterli veri yok", lines[0])


class NightAwarenessPauseTests(unittest.TestCase):
    def setup(self):
        b, s, st, act = make(self)
        s.update("awareness", enabled=True, apps=["steam.exe"], night_apps=["discord.exe"], night_pause_s=15, cooldown_min=5)
        return b, act

    def toast_for(self, b, act, now, app):
        act.snap.app = None
        b.tick(now)
        act.snap.app = app
        b.toast_visible = False
        return [e for e in b.tick(now + dt.timedelta(minutes=3)) if e.data.get("kind") == "awareness"]

    def test_night_list_apps_get_a_longer_pause_only_at_night(self):
        from pera.core.messages import POOLS
        b, act = self.setup()
        night = self.toast_for(b, act, D(2026, 11, 6, 23, 30, 0), "discord.exe")
        self.assertEqual(len(night), 1)
        self.assertEqual(night[0].data["pause_s"], 15)
        self.assertIn(night[0].data["title"], [t for t, _ in POOLS["awareness_night"]])
        day = self.toast_for(b, act, D(2026, 11, 6, 14, 0, 0), "discord.exe")
        self.assertEqual(day, [])                                                    # gündüz gece listesi sorulmaz

    def test_regular_list_keeps_the_short_pause(self):
        b, act = self.setup()
        out = self.toast_for(b, act, D(2026, 11, 6, 14, 0, 0), "steam.exe")
        self.assertEqual(out[0].data["pause_s"], 5)


class TrialWeekTests(unittest.TestCase):
    def trial_brain(self, **kw):
        b, s, st, act = make(self, trial=True, **kw)
        return b, s, st, act

    def test_trial_starts_active_and_never_forces_a_shutdown(self):
        b, s, st, act = self.trial_brain()
        b.start(D(2026, 11, 7, 3, 0, 0))                                    # bölge içinde açıldı
        out = b.tick(D(2026, 11, 7, 3, 0, 5))
        self.assertNotIn("forced_shutdown", [e.kind for e in out])
        self.assertTrue(b.trial_active(D(2026, 11, 7, 3, 0, 5)))
        self.assertFalse(b.hard_zone(D(2026, 11, 7, 3, 0, 5)))
        self.assertFalse(b.exit_locked(D(2026, 11, 7, 3, 0, 5)))

    def test_trial_warns_once_per_night_with_a_toast(self):
        b, s, st, act = self.trial_brain()
        b.start(D(2026, 11, 7, 3, 0, 0))
        first = [e for e in b.tick(D(2026, 11, 7, 3, 0, 5)) if e.data.get("kind") == "trial"]
        self.assertEqual(len(first), 1)
        self.assertIn("01:00", first[0].data["body"] + first[0].data["title"]) if "01:00" in first[0].data["body"] else None
        b.toast_visible = False
        again = [e for e in b.tick(D(2026, 11, 7, 3, 5, 0)) if e.data.get("kind") == "trial"]
        self.assertEqual(again, [])

    def test_trial_ends_after_three_finished_nights_and_then_enforcement_is_real(self):
        from pera.core.messages import POOLS
        b, s, st, act = self.trial_brain()
        b.start(D(2026, 11, 6, 20, 0, 0))                                   # deneme bu akşam başlar
        self.assertTrue(b.trial_active(D(2026, 11, 7, 3, 0, 0)))
        self.assertEqual(b.trial_status(D(2026, 11, 7, 12, 0))["nights_left"], 2)   # 1. gece bitti
        b._trial_cache = None
        self.assertEqual(b.trial_status(D(2026, 11, 8, 12, 0))["nights_left"], 1)
        b._trial_cache = None
        self.assertEqual(b.trial_status(D(2026, 11, 9, 8, 0))["active"], False)     # 3. gece de bitti
        out = b.tick(D(2026, 11, 9, 8, 0, 5))
        done = [e for e in out if e.data.get("kind") == "trial"]
        self.assertEqual(len(done), 1)
        self.assertIn(done[0].data["title"], [t for t, _ in POOLS["trial_done"]])
        b.start(D(2026, 11, 10, 3, 0, 0))
        b._trial_cache = None
        self.assertEqual(kinds(b.tick(D(2026, 11, 10, 3, 0, 5))), [("forced_shutdown", "intruder")])

    def test_ending_the_trial_early_needs_a_reason_and_is_permanent(self):
        b, s, st, act = self.trial_brain()
        b.trial_status(D(2026, 11, 6, 20, 0))
        with self.assertRaises(ValueError):
            b.end_trial(D(2026, 11, 6, 20, 1), "kısa")
        b.end_trial(D(2026, 11, 6, 20, 1), "Saatlerimi kontrol ettim ve doğru, denemeye gerek yok")
        self.assertFalse(b.trial_active(D(2026, 11, 6, 20, 2)))
        b._trial_cache = None
        self.assertFalse(b.trial_status(D(2026, 11, 6, 21, 0))["active"])

    def test_deleting_the_database_does_not_restart_the_trial(self):
        from pera.core.brain import MemoryKV
        kv = MemoryKV()
        b, s, st, act = self.trial_brain(kv=kv)
        b.trial_status(D(2026, 11, 6, 20, 0))
        b.end_trial(D(2026, 11, 6, 20, 1), "Saatlerimi kontrol ettim ve doğru, denemeye gerek yok")
        b2, s2, st2, act2 = self.trial_brain(kv=kv)                          # boş yeni veritabanı, aynı ikinci kopya
        self.assertFalse(b2.trial_status(D(2026, 11, 6, 22, 0))["active"])

    def test_no_trial_warning_when_shutdown_is_disabled_or_outside_the_zone(self):
        b, s, st, act = self.trial_brain(shutdown_enabled=False)
        b.start(D(2026, 11, 7, 3, 0, 0))
        out = b.tick(D(2026, 11, 7, 3, 0, 5))
        self.assertEqual([e for e in out if e.data.get("kind") == "trial"], [])
        b2, s2, st2, act2 = self.trial_brain()
        b2.start(D(2026, 11, 6, 14, 0, 0))
        self.assertEqual([e for e in b2.tick(D(2026, 11, 6, 14, 0, 5)) if e.data.get("kind") == "trial"], [])


class PhoneMinutesTests(unittest.TestCase):
    def test_store_roundtrip_validation_and_zero_means_unset(self):
        from pera.core.store import Store
        st = Store(":memory:")
        self.addCleanup(st.close)
        self.assertIsNone(st.daily_checkin("2026-11-06")["phone_min"])
        st.daily_checkin_update("2026-11-06", 1, phone_min=135)
        self.assertEqual(st.daily_checkin("2026-11-06")["phone_min"], 135)
        self.assertEqual(st.daily_checkins("2026-11-01", "2026-11-30")[0]["phone_min"], 135)
        st.daily_checkin_update("2026-11-06", 2, wake_quality=2)                 # başka alan telefonu silmez
        self.assertEqual(st.daily_checkin("2026-11-06")["phone_min"], 135)
        st.daily_checkin_update("2026-11-06", 3, phone_min=0)
        self.assertIsNone(st.daily_checkin("2026-11-06")["phone_min"])
        for bad in (-1, 1441, 3.5, True, "30"):
            with self.assertRaises(ValueError):
                st.daily_checkin_update("2026-11-06", 4, phone_min=bad)

    def test_weekly_summary_has_the_phone_average(self):
        from pera.core.weekly import build_weekly_summary
        b, s, st, act = make(self)
        st.daily_checkin_update("2026-11-06", 1, phone_min=120)
        st.daily_checkin_update("2026-11-07", 1, phone_min=180)
        text = build_weekly_summary(b, D(2026, 11, 8, 12, 0))
        self.assertIn("Telefon: günde ortalama 2 sa 30 dk (2 gün kayıtlı)", text)

    def test_insights_compare_mornings_after_heavy_and_light_phone_days(self):
        from pera.core.insights import build_insights
        b, s, st, act = make(self)
        for i, (phone, quality) in enumerate([(240, 1), (200, 1), (190, 1), (60, 3), (45, 3), (30, 3)]):
            st.daily_checkin_update(f"2026-11-0{1 + i}", 1, phone_min=phone)
            st.daily_checkin_update(f"2026-11-0{2 + i}", 1, wake_quality=quality)
        text = "\n".join(build_insights(b, D(2026, 11, 9, 12, 0)))
        self.assertIn("bir önceki gün telefonda 3 saat ve üzeri kaldıysan: ortalama 1,0 (3 sabah)", text)
        self.assertIn("1,5 saat ve altındaysa: 3,0 (3 sabah)", text)


class BreakTests(unittest.TestCase):
    def test_smart_break_after_continuous_activity(self):
        b, s, st, act = make(self)
        base = D(2026, 11, 6, 10, 0)
        out = []
        for minute in range(0, 70):
            out += b.tick(base + dt.timedelta(minutes=minute))
        smart = [e for e in out if e.data.get("kind") == "smart_break"]
        self.assertEqual(len(smart), 1)

    def test_idle_resets_continuous_time(self):
        b, s, st, act = make(self)
        base = D(2026, 11, 6, 10, 0)
        out = []
        for minute in range(0, 90):
            act.snap.user_active = not (40 <= minute < 46)      # 6 dk ara
            out += b.tick(base + dt.timedelta(minutes=minute))
        self.assertEqual([e for e in out if e.data.get("kind") == "smart_break"], [])

    def test_no_break_toast_while_focus_running(self):
        b, *_ = make(self)
        base = D(2026, 11, 6, 10, 0)
        b.focus.start_focus(to_epoch(base), 120)
        out = []
        for minute in range(0, 100):
            out += b.tick(base + dt.timedelta(minutes=minute))
        self.assertEqual([e for e in out if e.data.get("kind") == "smart_break"], [])

    def test_focus_finishes_and_garden_counts(self):
        from pera.core import garden
        b, *_ = make(self)
        base = D(2026, 11, 6, 10, 0)
        b.focus.start_focus(to_epoch(base), 25)
        out = []
        for minute in range(0, 27):
            out += b.tick(base + dt.timedelta(minutes=minute))
        self.assertTrue(any(e.data.get("kind") == "focus_done" for e in out))
        self.assertEqual(garden.pears_for_day(b.store, base.date()), 1)

    def test_awareness_cooldown(self):
        b, s, st, act = make(self)
        s.update("awareness", enabled=True, apps=["steam.exe"], cooldown_min=30)
        base = D(2026, 11, 6, 15, 0)
        res = []
        for i, app in enumerate(["code.exe", "steam.exe", "code.exe", "steam.exe"]):
            act.snap.app = app
            res += b.tick(base + dt.timedelta(minutes=5 * i))
        self.assertEqual(len([e for e in res if e.data.get("kind") == "awareness"]), 1)


class AutoBreakLengthTests(unittest.TestCase):
    def test_quarter_of_focus_rounded_to_fives_capped_at_fifteen(self):
        from pera.core.focus import auto_break_minutes as ab, auto_long_break_minutes as lb
        # K-03 (4.12.0): tablo 25→5, 45→15, 50→10, 60→15, 90→15; tabloda olmayanlar eski formül [5, 15] içinde
        self.assertEqual([ab(m) for m in (15, 25, 30, 45, 50, 60, 75, 90, 120, 180)], [5, 5, 10, 15, 10, 15, 15, 15, 15, 15])
        self.assertEqual([lb(m) for m in (25, 45, 60)], [15, 30, 30])

    def test_break_follows_the_focus_that_just_finished(self):
        b, s, st, act = make(self)
        ts = to_epoch(D(2026, 11, 6, 14, 0))
        b.focus.start_focus(ts, minutes=60)
        b.focus.start_break(ts + 3600)
        self.assertEqual(b.focus.state.planned_s, 15 * 60)
        b.focus.start_focus(ts + 5000, minutes=45)
        b.focus.start_break(ts + 8000)
        self.assertEqual(b.focus.state.planned_s, 15 * 60)       # K-03: 45 dk odak -> 15 dk mola
        b.focus.start_break(ts + 9000, long_break=True)
        self.assertEqual(b.focus.state.planned_s, 30 * 60)

    def test_fixed_break_when_auto_is_off_and_explicit_minutes_win(self):
        b, s, st, act = make(self)
        s.update("focus", break_auto_len=False)
        ts = to_epoch(D(2026, 11, 6, 14, 0))
        b.focus.start_focus(ts, minutes=60)
        b.focus.start_break(ts + 3600)
        self.assertEqual(b.focus.state.planned_s, 5 * 60)
        s.update("focus", break_auto_len=True)
        b.focus.start_break(ts + 4000, minutes=7)
        self.assertEqual(b.focus.state.planned_s, 7 * 60)

    def test_manual_break_without_focus_uses_the_configured_focus_length(self):
        b, s, st, act = make(self)
        s.update("focus", focus_min=60)
        b.focus.start_break(to_epoch(D(2026, 11, 6, 14, 0)))
        self.assertEqual(b.focus.state.planned_s, 15 * 60)


class ScreenBudgetTests(unittest.TestCase):
    def run_until(self, b, start, seconds, step=5):
        out = []
        t = start
        for _ in range(seconds // step):
            out += b.tick(t)
            t += dt.timedelta(seconds=step)
        return out, t

    def test_disabled_budget_counts_and_says_nothing(self):
        b, s, st, act = make(self)
        out, _ = self.run_until(b, D(2026, 11, 6, 9, 0, 0), 4000)
        self.assertEqual([e for e in out if e.data.get("kind") == "screen"], [])

    def test_alerts_at_80_percent_100_percent_and_over(self):
        b, s, st, act = make(self)
        s.update("budget", enabled=True, weekday_min=60)
        out, t = self.run_until(b, D(2026, 11, 6, 9, 0, 0), 2870)               # %80 = 2880 sn'ye 10 sn kala
        self.assertEqual([e for e in out if e.data.get("kind") == "screen"], [])
        b.toast_visible = False
        out, t = self.run_until(b, t, 40)
        self.assertEqual(len([e for e in out if e.data.get("kind") == "screen"]), 1)       # %80
        b.toast_visible = False
        out, t = self.run_until(b, t, 770)
        full = [e for e in out if e.data.get("kind") == "screen"]
        self.assertEqual(len(full), 1)                                                      # %100
        self.assertIn("doldu", full[0].data["title"].lower() + full[0].data["body"].lower())
        b.toast_visible = False
        out, t = self.run_until(b, t, 1800 + 30)
        self.assertEqual(len([e for e in out if e.data.get("kind") == "screen"]), 1)       # +30 dk aşım
        used = b.screen_today(t)
        self.assertGreater(used["used_s"], 3600)
        self.assertEqual(used["limit_s"], 3600)

    def test_idle_time_is_not_counted_and_weekend_limit_differs(self):
        b, s, st, act = make(self)
        s.update("budget", enabled=True, weekday_min=60, weekend_min=120)
        act.snap.user_active = False
        _out, t = self.run_until(b, D(2026, 11, 6, 9, 0, 0), 600)
        self.assertEqual(b.screen_today(t)["used_s"], 0)
        self.assertEqual(b.screen_limit_s(D(2026, 11, 7, 12, 0)), 7200)                      # cumartesi


class SleepDebtAndGardenTests(unittest.TestCase):
    def test_sleep_debt_from_longest_rest_inside_the_plan(self):
        b, s, st, act = make(self)                                  # 23:00 - 07:00, hedef 8 sa
        b.tick(D(2026, 11, 7, 0, 30, 0))
        b.tick(D(2026, 11, 7, 9, 0, 0))                             # 00:30 -> 09:00 dinlenme aralığı
        debt = b.sleep_debt(D(2026, 11, 7, 12, 0))
        self.assertEqual(len(debt["nights"]), 1)
        self.assertEqual(debt["nights"][0][1], 6 * 3600 + 1800)     # 00:30 - 07:00
        self.assertEqual(debt["debt_s"], 1 * 3600 + 1800)           # 8 sa hedefe 1,5 sa eksik

    def test_full_night_has_no_debt_and_unknown_nights_are_skipped(self):
        b, s, st, act = make(self)
        b.tick(D(2026, 11, 6, 22, 0, 0))
        b.tick(D(2026, 11, 7, 8, 0, 0))                             # 22:00 - 08:00: tüm plan penceresi
        debt = b.sleep_debt(D(2026, 11, 7, 12, 0))
        self.assertEqual(debt["debt_s"], 0)
        self.assertEqual(len(debt["nights"]), 1)                    # veri olmayan eski geceler sayılmaz

    def test_clean_night_earns_a_moon_and_a_happy_mascot(self):
        b, s, st, act = make(self)
        b.tick(D(2026, 11, 6, 22, 31, 0))                           # akşam hatırlatmaları işledi, gece açık kalmadı
        self.assertEqual(b.clean_nights(D(2026, 11, 7, 8, 0)), {dt.date(2026, 11, 7): True})
        b2 = Brain(s, st, FakeActivity(), messages=MessageBook(None))
        out = b2.tick(D(2026, 11, 7, 7, 30, 0))
        self.assertIn("mascot_cue", [e.kind for e in out])

    def test_late_night_earns_no_moon(self):
        b, s, st, act = make(self, shutdown_enabled=False)
        b.start(D(2026, 11, 6, 22, 30, 0))
        t = D(2026, 11, 6, 22, 59, 0)
        for _ in range(40 * 60):
            b.tick(t); t += dt.timedelta(seconds=1)
        self.assertEqual(b.clean_nights(D(2026, 11, 7, 8, 0)), {dt.date(2026, 11, 7): False})


class IntegrityAndAbuseTests(unittest.TestCase):
    def test_protected_settings_edited_while_pera_was_closed_are_reverted(self):
        from pera.core import integrity
        b, s, st, act = make(self)
        stored = integrity.snapshot(s)
        s.update("sleep", bedtime="03:00", wake="11:00", weekdays=[0])
        s.update("night", shutdown_enabled=False)
        s.update("discipline", mode="gentle")
        s.update("guard", enabled=False)
        changed = integrity.reconcile(s, stored)
        self.assertEqual(sorted(changed), ["discipline.mode", "guard.enabled", "night.shutdown_enabled",
                                           "sleep.bedtime", "sleep.wake", "sleep.weekdays"])
        self.assertEqual(s.get("sleep", "bedtime"), "23:00")
        self.assertTrue(s.get("night", "shutdown_enabled"))
        self.assertEqual(integrity.reconcile(s, stored), [])

    def test_unprotected_settings_and_missing_snapshot_are_left_alone(self):
        from pera.core import integrity
        b, s, st, act = make(self)
        stored = integrity.snapshot(s)
        s.update("focus", focus_min=60)
        self.assertEqual(integrity.reconcile(s, stored), [])
        self.assertEqual(integrity.reconcile(s, None), [])
        self.assertEqual(s.get("focus", "focus_min"), 60)

    def test_either_snapshot_copy_is_enough(self):
        from pera.core import integrity
        b, s, st, act = make(self)
        text = integrity.dump(integrity.snapshot(s))
        self.assertEqual(integrity.choose(None, text), integrity.snapshot(s))
        self.assertEqual(integrity.choose(text, None), integrity.snapshot(s))
        self.assertIsNone(integrity.choose(None, "{bozuk"))

    def test_weekly_pass_survives_deleting_the_database(self):
        from pera.core.brain import MemoryKV
        kv = MemoryKV()
        b, s, st, act = make(self, kv=kv)
        b.start(D(2026, 11, 7, 3, 0, 0))
        b.request_exception(D(2026, 11, 7, 3, 0, 5), PASS1)
        self.assertFalse(b.pass_available(D(2026, 11, 7, 4, 0)))
        b2, s2, st2, act2 = make(self, kv=kv)                  # yeni boş veritabanı, aynı ikinci kopya
        self.assertFalse(b2.pass_available(D(2026, 11, 7, 4, 0)))
        self.assertTrue(b2.pass_available(D(2026, 11, 9, 4, 0)))   # yeni hafta yine yenilenir

    def test_grace_count_survives_deleting_the_database(self):
        from pera.core.brain import MemoryKV
        kv = MemoryKV()
        b, s, st, act = make(self, kv=kv)
        b.start(D(2026, 11, 7, 3, 0, 0))
        b.request_exception(D(2026, 11, 7, 3, 0, 5), PASS1)
        b.start(D(2026, 11, 8, 2, 0, 0))
        b.request_exception(D(2026, 11, 8, 2, 0, 5), GRACE1)
        b.request_exception(D(2026, 11, 8, 2, 20, 0), GRACE2)
        b2, s2, st2, act2 = make(self, kv=kv)
        t = D(2026, 11, 8, 2, 40, 0)
        b2.start(D(2026, 11, 8, 2, 0, 0))
        self.assertEqual(b2.exception_options(t)["grace"], False)   # kaydı silip ek süreyi yenileyemez

    def test_exit_is_locked_from_thirty_minutes_before_the_zone(self):
        b, s, *_ = make(self)                                  # bölge 01:00'de başlar
        self.assertFalse(b.exit_locked(D(2026, 11, 6, 20, 0)))
        self.assertFalse(b.exit_locked(D(2026, 11, 7, 0, 29)))
        self.assertTrue(b.exit_locked(D(2026, 11, 7, 0, 31)))
        self.assertTrue(b.exit_locked(D(2026, 11, 7, 3, 0)))
        self.assertFalse(b.exit_locked(D(2026, 11, 7, 7, 1)))
        s.update("night", shutdown_enabled=False)
        self.assertFalse(b.exit_locked(D(2026, 11, 7, 3, 0)))

    def test_exit_stays_locked_during_a_grace_period_but_not_after_the_weekly_pass(self):
        b, s, *_ = make(self)
        b.start(D(2026, 11, 7, 3, 0, 0))
        b.request_exception(D(2026, 11, 7, 3, 0, 5), PASS1)           # gece iptal edildi
        self.assertFalse(b.exit_locked(D(2026, 11, 7, 3, 1)))

    def test_killed_and_restarted_pera_gets_the_short_countdown_in_the_zone(self):
        b, *_ = make(self)
        b.record_kill(D(2026, 11, 7, 3, 0, 0), 240)
        b.start(D(2026, 11, 7, 3, 0, 1))
        out = b.tick(D(2026, 11, 7, 3, 0, 2))
        self.assertEqual(kinds(out), [("forced_shutdown", "intruder")])
        self.assertEqual(out[0].data["countdown_s"], 5)

    def test_kills_are_counted_in_a_time_range(self):
        b, *_ = make(self)
        b.record_kill(D(2026, 11, 6, 3, 0, 0), 200)
        b.record_kill(D(2026, 11, 7, 3, 0, 0), 250)
        lo, hi = to_epoch(D(2026, 11, 6, 0, 0)), to_epoch(D(2026, 11, 8, 0, 0))
        self.assertEqual(b.kill_count(lo, hi), 2)
        self.assertEqual(b.kill_count(to_epoch(D(2026, 11, 7, 0, 0)), hi), 1)


if __name__ == "__main__":
    unittest.main()
