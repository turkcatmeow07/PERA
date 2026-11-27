"""Bitiş sesi akışı (T5.3): winapi.play_wav ve Controller._maybe_chime koşulları. Gerçek ses çalmaz."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pera.activity import winapi


class PlayWavTests(unittest.TestCase):
    def test_non_windows_is_false(self):
        with mock.patch.object(winapi, "IS_WINDOWS", False):
            self.assertFalse(winapi.play_wav(b"RIFFxxxx"))

    def test_empty_data_is_false(self):
        with mock.patch.object(winapi, "IS_WINDOWS", True):
            self.assertFalse(winapi.play_wav(b""))

    def test_windows_uses_memory_async_playsound(self):
        fake = mock.Mock(SND_MEMORY=4, SND_ASYNC=1)
        with mock.patch.object(winapi, "IS_WINDOWS", True), mock.patch.dict(sys.modules, {"winsound": fake}):
            self.assertTrue(winapi.play_wav(b"RIFFdata"))
        fake.PlaySound.assert_called_once_with(b"RIFFdata", 5)

    def test_playsound_error_is_false_not_a_crash(self):
        fake = mock.Mock(SND_MEMORY=4, SND_ASYNC=1)
        fake.PlaySound.side_effect = RuntimeError("x")
        with mock.patch.object(winapi, "IS_WINDOWS", True), mock.patch.dict(sys.modules, {"winsound": fake}), \
                mock.patch.object(winapi.log, "exception"):
            self.assertFalse(winapi.play_wav(b"RIFFdata"))


_SCRIPT = r"""
import datetime as dt, json, sys, types
from pera import app

def run(case):
    played = []
    app.winapi.play_wav = lambda data: played.append(len(data)) or True
    cfg = {"enabled": True, "sound": True}
    cfg.update(case.get("cfg", {}))
    settings = types.SimpleNamespace(get=lambda section, key=None: cfg)
    focus = types.SimpleNamespace(last_done=case.get("done", ("focus_done", 100)))
    brain = types.SimpleNamespace(focus=focus, hard_zone=lambda now: case.get("zone", False))
    ctrl = types.SimpleNamespace(brain=brain, settings=settings, _last_chime_done=case.get("seen"), _chime_wav=None,
                                 _corner_context=lambda: case.get("ctx", {}))
    app.Controller._maybe_chime(ctrl, dt.datetime(2026, 11, 6, 14, 0))
    first = len(played)
    app.Controller._maybe_chime(ctrl, dt.datetime(2026, 11, 6, 14, 0))        # aynı bitiş ikinci kez çalmaz
    return {"first": first, "second": len(played)}

cases = {
    "plays": {},
    "no_done": {"done": None},
    "sound_off": {"cfg": {"sound": False}},
    "corner_off": {"cfg": {"enabled": False}},
    "sleep_zone": {"zone": True},
    "fullscreen": {"ctx": {"fullscreen": True}},
    "presentation": {"ctx": {"quiet": True}},
    "already_seen": {"seen": ("focus_done", 100)},
}
print("RESULT " + json.dumps({k: run(v) for k, v in cases.items()}))
"""


class MaybeChimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, PERA_DATA_DIR=tmp, QT_QPA_PLATFORM="offscreen", PERA_BLOCK_OS_SHUTDOWN="1")
            done = subprocess.run([sys.executable, "-c", _SCRIPT], env=env, capture_output=True, text=True, timeout=90,
                                  cwd=str(Path(__file__).resolve().parent.parent))
        assert done.returncode == 0, done.stderr[-2000:]
        line = [ln for ln in done.stdout.splitlines() if ln.startswith("RESULT ")][-1]
        cls.r = json.loads(line[len("RESULT "):])

    def test_plays_once_per_finish(self):
        self.assertEqual(self.r["plays"], {"first": 1, "second": 1})

    def test_silent_cases(self):
        for name in ("no_done", "sound_off", "corner_off", "sleep_zone", "fullscreen", "presentation", "already_seen"):
            self.assertEqual(self.r[name]["second"], 0, name)


if __name__ == "__main__":
    unittest.main()
