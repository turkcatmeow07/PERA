"""Tur 4 (4.13.0): bildirim profili, zor gün tonu, "eğer X ise Y" kuralları, açık işler. Saf mantık + Brain; Qt yok."""
from __future__ import annotations

import datetime as dt
import json
import re
import tempfile
import unittest
from pathlib import Path

from pera.activity.service import Snapshot
from pera.core import ifthen, messages, profiles, tasklist
from pera.core import settings as st
from pera.core.brain import Brain
from pera.core.clock import to_epoch
from pera.core.exportdata import export_json
from pera.core.messages import POOLS, SOFT_POOLS, MessageBook
from pera.core.reminders import BreakAdvisor
from pera.core.settings import Settings
from pera.core.store import Store

D = dt.datetime


class FakeActivity:
    def __init__(self):
        self.snap = Snapshot(ts=1, user_active=True, notification="ok")

    def snapshot(self):
        return self.snap


def make(testcase, now=D(2026, 11, 6, 14, 0), bed="23:00", wake="07:00"):
    s, _ = Settings.load(None)
    s.update("sleep", bedtime=bed, wake=wake)
    store = Store(":memory:")
    testcase.addCleanup(store.close)
    b = Brain(s, store, FakeActivity(), messages=MessageBook(None), trial=False, clock=lambda: now)
    return b, s, store


def kinds(effects):
    return [(e.kind, e.data.get("kind") or e.data.get("mode")) for e in effects]


# ---- T4.1 bildirim profili ---------------------------------------------------------------------------

class ProfileTests(unittest.TestCase):
    def apply(self, s: Settings, key: str) -> None:
        for section, name, value in profiles.values_for(key):
            s.update(section, **{name: value})

    def test_defaults_match_balanced(self):
        s, _ = Settings.load(None)
        self.assertEqual(profiles.detect(s.get), "balanced")

    def test_every_profile_roundtrips_through_settings(self):
        s, _ = Settings.load(None)
        for key in profiles.ORDER:
            self.apply(s, key)
            self.assertEqual(profiles.detect(s.get), key)

    def test_changing_one_value_makes_it_custom(self):
        s, _ = Settings.load(None)
        self.apply(s, "calm")
        s.update("reminders", daily_budget=5)
        self.assertEqual(profiles.detect(s.get), profiles.CUSTOM)

    def test_profiles_only_touch_reminder_and_notification_settings(self):
        allowed = {("reminders", "intensity"), ("reminders", "daily_budget"), ("reminders", "escalation"), ("notifications", "mode")}
        self.assertEqual(set(profiles.TOUCHED), allowed)
        for section, _name in profiles.TOUCHED:
            self.assertNotIn(section, ("sleep", "night", "discipline", "guard", "wake"))

    def test_applying_a_profile_leaves_night_lock_settings_untouched(self):
        s, _ = Settings.load(None)
        before = {k: s.get(k) for k in ("sleep", "night", "discipline", "guard", "wake")}
        for key in profiles.ORDER:
            self.apply(s, key)
        self.assertEqual(before, {k: s.get(k) for k in before})

    def test_values_are_valid_settings(self):
        for key in profiles.ORDER:
            s, _ = Settings.load(None)
            self.apply(s, key)
            for section, name, value in profiles.values_for(key):
                self.assertEqual(s.get(section, name), value, (key, section, name))

    def test_profiles_differ_in_the_expected_direction(self):
        calm, bal, strict = (dict(((s, k), v) for s, k, v in profiles.values_for(x)) for x in profiles.ORDER)
        self.assertLess(calm[("reminders", "daily_budget")], bal[("reminders", "daily_budget")])
        self.assertLess(bal[("reminders", "daily_budget")], strict[("reminders", "daily_budget")])
        self.assertFalse(calm[("reminders", "escalation")])

    def test_calm_profile_stops_break_warning_escalation(self):
        adv = BreakAdvisor()
        adv.ignored["smart_break"] = 5
        self.assertEqual(adv.tier("smart_break"), 2)
        adv.escalate = False
        self.assertEqual(adv.tier("smart_break"), 0)

    def test_brain_applies_escalation_setting_each_tick(self):
        b, s, _ = make(self)
        s.update("reminders", escalation=False)
        b.tick(D(2026, 11, 6, 14, 0))
        self.assertFalse(b.advisor.escalate)
        s.update("reminders", escalation=True)
        b.tick(D(2026, 11, 6, 14, 1))
        self.assertTrue(b.advisor.escalate)

    def test_old_settings_file_gets_default_escalation(self):
        d = st.normalize({"reminders": {"intensity": "low", "daily_budget": 3}})
        self.assertTrue(d["reminders"]["escalation"])
        self.assertEqual(d["ifthen"], {"enabled": True, "rules": []})


