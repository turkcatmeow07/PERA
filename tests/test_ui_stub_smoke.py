"""Sahte Qt ile arayüz modüllerini içe aktarır ve oluşturur (Python düzeyi duman testi)."""
import datetime as dt
import unittest
from unittest import mock

from tests import qt_stub

from pera.activity.service import Snapshot
from pera.core.brain import Brain
from pera.core.messages import MessageBook
from pera.core.settings import Settings
from pera.core.store import Store


class FakeActivity:
    def snapshot(self):
        return Snapshot(ts=1, user_active=True, notification="ok", mode="pera", aw_state="unreachable")

    def test_connection(self, host, port):
        return False, "yok"

    def start(self): pass
    def stop(self): pass


class StubSmoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.names = qt_stub.install()

    @classmethod
    def tearDownClass(cls):
        qt_stub.uninstall(cls.names)

    def make(self):
        s, _ = Settings.load(None)
        s.update("tracking", enabled=True)
        store = Store(":memory:")
        self.addCleanup(store.close)
        act = FakeActivity()
        brain = Brain(s, store, act, messages=MessageBook(None),
                      clock=lambda: dt.datetime(2026, 11, 6, 22, 40))
        from pera.ui.context import Ctx
        ctx = Ctx(s, store, act, brain)
        ctx.controller = mock.MagicMock()
        ctx.controller.guarded_toggle.return_value = True
        ctx.controller.confirm.return_value = True
        ctx.controller.test_aw.return_value = (True, "ok")
        store.add_activity("pera", "active", "code.exe", 1_700_000_000, 1_700_003_600)
        store.task_add("görev", 1)
        return ctx

    def test_all_ui_modules_import(self):
        import importlib
        for name in ("theme", "icons", "widgets", "frame", "inputs", "dialogs", "toast", "window", "pet",
                     "pages.common", "pages.overview", "pages.daily", "pages.usage", "pages.focus", "pages.night", "pages.mascot", "pages.settings_page", "traypanel"):
            importlib.import_module(f"pera.ui.{name}")
        importlib.import_module("pera.app")

    def test_main_window_and_all_pages_refresh(self):
        from pera.ui.window import MainWindow
        ctx = self.make()
        win = MainWindow(ctx)
        expected = {"overview": "OverviewPage", "daily": "DailyPage", "usage": "UsagePage",
                    "focus": "FocusPage", "night": "NightPage", "mascot": "MascotPage", "settings": "SettingsPage"}
        for key in ("overview", "daily", "usage", "focus", "night", "mascot", "settings"):
            self.assertEqual(type(win.pages[key]).__name__, expected[key], f"{key} sayfası oluşturulamadı")
            win.show_page(key)
            win.pages[key].refresh(True)
        for page in win.pages.values():
            self.assertTrue(hasattr(page, "refresh"), page)   # sayfa oluşturulamazsa etiket döner
        win.refresh_current(True)
        win.set_status("x")

    def test_closing_voluntary_shutdown_countdown_cancels_windows_command(self):
        from pera.ui.dialogs import ShutdownDialog
        from unittest import mock
        brain = mock.MagicMock()
        brain.night_info.return_value.night = object()
        brain.night_state.return_value = {"checked": []}
        brain.clock.return_value = dt.datetime(2026, 11, 6, 23, 0)
        data = {"mode": "offer", "countdown_s": 5, "title": "Kapanış",
                "body": "Bilgisayarı kapat.", "checklist": [], "options": []}
        from pera.ui.frame import Sheet
        with mock.patch("pera.ui.dialogs.winapi.IS_WINDOWS", True), \
             mock.patch("pera.ui.dialogs.winapi.shutdown_start", return_value=True), \
             mock.patch("pera.ui.dialogs.winapi.shutdown_abort") as abort, \
             mock.patch.object(Sheet, "reject", create=True) as base_reject:
            dlg = ShutdownDialog(brain, data)
            dlg._start_shutdown()
            self.assertTrue(dlg._shutdown_started)
            dlg.reject()  # X / Esc on the voluntary offer
            abort.assert_called_once_with()
            self.assertFalse(dlg._shutdown_started)
            base_reject.assert_called_once_with()

    def test_deadline_dialog_never_starts_shutdown_without_explicit_click(self):
        from pera.ui.dialogs import ShutdownDialog
        brain = mock.MagicMock()
        brain.night_info.return_value.night = object()
        brain.night_state.return_value = {"checked": []}
        brain.clock.return_value = dt.datetime(2026, 11, 7, 23, 0)
        data = {"mode": "deadline", "countdown_s": 5, "title": "Kapanış saati",
                "body": "Sen onaylamadan kapanmaz.", "checklist": [], "options": []}
        with mock.patch("pera.ui.dialogs.winapi.IS_WINDOWS", True), \
             mock.patch("pera.ui.dialogs.winapi.shutdown_start", return_value=True) as start, \
             mock.patch("pera.ui.dialogs.winapi.shutdown_abort") as abort, \
             mock.patch("pera.ui.frame.Sheet.reject", create=True) as base_reject:
            dlg = ShutdownDialog(brain, data)
            start.assert_not_called()  # showing a deadline dialog must be harmless
            dlg.reject()               # X/Esc must close without any shutdown call
            start.assert_not_called()
            base_reject.assert_called_once_with()
            self.assertFalse(dlg._shutdown_started)
            dlg2 = ShutdownDialog(brain, data)
            dlg2._start_shutdown()      # only explicit button action starts it
            start.assert_called_once_with(5, "Pera: gece rutini kapanışı")
            dlg2.reject()               # X/Esc cancels even a user-started countdown
            abort.assert_called_once_with()
            self.assertFalse(dlg2._shutdown_started)

    def test_focus_reflection_dialog_builds(self):
        from pera.ui.dialogs import FocusReflectionDialog
        dlg = FocusReflectionDialog()
        self.assertEqual(dlg.text_value, "")
        dlg._save()
        self.assertEqual(dlg.text_value, "")

    def test_pages_refresh_in_all_night_states(self):
        from pera.ui.window import MainWindow
        for hour in (10, 21, 22, 23):
            ctx = self.make()
            ctx.brain.clock = lambda h=hour: dt.datetime(2026, 11, 6, h, 40)
            win = MainWindow(ctx)
            for p in win.pages.values():
                p.refresh(True)
        ctx = self.make()
        ctx.settings.update("tracking", enabled=False)
        MainWindow(ctx).pages["overview"].refresh(True)

    def test_dialogs_construct_and_submit(self):
        from pera.ui import dialogs
        ctx = self.make()
        now = dt.datetime(2026, 11, 6, 22, 40)
        dialogs.ReasonDialog("t", "m", "Tamam", 20)
        sn = dialogs.SnoozeDialog(ctx.brain, now)
        sn.box.text = lambda: "Teslim edilecek rapor için çalışıyorum"
        sn._submit()
        pd = dialogs.PostponeDialog(ctx.brain, now)
        dialogs.ExitDialog(ctx.brain, now)._quit()
        dialogs.ConfirmDialog("a", "b", "c")
        eff = ctx.brain.manual_shutdown_prompt(now)
        sd = dialogs.ShutdownDialog(ctx.brain, eff.data)
        # Gerçek shutdown.exe ASLA çağrılmaz: Windows'ta bile komutlar sahtelenir.
        with mock.patch("pera.ui.dialogs.winapi.IS_WINDOWS", True), \
             mock.patch("pera.ui.dialogs.winapi.shutdown_start", return_value=True) as start, \
             mock.patch("pera.ui.dialogs.winapi.shutdown_abort") as abort:
            sd._start_shutdown(); sd._tick(); sd._abort()
            start.assert_called_once()
            abort.assert_called_once()
        dl = ctx.brain.manual_shutdown_prompt(dt.datetime(2026, 11, 6, 23, 59))
        dl.data["mode"] = "deadline"
        dialogs.ShutdownDialog(ctx.brain, dl.data)
        w = dialogs.FirstRunWizard(ctx.settings)
        w._plan()
        w._finish()
        self.assertTrue(ctx.settings.get("setup_done"))

    def test_toast_and_widgets(self):
        from pera.ui import widgets
        from pera.ui.toast import ToastWindow
        t = ToastWindow({"kind": "pre", "title": "a", "body": "b", "actions": [("snooze", "Sustur"), ("dismiss", "Tamam")],
                         "timeout_s": 10})
        t.present(); t.close_with("dismiss")
        widgets.BarChart().set_data([1, 2], ["a", "b"], 1)
        widgets.DayStrip().set_data([(0.1, 0.2, "active")], 0.5)
        widgets.GardenView().set_days([("Pzt", 4)])
        widgets.AppBars().set_rows([("a", 10)])
        widgets.Ring().set_state(0.4, "focus", "10:00", "odak")

    def test_pet_window_logic_runs(self):
        from pera.ui.pet import PetWindow
        ctx = self.make()
        from unittest.mock import patch
        pet = PetWindow(ctx.brain, ctx.settings)
        pet._setup()
        pet.cue("done")
        # Fake Qt's QPixmap is deliberately inert; real image loading is checked
        # by tools/smoke_ui.py on the Windows build machine.
        with patch("pera.ui.pet.SpriteBank.frames", return_value=[object()]):
            for _ in range(30):
                pet._step()
        self.assertIsNotNone(pet._pix)

    def test_controller_wiring(self):
        from pera.app import Controller
        ctx = self.make()
        c = Controller(mock.MagicMock(), ctx.settings, ctx.store, ctx.activity, ctx.brain, ctx, False)
        ctx.controller = c
        c.apply_theme()
        c.start()
        c._tick()
        c.set_setting("sleep", "wake", "06:30")
        c.set_setting("mascot", "enabled", True)
        c.start_focus(25); c.stop_focus(); c.start_break()
        c.show_toast({"kind": "pre", "title": "a", "body": "b", "actions": [("dismiss", "Tamam")], "timeout_s": 5})
        c._toast_done("pre", "dismiss")
        self.assertTrue(c.guarded_toggle("night", "shutdown_enabled", True, "x"))
        c.notify("merhaba")
        c._housekeeping(dt.datetime(2026, 11, 6, 22, 40))
        c.go("settings")


if __name__ == "__main__":
    unittest.main()
