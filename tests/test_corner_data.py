"""Odak Köşesi verisi ve gösterim mantığı (T5.2–T5.3): sözler, aklıma takılanlar, şema 7, ayarlar, ses, görünüm kuralları."""
from __future__ import annotations

import io
import json
import random
import sqlite3
import tempfile
import unittest
import wave
from collections import Counter
from pathlib import Path

from pera.core import chime, cornerview as cv, sozler
from pera.core import settings as st
from pera.core.focus import FocusManager
from pera.core.store import PARKED_MAX, PARKED_TEXT_MAX, SCHEMA_VERSION, ParkedFull, Store
from pera.paths import resource_path

JSON_PATH = resource_path("pera/data/sozler.json")


class SozlerJsonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = json.loads(JSON_PATH.read_text(encoding="utf-8"))
        cls.all = cls.raw["work"] + cls.raw["rest"]

    def test_counts_match_the_html_inventory(self):
        self.assertEqual(len(self.raw["work"]), 89)
        self.assertEqual(len(self.raw["rest"]), 9)
        self.assertEqual(sum(1 for s in self.all if "note" in s), 75)
        self.assertEqual(sum(1 for s in self.all if "orig" in s), 57)

    def test_original_languages_19_each(self):
        langs = Counter(s["orig"]["lang"] for s in self.all if "orig" in s)
        self.assertEqual(dict(langs), {"Korece": 19, "Japonca": 19, "Çince": 19})

    def test_no_empty_text_no_duplicates(self):
        texts = [s["t"] for s in self.all]
        self.assertTrue(all(t.strip() for t in texts))
        self.assertEqual(len(texts), len(set(texts)))
        for s in self.all:
            if "note" in s:
                self.assertTrue(s["note"].strip(), s["t"])

    def test_cjk_is_not_corrupted(self):
        orig = [s["orig"] for s in self.all if "orig" in s]
        self.assertTrue(all(o["text"].strip() and o["roman"].strip() and o["read"].strip() for o in orig))
        self.assertTrue(any(ord(ch) > 0x3000 for o in orig for ch in o["text"]))                  # CJK karakter var
        for lang, lo, hi in (("Korece", 0xAC00, 0xD7A3), ("Japonca", 0x3040, 0x30FF), ("Çince", 0x4E00, 0x9FFF)):
            sample = next(o for o in orig if o["lang"] == lang)["text"]
            self.assertTrue(any(lo <= ord(ch) <= hi for ch in sample), (lang, sample))
        self.assertNotIn("\ufffd", JSON_PATH.read_text(encoding="utf-8"))
        self.assertNotIn("?", "".join(o["text"] for o in orig))                                    # soru işaretine bozulmamış

    def test_every_orig_and_note_is_bound_to_a_quote(self):
        for s in self.all:
            self.assertIn("t", s)
        self.assertEqual(len([s for s in self.all if "orig" in s]), 57)

    def test_loader_builds_pool_with_rest_first_then_work(self):
        items = sozler.load(JSON_PATH)
        self.assertEqual(len(items), 98)
        self.assertEqual(items[0].text, self.raw["rest"][0]["t"])
        with_orig = [i for i in items if i.orig]
        self.assertEqual(len(with_orig), 57)
        self.assertEqual(len(sozler.load(JSON_PATH, pools=("rest",))), 9)

    def test_import_tool_output_is_reproducible(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("import_sozler", Path(__file__).resolve().parent.parent / "tools" / "import_sozler.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        html = Path("/mnt/user-data/uploads/Odak_Saati_v2.html")
        if not html.exists():
            self.skipTest("Odak_Saati_v2.html bu ortamda yok")
        import shutil
        if shutil.which("node") is None:
            self.skipTest("Node yok")
        self.assertEqual(mod.build(mod.run_node(mod.extract_script(html.read_text(encoding="utf-8")))), self.raw)

    def test_verify_rejects_broken_data(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("import_sozler", Path(__file__).resolve().parent.parent / "tools" / "import_sozler.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        broken = {"work": [{"t": "a", "a": ""}, {"t": "a", "a": ""}], "rest": []}
        with self.assertRaises(SystemExit):
            mod.verify(broken, 0, 0)


class SozQueueTests(unittest.TestCase):
    ITEMS = [sozler.Soz(f"söz {i}") for i in range(6)]

    def test_each_item_once_per_cycle_and_reshuffles(self):
        q = sozler.SozQueue(self.ITEMS, random.Random(1))
        first = [q.next().text for _ in range(6)]
        self.assertEqual(sorted(first), sorted(s.text for s in self.ITEMS))
        second = [q.next().text for _ in range(6)]
        self.assertEqual(sorted(second), sorted(first))

    def test_no_immediate_repeat_across_cycles(self):
        for seed in range(60):
            q = sozler.SozQueue(self.ITEMS, random.Random(seed))
            seq = [q.next().text for _ in range(30)]
            self.assertTrue(all(a != b for a, b in zip(seq, seq[1:])), seed)

    def test_empty_and_single(self):
        self.assertIsNone(sozler.SozQueue([]).next())
        one = sozler.SozQueue([sozler.Soz("tek")])
        self.assertEqual([one.next().text for _ in range(3)], ["tek"] * 3)

    def test_refresh_every_120s_and_waits_while_card_is_open(self):
        self.assertTrue(sozler.refresh_due(None, 1000))
        self.assertFalse(sozler.refresh_due(1000, 1119))
        self.assertTrue(sozler.refresh_due(1000, 1120))
        self.assertFalse(sozler.refresh_due(1000, 5000, card_open=True))


class ParkedTests(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.close)

    def test_add_list_delete_order(self):
        a = self.store.parked_add("Faturayı öde", 100)
        b = self.store.parked_add("Anneyi ara", 200)
        self.assertEqual([p["text"] for p in self.store.parked_list()], ["Faturayı öde", "Anneyi ara"])
        self.assertEqual([p["id"] for p in self.store.parked_list(limit=1)], [a])
        self.store.parked_delete(a)
        self.assertEqual([p["id"] for p in self.store.parked_list()], [b])

    def test_text_is_trimmed_to_90_and_empty_rejected(self):
        self.store.parked_add("x" * 300, 1)
        self.assertEqual(len(self.store.parked_list()[0]["text"]), PARKED_TEXT_MAX)
        self.store.parked_add("  çok    boşluklu   ", 2)
        self.assertEqual(self.store.parked_list()[1]["text"], "çok boşluklu")
        with self.assertRaises(ValueError):
            self.store.parked_add("   ", 3)

    def test_limit_50_rejects_new_and_keeps_old(self):
        for i in range(PARKED_MAX):
            self.store.parked_add(f"not {i}", i)
        with self.assertRaises(ParkedFull) as ctx:
            self.store.parked_add("fazla", 999)
        self.assertIn("dolu", str(ctx.exception))
        rows = self.store.parked_list()
        self.assertEqual((len(rows), rows[0]["text"]), (PARKED_MAX, "not 0"))                      # en eski silinmedi
        self.store.parked_delete(rows[0]["id"])
        self.store.parked_add("yer açıldı", 1000)                                                    # yer açılınca eklenir

    def test_to_task_moves_note_and_deletes_it(self):
        pid = self.store.parked_add("Kitabı iade et", 10)
        tid = self.store.parked_to_task(pid, 20)
        self.assertEqual(self.store.task_list()[0]["text"], "Kitabı iade et")
        self.assertEqual(self.store.task_list()[0]["id"], tid)
        self.assertEqual(self.store.parked_list(), [])
        self.assertIsNone(self.store.parked_to_task(pid, 30))                                        # zaten yok

    def test_wipe_everything_clears_parked(self):
        self.store.parked_add("not", 1)
        self.store.wipe_everything()
        self.assertEqual(self.store.parked_count(), 0)

    def test_parked_never_reaches_default_export_or_weekly_data(self):
        from pera.core.exportdata import export_json
        import datetime as dt
        self.store.parked_add("çok özel bir takıntı", 1)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "x.json")
            export_json(self.store, path, dt.date(2026, 11, 6), 7)
            self.assertNotIn("takıntı", path.read_text(encoding="utf-8"))


class SchemaTests(unittest.TestCase):
    def test_schema_is_10(self):
        self.assertEqual(SCHEMA_VERSION, 10)    # şema 10: plan ve ölçüm (Tur 10); şema 8: odak ölçümleri (Tur 7); şema 9: günlük plan dokunuşları (Tur 8)

    def test_v6_database_migrates_with_backup_and_keeps_data(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "v6.db"
            with Store(p) as store:
                store.task_add("eski iş", 5)
            conn = sqlite3.connect(p)
            conn.execute("DROP TABLE parked")
            for column in ("start_delay_s", "distract_count", "first_distract_s"):       # şema 8 sütunları da yokmuş gibi (v6 görünümü)
                conn.execute(f"ALTER TABLE focus_sessions DROP COLUMN {column}")
            for stmt in ("DROP TABLE deadlines", "ALTER TABLE tasks DROP COLUMN floor_text", "ALTER TABLE daily_checkins DROP COLUMN plan_focus_min",
                         "DROP TABLE anchors", "ALTER TABLE tasks DROP COLUMN plan_day", "ALTER TABLE daily_checkins DROP COLUMN energy"):
                conn.execute(stmt)                                                      # şema 9 ve 10 eklentileri de yokmuş gibi
            conn.execute("PRAGMA user_version=6")
            conn.commit()
            conn.close()
            with Store(p) as store:
                self.assertEqual(store._one("PRAGMA user_version")[0], SCHEMA_VERSION)
                self.assertEqual(store.task_list()[0]["text"], "eski iş")
                self.assertEqual(store.parked_count(), 0)
                store.parked_add("yeni", 1)
            self.assertTrue(Path(f"{p}.v6.bak").exists(), "şema yükseltme yedeği alınmalı")


class CornerSettingsTests(unittest.TestCase):
    def test_defaults(self):
        c = st.normalize({})["corner"]
        self.assertEqual(c, {"enabled": True, "corner": "br", "margin_x": 16, "margin_y": 16, "monitor": None, "size": "auto",
                             "pinned": False, "hide_time": False, "fade_idle": True, "sound": True, "quotes": True,
                             "breath": True, "show_parked": 3, "quotes_focus": True, "breath_pattern": "4-6", "night_breath": True})

    def test_validation(self):
        c = st.normalize({"corner": {"corner": "zz", "margin_x": 999, "margin_y": -4, "size": "huge", "monitor": "  ",
                                     "show_parked": 99, "pinned": "yes", "sound": 0}})["corner"]
        self.assertEqual((c["corner"], c["margin_x"], c["margin_y"], c["size"], c["monitor"], c["show_parked"]),
                         ("br", 200, 0, "auto", None, 5))
        self.assertIs(c["pinned"], False)                    # bool olmayan değer varsayılana düşer
        self.assertIs(c["sound"], True)
        self.assertIs(st.normalize({"corner": {"pinned": True, "sound": False}})["corner"]["pinned"], True)
        self.assertIs(st.normalize({"corner": {"pinned": True, "sound": False}})["corner"]["sound"], False)
        self.assertEqual(st.normalize({"corner": {"monitor": "DISPLAY2"}})["corner"]["monitor"], "DISPLAY2")
        self.assertEqual(st.normalize({"corner": {"corner": "tl", "show_parked": 0}})["corner"]["show_parked"], 0)

    def test_old_settings_file_loads_with_defaults(self):
        d = st.normalize({"focus": {"focus_min": 45}, "ui": {"theme": "dark"}})
        self.assertTrue(d["corner"]["enabled"])
        self.assertEqual(d["corner"]["corner"], "br")


class ChimeTests(unittest.TestCase):
    def test_wav_is_mono_16bit_1500ms(self):
        w = wave.open(io.BytesIO(chime.make_wav()))
        self.assertEqual((w.getnchannels(), w.getsampwidth(), w.getframerate()), (1, 2, chime.RATE))
        self.assertAlmostEqual(w.getnframes() / w.getframerate(), 1.5, places=2)

    def test_envelope_points(self):
        self.assertAlmostEqual(chime.envelope(0.0), 0.0001, places=6)
        self.assertAlmostEqual(chime.envelope(0.05), 0.15, places=4)
        self.assertAlmostEqual(chime.envelope(1.399), 0.0001, delta=0.0003)
        self.assertEqual(chime.envelope(1.5), 0.0)
        self.assertGreater(chime.envelope(0.3), chime.envelope(1.0))                                 # sönümleniyor

    def test_frequency_is_528hz_and_peak_is_soft(self):
        raw = wave.open(io.BytesIO(chime.make_wav())).readframes(chime.RATE)
        import struct
        samples = struct.unpack("<" + "h" * (len(raw) // 2), raw)
        self.assertLessEqual(max(abs(s) for s in samples), int(0.16 * 32767))
        window = samples[int(0.04 * chime.RATE): int(0.5 * chime.RATE)]                              # en güçlü bölüm
        crossings = sum(1 for a, b in zip(window, window[1:]) if a < 0 <= b)
        measured = crossings / (len(window) / chime.RATE)
        self.assertAlmostEqual(measured, 528, delta=6)


CFG = {"enabled": True, "size": "auto", "pinned": False, "hide_time": False}
NOW = 10_000


def view(kind="idle", remaining=0, last_done=None, now=NOW, **over):
    cfg = dict(CFG, **{k: v for k, v in over.items() if k in CFG})
    return cv.compute_view(kind=kind, remaining_s=remaining, progress=0.5, last_done=last_done, now_ts=now, cfg=cfg,
                           fullscreen=over.get("fullscreen", False), night_card_open=over.get("night", False))


class ViewTests(unittest.TestCase):
    def test_focus_is_gold_normal_with_clock(self):
        v = view("focus", 24 * 60 + 59)
        self.assertEqual((v.visible, v.phase, v.layout, v.accent, v.time_text, v.show_time), (True, "focus", "normal", cv.GOLD, "24:59", True))
        self.assertEqual(v.size, (288, 116))

    def test_break_is_green_break_layout(self):
        v = view("break", 300)
        self.assertEqual((v.phase, v.layout, v.accent, v.size[0]), ("break", "break", cv.GREEN, 288))
        self.assertGreater(v.size[1], 116)

    def test_size_setting_forces_layout(self):
        self.assertEqual(view("focus", 100, size="mini").layout, "mini")
        self.assertEqual(view("break", 100, size="mini").layout, "mini")
        self.assertEqual(view("break", 100, size="normal").layout, "normal")
        self.assertEqual(view("focus", 100, size="normal").size, (288, 116))
        self.assertEqual(view("focus", 100, size="mini").size, (176, 52))

    def test_hide_time_draws_only_the_bar(self):
        v = view("focus", 600, hide_time=True)
        self.assertEqual((v.show_time, v.visible), (False, True))
        self.assertAlmostEqual(v.progress, 0.5)

    def test_idle_hidden_unless_pinned_then_mini(self):
        self.assertFalse(view("idle").visible)
        v = view("idle", pinned=True)
        self.assertEqual((v.visible, v.layout, v.label, v.time_text), (True, "mini", "Hazır", ""))

    def test_done_shows_8_seconds_then_closes(self):
        done = ("focus_done", NOW - 7)
        v = view("idle", last_done=done)
        self.assertEqual((v.visible, v.phase, v.label, v.accent), (True, "done", "Odak", cv.GOLD))
        self.assertFalse(view("idle", last_done=("focus_done", NOW - 8)).visible)
        self.assertFalse(view("idle", last_done=("focus_done", NOW + 5)).visible)                    # saat geri alındıysa gösterme
        self.assertEqual(view("idle", last_done=("break_done", NOW - 1)).accent, cv.GREEN)
        self.assertEqual(view("idle", last_done=("break_done", NOW - 1)).label, "Mola")

    def test_done_with_pin_returns_to_idle_mini(self):
        v = view("idle", last_done=("focus_done", NOW - 30), pinned=True)
        self.assertEqual((v.visible, v.phase), (True, "idle"))

    def test_running_session_beats_old_done_marker(self):
        v = view("break", 200, last_done=("focus_done", NOW - 1))
        self.assertEqual(v.phase, "break")

    def test_hidden_in_fullscreen_night_card_and_when_disabled(self):
        self.assertFalse(view("focus", 100, fullscreen=True).visible)
        self.assertFalse(view("break", 100, night=True).visible)
        self.assertFalse(view("focus", 100, enabled=False).visible)
        self.assertFalse(view("idle", pinned=True, fullscreen=True).visible)

    def test_final_minute_pulse_only_in_last_60s_of_focus(self):
        self.assertTrue(view("focus", 60).pulse)
        self.assertTrue(view("focus", 1).pulse)
        self.assertFalse(view("focus", 61).pulse)
        self.assertFalse(view("break", 30).pulse)
        self.assertFalse(view("idle", pinned=True).pulse)

    def test_clock_format(self):
        self.assertEqual([cv.format_clock(s) for s in (0, 5, 65, 3599, 6000, -3)], ["00:00", "00:05", "01:05", "59:59", "100:00", "00:00"])

    def test_progress_is_clamped(self):
        v = cv.compute_view(kind="focus", remaining_s=1, progress=3.0, last_done=None, now_ts=NOW, cfg=CFG)
        self.assertEqual(v.progress, 1.0)

    def test_idle_opacity(self):
        self.assertEqual(cv.idle_opacity(3.9, True), 1.0)
        self.assertEqual(cv.idle_opacity(4.0, True), cv.IDLE_OPACITY)
        self.assertEqual(cv.idle_opacity(60, False), 1.0)

    def test_breath_cycle(self):
        label0, s0, o0 = cv.breath_state(0)
        label4, s4, o4 = cv.breath_state(4.0)
        self.assertEqual(label0, "Nefes al")
        self.assertAlmostEqual(s0, 0.5, places=3)
        self.assertAlmostEqual(o0, 0.35, places=3)
        self.assertEqual(label4, "Nefes ver")
        self.assertAlmostEqual(s4, 1.0, places=3)                                                   # 4. sn (döngünün %40'ı) tepe
        self.assertAlmostEqual(o4, 1.0, places=3)
        _l, s10, o10 = cv.breath_state(10.0)
        self.assertAlmostEqual(s10, 0.5, places=3)
        self.assertAlmostEqual(o10, 0.35, places=3)
        self.assertEqual(cv.breath_state(14.0), cv.breath_state(4.0))                               # döngü 10 sn'de tekrarlar
        _l, s2, _o = cv.breath_state(2.0)
        self.assertTrue(0.5 < s2 < 1.0)
        for t in [i / 10 for i in range(0, 200)]:
            _l, s, o = cv.breath_state(t)
            self.assertTrue(0.5 - 1e-9 <= s <= 1.0 + 1e-9 and 0.35 - 1e-9 <= o <= 1.0 + 1e-9, t)

    def test_breath_and_pulse_are_static_with_reduced_motion(self):
        self.assertEqual({cv.breath_state(t, True) for t in (0, 1.3, 4, 7.7)}, {("Nefes", 0.75, 0.7)})
        self.assertEqual({cv.pulse_alpha(t, True) for t in (0, 0.3, 0.9)}, {1.0})
        self.assertTrue(all(0.59 <= cv.pulse_alpha(t / 10) <= 1.0 for t in range(30)))


class FocusLastDoneTests(unittest.TestCase):
    def test_manager_records_done_marker_and_clock_stays_manager_driven(self):
        store = Store(":memory:")
        self.addCleanup(store.close)
        cfg = st.normalize({})["focus"]
        cfg["auto_break"] = False
        fm = FocusManager(store, lambda: cfg)
        fm.start_focus(1000, minutes=25)
        self.assertEqual(fm.remaining(1000 + 600), 900)
        self.assertEqual(fm.progress(1000 + 750), 0.5)
        self.assertIsNone(fm.last_done)
        self.assertEqual(fm.tick(1000 + 1500), "focus_done")
        self.assertEqual(fm.last_done, ("focus_done", 2500))
        fm.start_break(2500, minutes=5)
        self.assertEqual(fm.tick(2500 + 300), "break_done")
        self.assertEqual(fm.last_done, ("break_done", 2800))


class PackagingTests(unittest.TestCase):
    ROOT = Path(__file__).resolve().parent.parent

    def test_spec_ships_fonts_and_quotes(self):
        spec = (self.ROOT / "packaging" / "pera.spec").read_text(encoding="utf-8")
        self.assertIn('"assets" / "fonts"', spec)
        self.assertIn('"pera" / "data" / "sozler.json"', spec)

    def test_anton_font_and_license_are_in_the_repo(self):
        font = self.ROOT / "assets" / "fonts" / "Anton-Regular.ttf"
        self.assertTrue(font.is_file() and font.stat().st_size > 50_000)
        self.assertEqual(font.read_bytes()[:4], b"\x00\x01\x00\x00")                              # TrueType
        lic = (self.ROOT / "assets" / "fonts" / "OFL.txt").read_text(encoding="utf-8", errors="replace")
        self.assertIn("SIL Open Font License", lic)

    def test_quotes_file_is_found_by_resource_path(self):
        self.assertTrue(resource_path("pera/data/sozler.json").is_file())


if __name__ == "__main__":
    unittest.main()
