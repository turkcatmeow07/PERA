"""Gizlilik sözleşmesi: yasaklı yeteneklerin kodda bulunmadığını doğrular."""
import re
import unittest
from pathlib import Path

FORBIDDEN = {
    "ekran görüntüsü": r"ImageGrab|BitBlt|GetDC\b|PrintWindow|pyautogui|mss\b|grabWindow|\.grabWindow|screenshot",
    "pencere başlığı": r"GetWindowText|win32gui|GetWindowTextW|\.title\(\)\s*#\s*pencere",
    "tuş kaydı": r"SetWindowsHookEx|GetAsyncKeyState|GetKeyboardState|pynput|keyboard\.",
    "ağ (loopback dışı)": r"requests\.|urllib3|socket\.socket|http\.client|ftplib|smtplib|websocket",
    "kabuk komutu": r"shell\s*=\s*True|os\.system|(?<![.\w])eval\(|(?<![.\w])exec\(|pickle",
}


class PrivacyStatic(unittest.TestCase):
    def test_forbidden_capabilities_absent(self):
        for path in Path("pera").rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            for name, pattern in FORBIDDEN.items():
                self.assertIsNone(re.search(pattern, text), f"{path}: {name}")

    def test_only_aw_client_opens_urls_and_only_loopback(self):
        users = [p for p in Path("pera").rglob("*.py") if "urllib.request" in p.read_text(encoding="utf-8")]
        self.assertEqual([p.name for p in users], ["aw_client.py"])
        self.assertIn('LOOPBACK = ("127.0.0.1", "localhost", "::1")',
                      Path("pera/activity/aw_client.py").read_text(encoding="utf-8"))

    def test_subprocess_only_in_winapi_without_shell(self):
        users = [p.name for p in Path("pera").rglob("*.py")
                 if re.search(r"^\s*(import|from)\s+subprocess", p.read_text(encoding="utf-8"), re.M)]
        self.assertEqual(users, ["winapi.py"])


class ShutdownSafety(unittest.TestCase):
    """4.1.5: derleme sırasında bilgisayarın kapanmasına yol açan hatanın tekrarını önler."""

    def test_os_shutdown_is_blocked_during_tests(self):
        import os
        from unittest import mock
        from pera.activity import winapi
        self.assertEqual(os.environ.get("PERA_BLOCK_OS_SHUTDOWN"), "1")
        with mock.patch.object(winapi, "IS_WINDOWS", True), \
             mock.patch.object(winapi.subprocess, "run") as run, \
             mock.patch.object(winapi.subprocess, "Popen") as popen:
            self.assertFalse(winapi.shutdown_start(5, "x"))
            self.assertFalse(winapi.shutdown_abort())
            run.assert_not_called()
            popen.assert_not_called()

    def test_shutdown_commands_run_in_order_when_not_blocked(self):
        import os
        from unittest import mock
        from pera.activity import winapi
        calls = []

        class Done:
            returncode = 0

        with mock.patch.dict(os.environ, {"PERA_BLOCK_OS_SHUTDOWN": "0"}), \
             mock.patch.object(winapi, "IS_WINDOWS", True), \
             mock.patch.object(winapi.subprocess, "run", side_effect=lambda a, **k: calls.append(a) or Done()):
            self.assertTrue(winapi.shutdown_start(5, "x"))
            self.assertTrue(winapi.shutdown_abort())
        self.assertEqual([c[1] for c in calls], ["/s", "/a"])
        self.assertNotIn("/f", calls[0])

    def test_tests_that_start_a_shutdown_must_mock_it(self):
        for path in Path("tests").glob("test_*.py"):
            text = path.read_text(encoding="utf-8")
            if "_start_shutdown(" in text:
                self.assertIn("winapi.shutdown_start", text, f"{path}: gerçek kapatma çağrılabilir")

    def test_build_scripts_lock_os_shutdown(self):
        for name in ("build_windows.bat", "run_dev.bat"):
            if name == "build_windows.bat":
                self.assertIn("PERA_BLOCK_OS_SHUTDOWN=1", Path(name).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
