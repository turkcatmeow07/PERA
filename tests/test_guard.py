"""Gözcü: Görev Zamanlayıcı yedeği, meşru çıkış işareti ve --guard kısa devre."""
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

from pera import guard
from pera.activity import winapi

NS = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}


class TaskXmlTests(unittest.TestCase):
    def setUp(self):
        self.xml = guard.build_task_xml(r"C:\Program Files\Pera & Co\Pera.exe")
        self.root = ET.fromstring(self.xml.split("?>", 1)[1])

    def find(self, path):
        return self.root.find(path, NS)

    def test_runs_pera_with_guard_flag_every_minute(self):
        self.assertEqual(self.find("t:Actions/t:Exec/t:Command").text, r"C:\Program Files\Pera & Co\Pera.exe")   # & kaçışlı
        self.assertEqual(self.find("t:Actions/t:Exec/t:Arguments").text, "--guard")
        self.assertEqual(self.find("t:Triggers/t:TimeTrigger/t:Repetition/t:Interval").text, "PT1M")
        self.assertEqual(self.find("t:Triggers/t:TimeTrigger/t:Repetition/t:StopAtDurationEnd").text, "false")

    def test_runs_on_battery_without_time_limit_and_without_admin(self):
        self.assertEqual(self.find("t:Settings/t:DisallowStartIfOnBatteries").text, "false")
        self.assertEqual(self.find("t:Settings/t:StopIfGoingOnBatteries").text, "false")
        self.assertEqual(self.find("t:Settings/t:ExecutionTimeLimit").text, "PT0S")          # Pera'yı 72 saatte öldürmesin
        self.assertEqual(self.find("t:Settings/t:MultipleInstancesPolicy").text, "IgnoreNew")
        self.assertEqual(self.find("t:Principals/t:Principal/t:RunLevel").text, "LeastPrivilege")
        self.assertEqual(self.find("t:Principals/t:Principal/t:LogonType").text, "InteractiveToken")

    def test_file_encoding_works_for_schtasks(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "task.xml"
            path.write_text(self.xml, encoding="utf-16")
            raw = path.read_bytes()
            self.assertTrue(raw[:2] in (b"\xff\xfe", b"\xfe\xff"))                            # UTF-16 BOM
            self.assertIn('encoding="UTF-16"', self.xml.splitlines()[0])


class LegitExitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def test_active_in_the_same_boot_and_within_twelve_hours(self):
        guard.mark_legit_exit(self.dir, tick_ms=1_000_000, now_ts=10_000)
        self.assertTrue(guard.legit_exit_active(self.dir, tick_ms=1_500_000, now_ts=10_600))
        self.assertTrue(guard.legit_exit_active(self.dir, tick_ms=1_000_000, now_ts=10_000 + 12 * 3600))

    def test_inactive_after_reboot_after_twelve_hours_or_when_cleared(self):
        guard.mark_legit_exit(self.dir, tick_ms=36_000_000, now_ts=10_000)
        self.assertFalse(guard.legit_exit_active(self.dir, tick_ms=60_000, now_ts=10_300))        # yeniden başlatıldı
        self.assertFalse(guard.legit_exit_active(self.dir, tick_ms=36_500_000, now_ts=10_000 + 12 * 3600 + 1))
        guard.mark_legit_exit(self.dir, 1, 10_000)
        guard.clear_legit_exit(self.dir)
        self.assertFalse(guard.legit_exit_active(self.dir, 2, 10_001))

    def test_missing_or_corrupt_file_is_not_a_legit_exit(self):
        self.assertFalse(guard.legit_exit_active(self.dir, 1, 1))
        (self.dir / guard.LEGIT_EXIT_FILE).write_text("{bozuk", encoding="utf-8")
        self.assertFalse(guard.legit_exit_active(self.dir, 1, 1))


class SyncPlanTests(unittest.TestCase):
    def test_plan_table(self):
        plan = guard.sync_plan
        self.assertEqual(plan(False, True, False, None, "x"), "none")                 # geliştirmede kurulmaz
        self.assertEqual(plan(True, True, False, None, "x"), "install")
        key = guard.stored_key("x")
        self.assertEqual(plan(True, True, True, key, "x"), "none")
        self.assertEqual(plan(True, True, True, "x", "x"), "install")                 # eski kayıt (5 dk'lık görev): 1 dk'ya yenile
        self.assertEqual(plan(True, True, True, guard.stored_key("x", 5), "x"), "install")
        self.assertEqual(plan(True, True, True, "eski|1", "x"), "install")            # exe taşındı: yenile
        self.assertEqual(plan(True, False, True, key, "x"), "remove")
        self.assertEqual(plan(True, False, False, None, "x"), "none")


class SchtasksCommandTests(unittest.TestCase):
    def run_with(self, fn, returncode=0, windows=True):
        with mock.patch.object(winapi, "IS_WINDOWS", windows), \
             mock.patch.object(winapi.subprocess, "run", return_value=mock.Mock(returncode=returncode)) as run:
            result = fn()
        return result, run

    def test_install_remove_exists_commands(self):
        ok, run = self.run_with(lambda: winapi.guard_task_install(r"C:\t\task.xml", "Pera Guard"))
        self.assertTrue(ok)
        args = run.call_args[0][0]
        self.assertTrue(args[0].lower().endswith("schtasks.exe"))
        self.assertEqual(args[1:], ["/Create", "/TN", "Pera Guard", "/XML", r"C:\t\task.xml", "/F"])
        self.assertIs(run.call_args[1]["shell"], False)
        _, run = self.run_with(lambda: winapi.guard_task_remove("Pera Guard"))
        self.assertEqual(run.call_args[0][0][1:], ["/Delete", "/TN", "Pera Guard", "/F"])
        ok, run = self.run_with(lambda: winapi.guard_task_exists("Pera Guard"), returncode=1)
        self.assertFalse(ok)
        self.assertEqual(run.call_args[0][0][1:], ["/Query", "/TN", "Pera Guard"])

    def test_nothing_runs_outside_windows(self):
        ok, run = self.run_with(lambda: winapi.guard_task_install("x", "y"), windows=False)
        self.assertFalse(ok)
        run.assert_not_called()


_GUARD_SCRIPT = """
import sys, time
from unittest import mock
from pera import app, guard, paths

mode = sys.argv[1]
if mode == "legit":
    guard.mark_legit_exit(paths.data_dir(), tick_ms=0, now_ts=int(time.time()))
    # Uyku bölgesi kuralı gerçek saate bağlıdır (01:00-07:00 arası meşru çıkış yok sayılır); o kural ayrı testlerde
    # sabit saatlerle sınanır. Burada yalnızca "meşru çıkış sürerken gözcü Qt açmaz" davranışı, saatten bağımsız denenir.
    guard.must_ignore_legit_exit = lambda *args, **kwargs: False
handle = None if mode == "running" else object()
with mock.patch.object(app.winapi, "acquire_single_instance", return_value=handle), \\
     mock.patch.object(app, "QApplication", side_effect=AssertionError("Qt acilmamaliydi")):
    print("RESULT", app.run(["Pera.exe", "--guard"]))
"""


class GuardModeTests(unittest.TestCase):
    """`Pera.exe --guard`: Qt'yi açmadan karar verir. Gerçek Qt'yi içe aktardığı için temiz bir süreçte çalışır."""

    def run_mode(self, mode: str) -> str:
        import os
        import subprocess
        import sys
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, PERA_DATA_DIR=tmp, QT_QPA_PLATFORM="offscreen", PERA_BLOCK_OS_SHUTDOWN="1")
            done = subprocess.run([sys.executable, "-c", _GUARD_SCRIPT, mode], env=env, capture_output=True,
                                  text=True, timeout=90, cwd=str(Path(__file__).resolve().parent.parent))
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def test_exits_immediately_when_pera_is_already_running(self):
        self.assertIn("RESULT 0", self.run_mode("running"))

    def test_exits_immediately_after_a_legit_exit_in_the_same_session(self):
        self.assertIn("RESULT 0", self.run_mode("legit"))


