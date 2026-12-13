"""Tur 14 (4.27.0, K-45): tarayıcı köprüsü, site türü sayacı, +18 şifreli sayım, arkadaş kartı, gizlilik sınırları."""
from __future__ import annotations

import base64
import http.client
import json
import re
import socket
import tempfile
import unittest
from pathlib import Path

from pera.activity.webbridge import BIND, WebBridge
from pera.core import friendcode, webcat
from pera.core.settings import Settings
from pera.core.store import Store
from pera.core.webtrack import WebTracker

TOKEN = "ab" * 16


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def post(port, body, token=TOKEN, path="/v1/cat", method="POST", raw=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    headers = {"Content-Type": "application/json"}
    if token is not None:
        headers["X-Pera-Token"] = token
    data = raw if raw is not None else json.dumps(body)
    conn.request(method, path, body=data, headers=headers)
    status = conn.getresponse().status
    conn.close()
    return status


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.got: list[str] = []
        self.port = free_port()
        self.bridge = WebBridge(self.port, TOKEN, self.got.append)
        self.assertTrue(self.bridge.start())

    def tearDown(self):
        self.bridge.stop()

    def test_accepts_valid_category(self):
        self.assertEqual(post(self.port, {"cat": "video"}), 204)
        self.assertEqual(self.got, ["video"])

    def test_rejects_wrong_or_missing_token(self):
        self.assertEqual(post(self.port, {"cat": "video"}, token="x" * 32), 403)
        self.assertEqual(post(self.port, {"cat": "video"}, token=None), 403)
        self.assertEqual(self.got, [])

    def test_rejects_bad_payloads_and_ignores_extra_fields(self):
        self.assertEqual(post(self.port, {"cat": "evil"}), 400)
        self.assertEqual(post(self.port, {"url": "https://x"}), 400)
        self.assertEqual(post(self.port, None, raw="[1]"), 400)
        self.assertEqual(post(self.port, None, raw="{bozuk"), 400)
        self.assertEqual(post(self.port, {"cat": "game"}), 204)
        self.assertEqual(post(self.port, {"cat": "social", "url": "https://gizli.example/x", "title": "T"}), 204)
        self.assertEqual(self.got, ["game", "social"])                    # url/title hiçbir yere ulaşmaz

    def test_rejects_big_body_wrong_path_and_other_methods(self):
        self.assertEqual(post(self.port, None, raw="x" * 1000), 413)
        self.assertEqual(post(self.port, {"cat": "video"}, path="/baska"), 404)
        self.assertEqual(post(self.port, {"cat": "video"}, method="GET"), 405)
        self.assertEqual(post(self.port, {"cat": "video"}, method="OPTIONS"), 405)   # CORS ön kontrolü onaylanmaz
        self.assertEqual(self.got, [])

    def test_binds_loopback_only(self):
        self.assertEqual(BIND, "127.0.0.1")
        self.assertEqual(self.bridge._server.server_address[0], "127.0.0.1")

    def test_port_is_not_shareable(self):
        """Windows'ta SO_REUSEADDR aynı noktaya ikinci bağlanmaya izin verir; kapalı olmalı (4.28.0 düzeltmesi)."""
        from pera.activity.webbridge import _Server
        self.assertFalse(_Server.allow_reuse_address)

    def test_early_rejection_reads_body_so_connection_is_not_reset(self):
        """Yanlış anahtar/yol: gövde okunmadan kapatılırsa Windows bağlantıyı sıfırlar (WinError 10053)."""
        for _ in range(5):
            self.assertEqual(post(self.port, {"cat": "video"}, token=None), 403)
            self.assertEqual(post(self.port, {"cat": "video"}, path="/baska"), 404)
            self.assertEqual(post(self.port, {"cat": "video", "pad": "x" * 150}, token="x" * 32), 403)

    def test_port_in_use_fails_softly(self):
        other = WebBridge(self.port, TOKEN, lambda c: None)
        self.assertFalse(other.start())
        self.assertFalse(other.running)


class AdultEventTests(unittest.TestCase):
    def setUp(self):
        self.cats: list[str] = []
        self.events: list[str] = []
        self.port = free_port()
        self.bridge = WebBridge(self.port, TOKEN, self.cats.append, self.events.append)
        self.assertTrue(self.bridge.start())

    def tearDown(self):
        self.bridge.stop()

    def test_event_only_for_adult_and_counts_no_seconds(self):
        self.assertEqual(post(self.port, {"cat": "adult", "ev": "redirect"}), 204)
        self.assertEqual(post(self.port, {"cat": "adult", "ev": "proceed"}), 204)
        self.assertEqual(self.events, ["redirect", "proceed"])
        self.assertEqual(self.cats, [])                                   # olay süre saymaz

    def test_bad_events_rejected(self):
        self.assertEqual(post(self.port, {"cat": "video", "ev": "redirect"}), 400)
        self.assertEqual(post(self.port, {"cat": "adult", "ev": "x"}), 400)
        self.assertEqual(post(self.port, {"cat": "adult", "ev": 5}), 400)
        self.assertEqual((self.cats, self.events), ([], []))

    def test_tracker_counts_events_only_when_adult_enabled_and_stores_encrypted(self):
        store = Store(":memory:")
        xor = lambda b: bytes(x ^ 0x5A for x in b)
        t = WebTracker(store, xor, xor)
        t.push_event("redirect", 1)
        t.drain("2026-12-12"); t.save()
        self.assertEqual(t.events, {"redirect": 0, "proceed": 0})        # +18 kapalıyken sayılmaz
        t.adult_enabled = True
        t.push_event("redirect", 2); t.push_event("redirect", 3); t.push_event("proceed", 4)
        t.drain("2026-12-12"); t.save()
        raw = store.get_meta("web_adult:2026-12-12")
        self.assertNotIn(b"redirect", base64.b64decode(raw))
        t2 = WebTracker(store, xor, xor)
        t2.adult_enabled = True
        t2.today("2026-12-12")
        self.assertEqual(t2.events, {"redirect": 2, "proceed": 1})

    def test_events_text(self):
        self.assertEqual(webcat.adult_events_text(0, 0), "")
        self.assertEqual(webcat.adult_events_text(3, 1), "araya giren sayfa 3 kez açıldı, 1 kez bekleyip girdin")


class WebCatTests(unittest.TestCase):
    def test_valid_cat_exact(self):
        self.assertEqual(webcat.valid_cat("video"), "video")
        for bad in ("Video", "", None, 5, ["video"], "adult "):
            self.assertIsNone(webcat.valid_cat(bad))

    def test_gap_capped_and_first_signal_adds_nothing(self):
        u = webcat.WebUsage()
        u.load("2026-12-12", {}, 0)
        self.assertTrue(u.add("video", 1000, "2026-12-12"))
        self.assertEqual(u.secs["video"], 0)
        u.add("video", 1030, "2026-12-12")
        u.add("social", 5000, "2026-12-12")             # uzun boşluk: en çok MAX_GAP_S
        self.assertEqual((u.secs["video"], u.secs["social"]), (30, webcat.MAX_GAP_S))

    def test_day_change_requires_reload(self):
        u = webcat.WebUsage()
        u.load("2026-12-12", {}, 0)
        self.assertFalse(u.add("video", 1, "2026-12-13"))

    def test_load_sanitizes(self):
        u = webcat.WebUsage()
        u.load("d", {"video": -5, "social": "x", "game": 10 ** 9, "other": 7}, -1)
        self.assertEqual(u.secs, {"video": 0, "social": 0, "game": 0, "other": 7, "adult": 0})

    def test_summary_hides_adult_unless_asked(self):
        secs = {"video": 2400, "social": 720, "game": 0, "other": 30, "adult": 600}
        self.assertEqual(webcat.summary_text(secs), "video 40 dk, sosyal medya 12 dk")
        self.assertIn("kendi listendeki siteler 10 dk", webcat.summary_text(secs, include_adult=True))

    def test_prune_keeps_recent_60(self):
        days = [f"2026-{m:02d}-{d:02d}" for m in (9, 10, 11, 12) for d in range(1, 29)]
        old = webcat.prune_days(days, "2026-12-28")
        self.assertEqual(len(old), len(days) - webcat.KEEP_DAYS)
        self.assertEqual(old, sorted(days)[:len(old)])


class TrackerTests(unittest.TestCase):
    def make(self, protect_ok=True):
        store = Store(":memory:")
        enc = (lambda b: bytes(x ^ 0x5A for x in b)) if protect_ok else (lambda b: None)
        dec = (lambda b: bytes(x ^ 0x5A for x in b)) if protect_ok else (lambda b: None)
        return store, WebTracker(store, enc, dec)

    def test_adult_off_is_never_counted_or_stored(self):
        store, t = self.make()
        t.push("adult", 1000); t.push("adult", 1030)
        t.drain("2026-12-12"); t.save()
        self.assertIsNone(store.get_meta("web_adult:2026-12-12"))
        self.assertEqual(t.today("2026-12-12")["adult"], 0)

    def test_adult_stored_encrypted_when_on(self):
        store, t = self.make()
        t.adult_enabled = True
        t.push("adult", 1000); t.push("adult", 1030)
        t.drain("2026-12-12"); t.save()
        raw = store.get_meta("web_adult:2026-12-12")
        self.assertTrue(raw)
        self.assertNotEqual(base64.b64decode(raw), b"30")                    # düz metin değil
        self.assertNotIn("adult", store.get_meta("web:2026-12-12"))         # normal kayıtta +18 yok
        t2 = WebTracker(store, lambda b: bytes(x ^ 0x5A for x in b), lambda b: bytes(x ^ 0x5A for x in b))
        t2.adult_enabled = True
        self.assertEqual(t2.today("2026-12-12")["adult"], 30)

    def test_adult_not_persisted_without_encryption(self):
        store, t = self.make(protect_ok=False)
        t.adult_enabled = True
        t.push("adult", 1000); t.push("adult", 1030)
        t.drain("2026-12-12"); t.save()
        self.assertIsNone(store.get_meta("web_adult:2026-12-12"))

    def test_clear_adult_deletes_records(self):
        store, t = self.make()
        t.adult_enabled = True
        t.push("adult", 1000); t.push("adult", 1030)
        t.drain("2026-12-12"); t.save()
        t.clear_adult()
        self.assertIsNone(store.get_meta("web_adult:2026-12-12"))

    def test_day_rollover_saves_previous_day(self):
        store, t = self.make()
        t.push("video", 1000); t.push("video", 1030)
        t.drain("2026-12-12")
        t.push("video", 90000)
        t.drain("2026-12-13")
        self.assertEqual(json.loads(store.get_meta("web:2026-12-12"))["video"], 30)

    def test_purge_old(self):
        store, t = self.make()
        store.set_meta("web:2026-01-01", "{}")
        for m, days in ((11, 30), (12, 31)):
            for d in range(1, days + 1):
                store.set_meta(f"web:2026-{m:02d}-{d:02d}", "{}")        # 61 gün (+ ocak) → en eskiler silinir
        t.purge_old("2026-12-31")
        self.assertIsNone(store.get_meta("web:2026-01-01"))
        self.assertIsNone(store.get_meta("web:2026-11-01"))
        self.assertIsNotNone(store.get_meta("web:2026-12-31"))

    def test_queue_is_bounded_and_filters(self):
        _, t = self.make()
        for i in range(500):
            t.push("video", i)
        t.push("evil", 1)
        self.assertEqual(len(t._queue), 200)


class FriendCodeTests(unittest.TestCase):
    def test_roundtrip(self):
        sid = friendcode.new_id()
        card = friendcode.make_card(sid, "  Ece  ", {"focus_min_week": 600, "tasks_done_week": 12, "secret": 5}, 100)
        parsed = friendcode.parse_card(card)
        self.assertEqual((parsed["id"], parsed["nick"], parsed["focus_min_week"], parsed["tasks_done_week"]), (sid, "Ece", 600, 12))
        self.assertNotIn("secret", parsed)

    def test_only_selected_fields_and_no_private_data(self):
        card = friendcode.make_card("0123abcd", "A", {"focus_min_week": 5}, 1)
        parsed = friendcode.parse_card(card)
        self.assertNotIn("tasks_done_week", parsed)
        import base64
        body = card.split(".")[1]
        raw = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)).decode()
        for forbidden in ("adult", "reason", "gerekçe", "bed", "wake"):
            self.assertNotIn(forbidden, raw)

    def test_rejects_garbage_tampering_and_big(self):
        for bad in ("", "merhaba", "PERA1.x.y", "PERA1." + "a" * 700 + ".000000", None):
            with self.assertRaises(friendcode.CardError):
                friendcode.parse_card(bad)
        card = friendcode.make_card("0123abcd", "A", {}, 1)
        parts = card.split(".")
        with self.assertRaises(friendcode.CardError):
            friendcode.parse_card(".".join([parts[0], parts[1], "ffffff"]))      # sağlama bozuk

    def test_needs_nick(self):
        with self.assertRaises(friendcode.CardError):
            friendcode.make_card("0123abcd", "   ", {}, 1)

    def test_add_friend_rules(self):
        me = "11111111"
        a = {"id": "22222222", "nick": "A", "ts": 1}
        friends = friendcode.add_friend([], a, me)
        a2 = dict(a, nick="A2")
        self.assertEqual(friendcode.add_friend(friends, a2, me)[0]["nick"], "A2")     # aynı kimlik güncellenir
        with self.assertRaises(friendcode.CardError):
            friendcode.add_friend([], dict(a, id=me), me)                                # kendi kartın
        full = [{"id": f"{i:08x}", "nick": str(i), "ts": 1} for i in range(1, friendcode.MAX_FRIENDS + 1)]
        with self.assertRaises(friendcode.CardError):
            friendcode.add_friend(full, a, me)

    def test_lines_have_no_ranking(self):
        lines = friendcode.friend_lines([{"id": "1", "nick": "Ece", "ts": 1, "focus_min_week": 125}, {"id": "2", "nick": "Can", "ts": 1}])
        self.assertEqual(lines[0], "Ece: haftalık odak 2 sa 5 dk")
        self.assertEqual(lines[1], "Can: yalnızca ad paylaştı")


