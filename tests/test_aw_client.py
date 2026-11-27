import io
import json
import unittest
import urllib.error

from pera.activity import aw_client as aw

T0 = 1_800_000_000


def ev(offset, dur, **data):
    import datetime as dt
    ts = dt.datetime.fromtimestamp(T0 + offset, tz=dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.123456+00:00")
    return {"id": 1, "timestamp": ts, "duration": dur, "data": data}


class FakeResponse(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


class FakeOpener:
    def __init__(self, routes=None, error=None):
        self.routes, self.error, self.requests = routes or {}, error, []

    def open(self, request, timeout=None):
        self.requests.append((request.get_method(), request.full_url))
        if self.error:
            raise self.error
        path = request.full_url.split("5600", 1)[1].split("?")[0]
        body = self.routes[path]
        return FakeResponse(body if isinstance(body, bytes) else json.dumps(body).encode())


class AwTests(unittest.TestCase):
    def test_rejects_non_loopback(self):
        with self.assertRaises(aw.AwError):
            aw.AwClient("192.168.1.10", 5600)
        with self.assertRaises(aw.AwError):
            aw.AwClient("example.com", 5600)

    def test_intersects_window_with_afk_and_drops_titles(self):
        afk = [ev(0, 100, status="not-afk"), ev(100, 50, status="afk"), ev(150, 50, status="not-afk")]
        win = [ev(0, 200, app="Chrome.exe", title="GİZLİ BAŞLIK https://x")]
        rows = aw.compute_aw_rows(afk, win, T0, T0 + 200)
        self.assertEqual(sorted(rows), [(T0, T0 + 100, "active", "chrome.exe"),
                                        (T0 + 100, T0 + 150, "idle", None),
                                        (T0 + 150, T0 + 200, "active", "chrome.exe")])
        self.assertNotIn("GİZLİ", repr(rows))

    def test_raw_window_time_not_counted_as_active_during_afk(self):
        afk = [ev(0, 100, status="afk")]
        win = [ev(0, 100, app="game.exe")]
        rows = aw.compute_aw_rows(afk, win, T0, T0 + 100)
        self.assertEqual(rows, [(T0, T0 + 100, "idle", None)])

    def test_active_without_window_event_has_no_app(self):
        rows = aw.compute_aw_rows([ev(0, 60, status="not-afk")], [], T0, T0 + 60)
        self.assertEqual(rows, [(T0, T0 + 60, "active", None)])

    def test_malformed_events_are_ignored(self):
        afk = [{"timestamp": "bozuk", "duration": 5, "data": {"status": "afk"}},
               {"timestamp": None}, {"duration": -1}, ev(0, 10, status="weird")]
        self.assertEqual(aw.compute_aw_rows(afk, [], T0, T0 + 100), [])

    def test_clipped_to_requested_range(self):
        rows = aw.compute_aw_rows([ev(-50, 200, status="not-afk")], [], T0, T0 + 100)
        self.assertEqual(rows, [(T0, T0 + 100, "active", None)])

    def test_discover_uses_hostname_and_requires_both_buckets(self):
        routes = {"/api/0/info": {"hostname": "pc", "version": "v0.13"},
                  "/api/0/buckets/": {
                      "aw-watcher-window_pc": {"type": "currentwindow", "hostname": "pc"},
                      "aw-watcher-afk_pc": {"type": "afkstatus", "hostname": "pc"},
                      "aw-watcher-window_other": {"type": "currentwindow", "hostname": "other"},
                      "../evil": {"type": "afkstatus"}}}
        client = aw.AwClient(opener=FakeOpener(routes))
        b = client.discover()
        self.assertEqual(b.window, ("aw-watcher-window_pc",))
        self.assertEqual(b.afk, ("aw-watcher-afk_pc",))

    def test_missing_afk_bucket_reported(self):
        routes = {"/api/0/info": {"hostname": "pc"},
                  "/api/0/buckets/": {"w": {"type": "currentwindow"}}}
        with self.assertRaises(aw.AwError) as ctx:
            aw.AwClient(opener=FakeOpener(routes)).discover()
        self.assertEqual(ctx.exception.kind, "missing_buckets")

    def test_only_get_requests(self):
        opener = FakeOpener({"/api/0/info": {}, "/api/0/buckets/": {}})
        client = aw.AwClient(opener=opener)
        try:
            client.discover()
        except aw.AwError:
            pass
        self.assertTrue(all(method == "GET" for method, _ in opener.requests))

    def test_unreachable_and_bad_json(self):
        c = aw.AwClient(opener=FakeOpener(error=urllib.error.URLError(ConnectionRefusedError())))
        with self.assertRaises(aw.AwError) as ctx:
            c.info()
        self.assertEqual(ctx.exception.kind, "unreachable")
        c = aw.AwClient(opener=FakeOpener({"/api/0/info": b"<html>"}))
        with self.assertRaises(aw.AwError) as ctx:
            c.info()
        self.assertEqual(ctx.exception.kind, "bad_response")

    def test_oversized_response_rejected(self):
        c = aw.AwClient(opener=FakeOpener({"/api/0/info": b"[" + b"0," * (aw.MAX_RESPONSE_BYTES // 2 + 10) + b"0]"}))
        with self.assertRaises(aw.AwError) as ctx:
            c.info()
        self.assertEqual(ctx.exception.kind, "too_large")

    def test_redirect_is_not_followed(self):
        import urllib.request
        handler = aw._NoRedirect()
        self.assertIsNone(handler.redirect_request(None, None, 302, "x", {}, "http://evil"))

    def test_timestamp_parsing_variants(self):
        base = aw.parse_ts("2026-11-06T10:00:00Z")
        self.assertEqual(aw.parse_ts("2026-11-06T10:00:00.123456789+00:00"), base + 0.123456)
        self.assertEqual(aw.parse_ts("2026-11-06T13:00:00+03:00"), base)
        self.assertEqual(aw.parse_ts("2026-11-06T10:00:00"), base)
        self.assertIsNone(aw.parse_ts("dün"))


if __name__ == "__main__":
    unittest.main()