# ---- T4.2 zor gün -------------------------------------------------------------------------------------

class HardDayTests(unittest.TestCase):
    def test_flag_is_per_day_and_reversible(self):
        b, _s, _st = make(self)
        self.assertFalse(b.hard_day())
        b.set_hard_day(True)
        self.assertTrue(b.hard_day())
        self.assertFalse(b.hard_day(D(2026, 11, 7, 10, 0)))           # ertesi gün kendiliğinden biter
        b.set_hard_day(False)
        self.assertFalse(b.hard_day())

    def test_task_limit_is_small_goal_on_hard_day(self):
        b, _s, _st = make(self)
        self.assertEqual(b.daily_task_limit(), 3)
        b.set_hard_day(True)
        self.assertEqual(b.daily_task_limit(), 1)

    def test_reminder_budget_is_halved(self):
        b, s, store = make(self)
        s.update("reminders", daily_budget=8)
        ts = to_epoch(D(2026, 11, 6, 14, 0))
        lo = to_epoch(D(2026, 11, 6, 0, 0))
        for i in range(4):
            store.log_reminder(lo + 60 + i, "water", "shown")
        snap = Snapshot(ts=1, user_active=True, notification="ok")
        self.assertTrue(b._allowed("awareness", ts, snap, False))
        b.set_hard_day(True)
        self.assertFalse(b._allowed("awareness", ts, snap, False))     # 8 -> 4: dolu
        s.update("reminders", daily_budget=1)
        store2_ok = b._allowed("awareness", ts, snap, False)
        self.assertFalse(store2_ok)                                      # 4 kayıt var; 1 -> en az 1, yine dolu
        s.update("reminders", daily_budget=0)
        self.assertFalse(b._allowed("awareness", ts, snap, False))

    def test_budget_halving_never_reaches_zero_for_positive_budget(self):
        b, s, _st = make(self)
        s.update("reminders", daily_budget=1)
        b.set_hard_day(True)
        ts = to_epoch(D(2026, 11, 6, 14, 0))
        self.assertTrue(b._allowed("awareness", ts, Snapshot(ts=1, user_active=True, notification="ok"), False))

    def test_soft_tone_only_on_hard_day(self):
        b, _s, _st = make(self)
        now = D(2026, 11, 6, 22, 40)
        normal_titles = {t for t, _ in POOLS["nag"]}
        soft_titles = {t for t, _ in SOFT_POOLS["nag"]}
        self.assertIn(b.messages.pick("nag", now)[0], normal_titles)
        b.set_hard_day(True)
        self.assertIn(b.messages.pick("nag", now)[0], soft_titles)
        self.assertIn(b.messages.pick("forced_deadline", now)[0], {t for t, _ in SOFT_POOLS["forced_deadline"]})
        b.set_hard_day(False)
        self.assertIn(b.messages.pick("nag", now)[0], normal_titles)

    def test_soft_pools_are_consistent_with_normal_pools(self):
        field = re.compile(r"\{(\w+)\}")
        for ctx, pool in SOFT_POOLS.items():
            self.assertIn(ctx, POOLS, ctx)
            normal_fields = set().union(*(set(field.findall(t + b)) for t, b in POOLS[ctx]))
            for title, body in pool:
                self.assertTrue(title.strip() and body.strip(), ctx)
                self.assertLessEqual(set(field.findall(title + body)), normal_fields, (ctx, title))
                self.assertNotRegex(title + body, r":[PD]\b", ctx)          # alay işareti yok

    def test_soft_message_fills_fields(self):
        b, _s, _st = make(self)
        b.set_hard_day(True)
        title, body = b.messages.pick("smart_break_firm", D(2026, 11, 6, 14, 0), minutes="75")
        self.assertIn("75", title + body)
        self.assertNotIn("{", title + body)

    def test_night_rules_do_not_change_on_hard_day(self):
        seq = [D(2026, 11, 6, 21, 30), D(2026, 11, 6, 22, 15), D(2026, 11, 6, 22, 30), D(2026, 11, 7, 1, 0), D(2026, 11, 7, 2, 0)]
        a, _s1, _st1 = make(self)
        h, _s2, _st2 = make(self)
        h.set_hard_day(True, D(2026, 11, 6, 12, 0))
        h.set_hard_day(True, D(2026, 11, 7, 12, 0))
        for now in seq:
            self.assertEqual(kinds(a.tick(now)), kinds(h.tick(now)), now)
            self.assertEqual((a.exit_locked(now), a.hard_zone(now), a.plan_locked(now)),
                             (h.exit_locked(now), h.hard_zone(now), h.plan_locked(now)), now)
            a.toast_visible = h.toast_visible = False

    def test_hard_day_flag_is_not_in_default_export(self):
        b, _s, store = make(self)
        b.set_hard_day(True)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "x.json")
            export_json(store, path, dt.date(2026, 11, 6), 7)
            self.assertNotIn("hard_day", path.read_text(encoding="utf-8"))