class SettingsTests(unittest.TestCase):
    def test_defaults_off(self):
        s, _ = Settings.load(None)
        self.assertEqual(s.get("web"), {"enabled": False, "port": 47831, "token": "", "adult_level": "off"})
        self.assertEqual(s.get("friends")["nick"], "")

    def test_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "s.json"
            p.write_text(json.dumps({"web": {"enabled": True, "port": 5, "token": "zz", "adult_level": "x"},
                                     "friends": {"nick": "  uzun   " + "a" * 50, "self_id": "ZZ"}}), encoding="utf-8")
            s, _ = Settings.load(p)
            w = s.get("web")
            self.assertEqual((w["enabled"], w["port"], w["token"], w["adult_level"]), (True, 1024, "", "off"))
            self.assertLessEqual(len(s.get("friends")["nick"]), 20)
            self.assertEqual(s.get("friends")["self_id"], "")


class PrivacyBoundaryTests(unittest.TestCase):
    ROOT = Path(__file__).resolve().parent.parent

    def test_http_server_only_in_webbridge(self):
        users = [p.name for p in (self.ROOT / "pera").rglob("*.py") if "http.server" in p.read_text(encoding="utf-8")]
        self.assertEqual(users, ["webbridge.py"])

    def test_bridge_never_reads_url_or_title(self):
        text = (self.ROOT / "pera" / "activity" / "webbridge.py").read_text(encoding="utf-8")
        code = re.sub(r'""".*?"""', "", text, flags=re.S)
        for word in ('"url"', "'url'", '"title"', "'title'", "href", "hostname"):
            self.assertNotIn(word, code)

    def test_extension_sends_only_category_to_loopback(self):
        js = (self.ROOT / "extension" / "background.js").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"fetch\(`([^`]*)`", js), ["http://127.0.0.1:${cfg.port || 47831}/v1/cat"])
        sends = re.findall(r"send\((\{[^}]*\})\)", js)
        self.assertTrue(sends)
        for body in sends:                                              # Pera'ya giden her gövde yalnızca cat (ve ev) taşır
            self.assertTrue(set(re.findall(r"(\w+):", body)) <= {"cat", "ev"}, body)
        manifest = json.loads((self.ROOT / "extension" / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["host_permissions"], ["http://127.0.0.1/*"])
        self.assertEqual(manifest["incognito"], "not_allowed")
        opts = (self.ROOT / "extension" / "options.js").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"fetch\(`([^`]*)`", opts), ["http://127.0.0.1:${parseInt($(\"port\").value, 10) || 47831}/v1/cat"])

    def test_adult_not_in_exports_or_cards(self):
        for rel in ("pera/core/exportdata.py", "pera/core/weekly.py", "pera/core/friendcode.py"):
            self.assertNotIn("adult", (self.ROOT / rel).read_text(encoding="utf-8").lower().replace("adulthood", ""))


if __name__ == "__main__":
    unittest.main()