class InstallerAndSettingsTests(unittest.TestCase):
    def test_installer_removes_and_pauses_the_guard_task(self):
        text = Path("packaging/installer.iss").read_text(encoding="utf-8-sig")
        self.assertIn(f'/Delete /TN ""{guard.GUARD_TASK_NAME}"" /F', text)
        self.assertIn("[UninstallRun]", text)
        self.assertIn(f'/Change /TN "{guard.GUARD_TASK_NAME}" /DISABLE', text)
        self.assertIn(f'/Change /TN "{guard.GUARD_TASK_NAME}" /ENABLE', text)

    def test_guard_is_on_by_default_and_can_be_switched_off_in_settings(self):
        from pera.core import settings as st
        self.assertTrue(st.normalize({})["guard"]["enabled"])
        self.assertFalse(st.normalize({"guard": {"enabled": False}})["guard"]["enabled"])


class LegitExitDoesNotCoverTheNightTests(unittest.TestCase):
    """Meşru çıkış gece 01:00 kapanışını atlatamaz: zorunlu bölgeye 15 dk kala gözcü yok sayar."""

    def settings(self, **night):
        from pera.core import settings as st
        s = st.Settings(None, st.normalize({}))
        if night:
            s.update("night", **night)
        return s

    def test_far_from_the_zone_the_legit_exit_is_respected(self):
        import datetime as dt
        s = self.settings()                                    # 23:00 - 07:00 -> bölge 01:00'de başlar
        for hour, minute in ((10, 0), (22, 0), (23, 30), (0, 30), (0, 44)):
            day = 7 if hour < 7 else 6
            self.assertFalse(guard.must_ignore_legit_exit(s, dt.datetime(2026, 11, day, hour, minute)), (hour, minute))

    def test_fifteen_minutes_before_and_inside_the_zone_it_is_ignored(self):
        import datetime as dt
        s = self.settings()
        self.assertTrue(guard.must_ignore_legit_exit(s, dt.datetime(2026, 11, 7, 0, 45)))
        self.assertTrue(guard.must_ignore_legit_exit(s, dt.datetime(2026, 11, 7, 3, 0)))
        self.assertTrue(guard.must_ignore_legit_exit(s, dt.datetime(2026, 11, 7, 6, 59)))
        self.assertFalse(guard.must_ignore_legit_exit(s, dt.datetime(2026, 11, 7, 7, 0)))

    def test_not_applied_when_shutdown_is_off_or_the_plan_is_absurd(self):
        import datetime as dt
        self.assertFalse(guard.must_ignore_legit_exit(self.settings(shutdown_enabled=False), dt.datetime(2026, 11, 7, 3, 0)))
        from pera.core import settings as st
        s = st.Settings(None, st.normalize({}))
        s.update("sleep", bedtime="23:00", wake="23:30")
        self.assertFalse(guard.must_ignore_legit_exit(s, dt.datetime(2026, 11, 6, 20, 0)))


if __name__ == "__main__":
    unittest.main()