# ---- T4.3 eğer X ise Y --------------------------------------------------------------------------------

class IfThenLogicTests(unittest.TestCase):
    def test_clean_rules_validate_and_limit(self):
        rules = ifthen.clean_rules([
            {"when": "time", "at": "21:30", "text": "  Su   iç  "},
            {"when": "focus_end", "at": "99:99", "text": "Gerin"},
            {"when": "focus_end", "text": "Gerin"},                       # kopya
            {"when": "bogus", "text": "x"}, {"when": "time", "text": "   "}, "x", None,
        ])
        self.assertEqual(rules, [{"when": "time", "at": "21:30", "text": "Su iç"}, {"when": "focus_end", "at": "", "text": "Gerin"}])
        many = ifthen.clean_rules([{"when": "break_start", "text": f"kural {i}"} for i in range(20)])
        self.assertEqual(len(many), ifthen.MAX_RULES)
        long = ifthen.clean_rule({"when": "time", "at": "bad", "text": "a" * 500})
        self.assertEqual((len(long["text"]), long["at"]), (ifthen.MAX_TEXT, ifthen.DEFAULT_AT))

    def test_settings_normalization_cleans_rules(self):
        d = st.normalize({"ifthen": {"enabled": "yes", "rules": [{"when": "time", "at": "08:05", "text": "Yürü"}, {"when": "?", "text": "x"}]}})
        self.assertTrue(d["ifthen"]["enabled"])
        self.assertEqual(d["ifthen"]["rules"], [{"when": "time", "at": "08:05", "text": "Yürü"}])

    def test_time_window(self):
        rule = {"when": "time", "at": "21:00", "text": "x"}
        self.assertFalse(ifthen.time_due(rule, D(2026, 11, 6, 20, 59)))
        self.assertTrue(ifthen.time_due(rule, D(2026, 11, 6, 21, 0)))
        self.assertTrue(ifthen.time_due(rule, D(2026, 11, 6, 21, 9)))
        self.assertFalse(ifthen.time_due(rule, D(2026, 11, 6, 21, 10)))
        self.assertFalse(ifthen.time_due({"when": "focus_end", "text": "x"}, D(2026, 11, 6, 21, 0)))

    def test_due_time_rules_skip_fired(self):
        rule = {"when": "time", "at": "21:00", "text": "x"}
        now = D(2026, 11, 6, 21, 2)
        self.assertEqual(ifthen.due_time_rules([rule], now, set()), [rule])
        self.assertEqual(ifthen.due_time_rules([rule], now, {ifthen.rule_key(rule)}), [])

    def test_titles_and_lines(self):
        self.assertEqual(ifthen.card_title({"when": "time", "at": "21:00"}), "Eğer saat 21:00 olduysa")
        self.assertEqual(ifthen.card_title({"when": "focus_end"}), "Eğer odak bittiyse")
        self.assertEqual(ifthen.host_lines([{"text": "a"}, {"text": "b"}]), "Niyetin: a\nNiyetin: b")


def with_rules(s: Settings, *rules, enabled=True):
    s.update("ifthen", enabled=enabled, rules=list(rules))


