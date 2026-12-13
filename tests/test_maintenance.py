"""Bakım (T3.3): kurulum türü, kaldırma kapısı, kaldırıcı başlatma. Yıkıcı komut hiçbir testte gerçekten çalışmaz."""
from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pera.activity import winapi
from pera.core import maintenance
from pera.core.brain import Brain, MemoryKV
from pera.core.messages import MessageBook
from pera.core.settings import Settings
from pera.core.store import Store

EXE = r"C:\Users\ali\AppData\Local\Programs\Pera\Pera.exe"
UNINS = r"C:\Users\ali\AppData\Local\Programs\Pera\unins000.exe"


class InstallKindTests(unittest.TestCase):
    def test_uninstaller_path_sits_next_to_exe(self):
        self.assertEqual(maintenance.uninstaller_path(EXE), UNINS)

    def test_installed_when_uninstaller_exists(self):
        info = maintenance.install_info(EXE, lambda p: p == UNINS)
        self.assertEqual((info.kind, info.uninstaller), (maintenance.INSTALLED, UNINS))
        self.assertEqual(maintenance.install_kind(EXE, lambda p: p == UNINS), "installed")

    def test_portable_when_no_uninstaller(self):
        info = maintenance.install_info(EXE, lambda p: False)
        self.assertEqual((info.kind, info.uninstaller), (maintenance.PORTABLE, None))

    def test_dev_when_not_frozen_or_not_an_exe(self):
        self.assertEqual(maintenance.install_kind(EXE, lambda p: True, frozen=False), "dev")
        self.assertEqual(maintenance.install_kind(None, lambda p: True), "dev")
        self.assertEqual(maintenance.install_kind("/usr/bin/python3", lambda p: True), "dev")

    def test_exists_error_means_portable(self):
        def boom(_p):
            raise OSError("x")
        self.assertEqual(maintenance.install_kind(EXE, boom), "portable")

    def test_texts_exist_for_every_kind(self):
        for kind in (maintenance.INSTALLED, maintenance.PORTABLE, maintenance.DEV):
            self.assertTrue(maintenance.kind_text(kind))
        self.assertIn("silerek kaldırılır", maintenance.kind_text(maintenance.PORTABLE))


class BlockReasonTests(unittest.TestCase):
    def test_pure_rule(self):
        self.assertEqual(maintenance.uninstall_blocked_reason(exit_locked=False, hard_zone=False), "")
        self.assertTrue(maintenance.uninstall_blocked_reason(exit_locked=True, hard_zone=False))
        self.assertTrue(maintenance.uninstall_blocked_reason(exit_locked=False, hard_zone=True))

    def make_brain(self, now):
        settings, _ = Settings.load(None)
        store = Store(":memory:")
        self.addCleanup(store.close)

        class Act:
            def snapshot(self):
                return None
        return Brain(settings, store, Act(), messages=MessageBook(None), kv=MemoryKV(), clock=lambda: now, trial=False)

    def test_real_brain_blocks_in_sleep_zone_and_allows_in_daytime(self):
        day, night = dt.datetime(2026, 11, 6, 14, 0), dt.datetime(2026, 11, 7, 3, 0)
        b = self.make_brain(day)
        self.assertEqual(maintenance.uninstall_blocked_reason(exit_locked=b.exit_locked(day), hard_zone=b.hard_zone(day)), "")
        b = self.make_brain(night)
        self.assertTrue(maintenance.uninstall_blocked_reason(exit_locked=b.exit_locked(night), hard_zone=b.hard_zone(night)))


