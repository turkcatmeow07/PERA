import unittest

from pera.activity import aw_client as aw
from pera.activity.service import ActivityService
from pera.core.settings import Settings
from pera.core.store import Store

T0 = 1_800_000_000


class FakeApi:
    def __init__(self):
        self.idle = 1.0; self.locked = False; self.app = "code.exe"; self.up = 5000.0; self.fg_calls = 0
    def idle_seconds(self): return self.idle
    def uptime_seconds(self): return self.up
    def session_locked(self): return self.locked
    def foreground_process(self): self.fg_calls += 1; return self.app
    def notification_state(self): return "ok"
    def fast_startup_enabled(self): return False


class FakeClient:
    up = True
    def __init__(self, *a): pass
    def info(self): return {"version": "v0.13"}
    def discover(self):
        if not FakeClient.up: raise aw.AwError("unreachable")
        return aw.Buckets(("w",), ("a",), "pc")
    def events(self, bucket, s, e, limit=0):
        if not FakeClient.up: raise aw.AwError("unreachable")
        import datetime as dt
        ts = dt.datetime.fromtimestamp(s, tz=dt.timezone.utc).isoformat()
        if bucket == "a": return [{"timestamp": ts, "duration": e - s, "data": {"status": "not-afk"}}]
        return [{"timestamp": ts, "duration": e - s, "data": {"app": "Chrome.exe", "title": "gizli"}}]


def make(testcase, **tracking):
    s, _ = Settings.load(None)
    s.update("tracking", enabled=True, **tracking)
    store = Store(":memory:")
    testcase.addCleanup(store.close)
    api = FakeApi()
    FakeClient.up = True
    return ActivityService(s, store, api, client_factory=lambda h, p: FakeClient(), poll_s=5), store, api


class ServiceTests(unittest.TestCase):
    def test_disabled_tracking_writes_nothing_and_skips_foreground(self):
        s, _ = Settings.load(None)
        store = Store(":memory:"); self.addCleanup(store.close); api = FakeApi()
        svc = ActivityService(s, store, api)
        for i in range(5): svc.step(T0 + i * 5)
        self.assertEqual(store.pc_on_rows(0, 2**40), [])
        self.assertEqual(api.fg_calls, 0)

    def test_pera_fallback_when_aw_down(self):
        svc, store, api = make(self, source="auto")
        FakeClient.up = False
        for i in range(1, 13): svc.step(T0 + i * 5)
        rows = store.activity_rows(0, 2**40)
        self.assertTrue(rows and all(r[2] == "pera" for r in rows))
        self.assertEqual(svc.snapshot().mode, "pera")
        self.assertEqual(svc.snapshot().aw_state, "unreachable")

    def test_aw_used_when_healthy_and_pera_writes_only_heartbeat(self):
        svc, store, api = make(self, source="auto")
        for i in range(1, 13): svc.step(T0 + i * 5)
        rows = store.activity_rows(0, 2**40)
        self.assertTrue(rows and all(r[2] == "aw" for r in rows))
        self.assertEqual(rows[0][4], "chrome.exe")
        self.assertTrue(store.pc_on_rows(0, 2**40))
        self.assertEqual(svc.snapshot().mode, "aw")

    def test_switch_events_recorded_both_ways(self):
        svc, store, api = make(self, source="auto")
        for i in range(1, 4): svc.step(T0 + i * 5)
        FakeClient.up = False
        for i in range(4, 40): svc.step(T0 + i * 5)
        FakeClient.up = True
        for i in range(40, 80): svc.step(T0 + i * 5)
        kinds = [(e["from_source"], e["to_source"]) for e in store.source_events(0, 2**40) if e["kind"] == "switch"]
        self.assertIn(("aw", "pera"), kinds)
        self.assertEqual(kinds[-1], ("pera", "aw"))

    def test_activitywatch_only_mode_leaves_gap_instead_of_fallback(self):
        svc, store, api = make(self, source="activitywatch")
        FakeClient.up = False
        for i in range(1, 10): svc.step(T0 + i * 5)
        self.assertEqual(store.activity_rows(0, 2**40), [])
        self.assertEqual(svc.snapshot().mode, "none")

    def test_pera_mode_never_contacts_aw(self):
        calls = []
        s, _ = Settings.load(None); s.update("tracking", enabled=True, source="pera")
        store = Store(":memory:"); self.addCleanup(store.close)
        svc = ActivityService(s, store, FakeApi(), client_factory=lambda h, p: calls.append(1))
        svc.step(T0 + 5)
        self.assertEqual(calls, [])

    def test_idle_and_locked_recorded_as_idle_without_app(self):
        svc, store, api = make(self, source="pera")
        api.idle = 999
        svc.step(T0 + 5); svc.step(T0 + 10)
        rows = store.activity_rows(0, 2**40)
        self.assertEqual([(r[3], r[4]) for r in rows], [("idle", None)])
        self.assertEqual(api.fg_calls, 0)

    def test_gap_is_not_bridged(self):
        svc, store, api = make(self, source="pera")
        svc.step(T0 + 5); svc.step(T0 + 10)
        svc.step(T0 + 10 + 3600)               # uyku / kapalı kalma
        pc = store.pc_on_rows(0, 2**40)
        self.assertEqual(len(pc), 2)
        self.assertLess(sum(e - s for s, e in pc), 60)

    def test_excluded_and_category_levels(self):
        svc, store, api = make(self, source="pera", excluded_apps=["code.exe"])
        svc.step(T0 + 5); svc.step(T0 + 10)
        self.assertEqual(store.activity_rows(0, 2**40)[0][4], "Hariç tutulan")
        svc2, store2, api2 = make(self, source="pera", store_level="category")
        svc2.step(T0 + 5); svc2.step(T0 + 10)
        self.assertEqual(store2.activity_rows(0, 2**40)[0][4], "Kod ve araçlar")
        svc3, store3, api3 = make(self, source="pera", store_level="none")
        svc3.step(T0 + 5); svc3.step(T0 + 10)
        self.assertIsNone(store3.activity_rows(0, 2**40)[0][4])

    def test_test_connection_messages(self):
        svc, _, _ = make(self)
        FakeClient.up = False
        ok, msg = svc.test_connection("127.0.0.1", 5600)
        self.assertFalse(ok); self.assertIn("ulaşılamadı", msg)


if __name__ == "__main__":
    unittest.main()