class IfThenBrainTests(unittest.TestCase):
    def test_time_rule_fires_once_per_day_in_window(self):
        b, s, _st = make(self)
        with_rules(s, {"when": "time", "at": "15:00", "text": "Su içeceğim"})
        self.assertEqual(kinds(b.tick(D(2026, 11, 6, 14, 59))), [])
        out = b.tick(D(2026, 11, 6, 15, 0))
        self.assertEqual(kinds(out), [("toast", "ifthen")])
        self.assertEqual((out[0].data["title"], out[0].data["body"]), ("Eğer saat 15:00 olduysa", "Su içeceğim"))
        b.toast_visible = False
        self.assertEqual(kinds(b.tick(D(2026, 11, 6, 15, 5))), [])
        self.assertEqual(kinds(b.tick(D(2026, 11, 7, 15, 0))), [("toast", "ifthen")])        # ertesi gün yine

    def test_time_rule_waits_during_focus_then_shows_within_window(self):
        b, s, _st = make(self)
        with_rules(s, {"when": "time", "at": "15:00", "text": "Gerin"})
        b.focus.start_focus(to_epoch(D(2026, 11, 6, 14, 50)), minutes=15)        # 15:05'te biter
        self.assertEqual(kinds(b.tick(D(2026, 11, 6, 15, 0))), [])
        self.assertNotIn(("toast", "ifthen"), kinds(b.tick(D(2026, 11, 6, 15, 6))))       # odak kartı az önce çıktı: 90 sn ara
        b.toast_visible = False
        self.assertIn(("toast", "ifthen"), kinds(b.tick(D(2026, 11, 6, 15, 8))))          # sonra, pencere kapanmadan gelir

    def test_time_rule_missed_window_is_dropped(self):
        b, s, _st = make(self)
        with_rules(s, {"when": "time", "at": "15:00", "text": "Gerin"})
        self.assertEqual(kinds(b.tick(D(2026, 11, 6, 15, 30))), [])

    def test_focus_end_rule_is_attached_to_the_focus_card(self):
        b, s, _st = make(self)
        with_rules(s, {"when": "focus_end", "text": "Pencereden dışarı bakacağım"})
        b.focus.start_focus(to_epoch(D(2026, 11, 6, 14, 0)), minutes=25)
        out = b.tick(D(2026, 11, 6, 14, 26))
        toast = [e for e in out if e.kind == "toast"]
        self.assertEqual([e.data["kind"] for e in toast], ["focus_done"])             # ayrı kart yok
        self.assertIn("Niyetin: Pencereden dışarı bakacağım", toast[0].data["body"])

    def test_no_rules_leaves_cards_untouched(self):
        b, s, _st = make(self)
        b.focus.start_focus(to_epoch(D(2026, 11, 6, 14, 0)), minutes=25)
        out = b.tick(D(2026, 11, 6, 14, 26))
        self.assertNotIn("Niyetin", [e for e in out if e.kind == "toast"][0].data["body"])

    def test_disabled_switch_silences_all_rules(self):
        b, s, _st = make(self)
        with_rules(s, {"when": "time", "at": "15:00", "text": "x"}, {"when": "focus_end", "text": "y"}, enabled=False)
        self.assertEqual(kinds(b.tick(D(2026, 11, 6, 15, 0))), [])
        b.focus.start_focus(to_epoch(D(2026, 11, 6, 15, 0)), minutes=25)
        self.assertNotIn("Niyetin", [e for e in b.tick(D(2026, 11, 6, 15, 26)) if e.kind == "toast"][0].data["body"])

    def test_break_start_rule_rides_on_auto_break_card(self):
        b, s, _st = make(self)
        s.update("focus", auto_break=True)
        with_rules(s, {"when": "break_start", "text": "Ayağa kalkacağım"})
        b.tick(D(2026, 11, 6, 14, 0))
        b.focus.start_focus(to_epoch(D(2026, 11, 6, 14, 0)), minutes=25)
        b.tick(D(2026, 11, 6, 14, 1))
        out = b.tick(D(2026, 11, 6, 14, 26))
        self.assertEqual(b.focus.state.kind, "break")
        toast = [e for e in out if e.kind == "toast"]
        self.assertEqual([e.data["kind"] for e in toast], ["focus_done"])
        self.assertIn("Ayağa kalkacağım", toast[0].data["body"])

    def test_break_start_rule_shows_own_card_for_manual_break(self):
        b, s, _st = make(self)
        with_rules(s, {"when": "break_start", "text": "Su içeceğim"})
        b.tick(D(2026, 11, 6, 14, 0))
        b.focus.start_break(to_epoch(D(2026, 11, 6, 14, 1)))
        out = b.tick(D(2026, 11, 6, 14, 1))
        self.assertEqual(kinds(out), [("toast", "ifthen")])
        self.assertEqual(out[0].data["title"], "Eğer mola başladıysa")
        b.toast_visible = False
        self.assertEqual(kinds(b.tick(D(2026, 11, 6, 14, 2))), [])                      # tekrar etmez

    def test_night_card_rule_is_attached_once_per_day(self):
        b, s, _st = make(self)
        with_rules(s, {"when": "night_card", "text": "Telefonu şarja takacağım"})
        out = b.tick(D(2026, 11, 6, 22, 30))
        self.assertEqual(kinds(out), [("shutdown_prompt", "offer")])
        self.assertIn("Niyetin: Telefonu şarja takacağım", out[0].data["body"])
        again = b.manual_shutdown_prompt(D(2026, 11, 6, 22, 40))                         # elle açılan pencereye eklenmez (tick dışı)
        self.assertNotIn("Niyetin", again.data["body"])

    def test_rule_text_never_reaches_reminder_history(self):
        b, s, store = make(self)
        with_rules(s, {"when": "time", "at": "15:00", "text": "çok özel bir niyet cümlesi"})
        b.tick(D(2026, 11, 6, 15, 0))
        rows = store._all("SELECT * FROM reminder_history")
        self.assertTrue(rows)
        self.assertNotIn("niyet", json.dumps([dict(r) for r in rows], ensure_ascii=False))

    def test_rule_text_is_not_in_default_export(self):
        b, s, store = make(self)
        with_rules(s, {"when": "time", "at": "15:00", "text": "çok özel bir niyet cümlesi"})
        b.tick(D(2026, 11, 6, 15, 0))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "x.json")
            export_json(store, path, dt.date(2026, 11, 6), 7)
            self.assertNotIn("niyet", path.read_text(encoding="utf-8"))