class LaunchUninstallerTests(unittest.TestCase):
    def setUp(self):
        self._env = mock.patch.dict(os.environ, {"PERA_BLOCK_OS_SHUTDOWN": ""})
        self._env.start()
        self.addCleanup(self._env.stop)

    def test_blocked_in_tests_by_the_shutdown_lock(self):
        with mock.patch.dict(os.environ, {"PERA_BLOCK_OS_SHUTDOWN": "1"}), mock.patch.object(winapi, "IS_WINDOWS", True), \
                mock.patch.object(winapi.subprocess, "Popen") as popen:
            self.assertFalse(winapi.launch_uninstaller(UNINS))
            popen.assert_not_called()

    def test_nothing_runs_outside_windows(self):
        with mock.patch.object(winapi, "IS_WINDOWS", False), mock.patch.object(winapi.subprocess, "Popen") as popen:
            self.assertFalse(winapi.launch_uninstaller(UNINS))
            popen.assert_not_called()

    def test_launches_only_an_existing_absolute_unins_exe_without_shell(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = Path(tmp, "unins000.exe")
            good.write_bytes(b"x")
            other = Path(tmp, "Pera.exe")
            other.write_bytes(b"x")
            with mock.patch.object(winapi, "IS_WINDOWS", True), mock.patch.object(winapi.subprocess, "Popen") as popen:
                self.assertTrue(winapi.launch_uninstaller(str(good)))
                args, kwargs = popen.call_args
                self.assertEqual(args[0], [str(good)])
                self.assertIs(kwargs["shell"], False)
                popen.reset_mock()
                self.assertFalse(winapi.launch_uninstaller(str(other)))          # kaldırıcı değil
                self.assertFalse(winapi.launch_uninstaller(str(Path(tmp, "unins001.exe"))))   # yok
                self.assertFalse(winapi.launch_uninstaller("unins000.exe"))      # tam yol değil
                popen.assert_not_called()

    def test_start_error_is_false(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = Path(tmp, "unins000.exe")
            good.write_bytes(b"x")
            with mock.patch.object(winapi, "IS_WINDOWS", True), mock.patch.object(winapi.subprocess, "Popen", side_effect=OSError("x")):
                self.assertFalse(winapi.launch_uninstaller(str(good)))


_GATE_SCRIPT = r"""
import json, sys, types
from pera import app
from pera.core import maintenance

mode = sys.argv[1]
ev = []

class FakeBrain:
    def __init__(self, locked): self.locked = locked
    def exit_locked(self, now=None): return self.locked
    def hard_zone(self, now=None): return False

class FakeTrusted:
    def now(self): return None

class FakeDialog:
    def __init__(self, brain, now, parent=None, uninstall=False):
        ev.append(["dialog", uninstall])
    def run(self, anchor=None):
        return mode in ("ok", "launchfail")

kind = "portable" if mode == "portable" else "installed"
ctrl = types.SimpleNamespace(_quitting=False, _dialog_open=False, window=None, trusted=FakeTrusted(),
                             brain=FakeBrain(mode == "locked"),
                             notify=lambda m: ev.append(["notify"]), quit=lambda: ev.append(["quit"]),
                             require_pin=lambda t: True)
ctrl.install_info = lambda: maintenance.InstallInfo(kind, r"C:\Pera\unins000.exe" if kind == "installed" else None)
ctrl.uninstall_block_reason = lambda: app.Controller.uninstall_block_reason(ctrl)

def fake_launch(path):
    ev.append(["launch", path])
    return mode == "ok"

app.dialogs.ExitDialog = FakeDialog
app.winapi.launch_uninstaller = fake_launch
app.Controller.request_uninstall(ctrl)
print("RESULT " + json.dumps({"events": ev, "legit": getattr(ctrl, "_legit_exit", False), "dlg_open": ctrl._dialog_open}))
"""


class UninstallGateFlowTests(unittest.TestCase):
    """Controller.request_uninstall: kapı sırası (kilit -> pencere -> kaldırıcı -> çıkış). Gerçek PySide6 alt süreçte."""

    def run_mode(self, mode: str) -> dict:
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, PERA_DATA_DIR=tmp, QT_QPA_PLATFORM="offscreen", PERA_BLOCK_OS_SHUTDOWN="1")
            done = subprocess.run([sys.executable, "-c", _GATE_SCRIPT, mode], env=env, capture_output=True, text=True,
                                  timeout=90, cwd=str(Path(__file__).resolve().parent.parent))
        self.assertEqual(done.returncode, 0, done.stderr)
        line = [ln for ln in done.stdout.splitlines() if ln.startswith("RESULT ")][-1]
        return json.loads(line[len("RESULT "):])

    def test_ok_runs_gate_then_uninstaller_then_exits_as_legit_exit(self):
        r = self.run_mode("ok")
        self.assertEqual(r["events"], [["dialog", True], ["launch", r"C:\Pera\unins000.exe"], ["quit"]])
        self.assertTrue(r["legit"])
        self.assertFalse(r["dlg_open"])

    def test_cancelled_dialog_changes_nothing(self):
        r = self.run_mode("cancel")
        self.assertEqual(r["events"], [["dialog", True]])
        self.assertFalse(r["legit"])

    def test_locked_period_never_opens_dialog_or_uninstaller(self):
        r = self.run_mode("locked")
        self.assertEqual(r["events"], [["notify"]])
        self.assertFalse(r["legit"])

    def test_portable_copy_has_nothing_to_uninstall(self):
        r = self.run_mode("portable")
        self.assertEqual(r["events"], [["notify"]])

    def test_uninstaller_start_failure_keeps_pera_running(self):
        r = self.run_mode("launchfail")
        self.assertEqual(r["events"], [["dialog", True], ["launch", r"C:\Pera\unins000.exe"], ["notify"]])
        self.assertFalse(r["legit"])


ROOT = Path(__file__).resolve().parent.parent


class InstallerFilesTests(unittest.TestCase):
    def test_installer_registers_a_proper_uninstall_entry(self):
        text = (ROOT / "packaging" / "installer.iss").read_text(encoding="utf-8-sig")
        for needle in ("UninstallDisplayIcon={app}\\Pera.exe", "UninstallDisplayName={#AppName}", "VersionInfoVersion={#AppVersion}",
                       "AppComments=", "PrivilegesRequired=lowest"):
            self.assertIn(needle, text)

    def test_build_script_explains_missing_inno_setup_and_stays_ascii_crlf(self):
        raw = (ROOT / "build_windows.bat").read_bytes()
        self.assertTrue(all(b < 128 for b in raw), "build_windows.bat yalnızca ASCII olmalı")
        self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"), "build_windows.bat CRLF olmalı")
        text = raw.decode("ascii")
        self.assertIn("winget install JRSoftware.InnoSetup", text)
        self.assertIn("Kurulum dosyasi uretilmedi", text)


if __name__ == "__main__":
    unittest.main()