# ---- T4.4 açık işler -----------------------------------------------------------------------------------

def task(i, done=None):
    return {"id": i, "text": f"iş {i}", "created_ts": i, "done_ts": done}


class TaskListTests(unittest.TestCase):
    def test_top_three_then_backlog(self):
        plan = tasklist.plan_day([task(i) for i in range(1, 7)], 3)
        self.assertEqual([t["id"] for t in plan.today_open], [1, 2, 3])
        self.assertEqual([t["id"] for t in plan.backlog], [4, 5, 6])
        self.assertEqual(plan.today_done, ())

    def test_done_today_fills_a_slot(self):
        plan = tasklist.plan_day([task(1), task(2), task(3), task(4), task(9, done=100)], 3)
        self.assertEqual([t["id"] for t in plan.today_open], [1, 2])
        self.assertEqual([t["id"] for t in plan.today_done], [9])
        self.assertEqual([t["id"] for t in plan.backlog], [3, 4])

    def test_hard_day_is_one_small_goal(self):
        tasks = [task(1), task(2), task(3)]
        plan = tasklist.plan_day(tasks, tasklist.today_limit(True))
        self.assertEqual(([t["id"] for t in plan.today_open], [t["id"] for t in plan.backlog]), ([1], [2, 3]))
        done = tasklist.plan_day([task(2), task(3), task(1, done=5)], 1)
        self.assertEqual((len(done.today_open), [t["id"] for t in done.today_done], [t["id"] for t in done.backlog]), (0, [1], [2, 3]))

    def test_nothing_is_lost_and_order_is_stable(self):
        tasks = [task(i) for i in range(1, 8)] + [task(20, done=3), task(21, done=4)]
        for limit in (0, 1, 3, 5):
            plan = tasklist.plan_day(tasks, limit)
            ids = [t["id"] for t in plan.today_open + plan.backlog]
            self.assertEqual(ids, list(range(1, 8)), limit)

    def test_open_limit_and_landing_place(self):
        self.assertTrue(tasklist.can_add([task(i) for i in range(tasklist.OPEN_MAX - 1)]))
        self.assertFalse(tasklist.can_add([task(i) for i in range(tasklist.OPEN_MAX)]))
        plan = tasklist.plan_day([task(i) for i in range(1, 6)], 3)
        self.assertTrue(tasklist.lands_in_backlog(plan, 5))
        self.assertFalse(tasklist.lands_in_backlog(plan, 2))

    def test_store_integration_orders_by_creation_and_survives_completion(self):
        store = Store(":memory:")
        self.addCleanup(store.close)
        ids = [store.task_add(f"iş {i}", 100 + i) for i in range(5)]
        plan = tasklist.plan_day(store.task_list(0), 3)
        self.assertEqual([t["id"] for t in plan.backlog], ids[3:])
        store.task_set_done(ids[0], True, 500)
        plan = tasklist.plan_day(store.task_list(0), 3)
        self.assertEqual([t["id"] for t in plan.today_done], [ids[0]])
        self.assertEqual([t["id"] for t in plan.today_open], ids[1:3])
        self.assertEqual([t["id"] for t in plan.backlog], ids[3:])


if __name__ == "__main__":
    unittest.main()
