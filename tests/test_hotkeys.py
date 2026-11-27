"""Çoklu kısayol altyapısı (T3.2): sahte kayıt çağrısıyla başarı/çakışma/kaldırma/yönlendirme."""
from __future__ import annotations

import datetime as dt
import unittest
from unittest import mock

from pera.activity import winapi
from pera.core import health
from pera.core.brain import Brain, MemoryKV
from pera.core.messages import MessageBook
from pera.core.settings import Settings
from pera.core.store import Store
from pera import hotkey_registry
from pera.hotkey_registry import (ID_CAPTURE, ID_CORNER, ID_FOCUS, MOD_ALT, MOD_CONTROL, MOD_NOREPEAT, HotkeyRegistry,
                                  HotkeySpec, default_hotkeys)


class FakeApi:
    def __init__(self, taken=()):
        self.taken, self.registered, self.calls = set(taken), set(), []

    def register(self, ident, modifiers, vk):
        self.calls.append(("reg", ident, modifiers, vk))
        if ident in self.taken or ident in self.registered:
            return False
        self.registered.add(ident)
        return True

    def unregister(self, ident):
        self.calls.append(("unreg", ident))
        self.registered.discard(ident)
        return True


def spec(name, label, ident, cb=lambda: None):
    return HotkeySpec(name, label, ident, MOD_CONTROL | MOD_ALT, ord(label), cb)


class RegistryTests(unittest.TestCase):
    def test_register_all_returns_name_to_bool(self):
        api = FakeApi(taken={ID_CAPTURE})
        reg = HotkeyRegistry(api)
        for s in (spec("focus", "P", ID_FOCUS), spec("capture", "N", ID_CAPTURE), spec("corner", "K", ID_CORNER)):
            reg.add(s)
        self.assertEqual(reg.register_all(), {"focus": True, "capture": False, "corner": True})
        self.assertEqual(reg.status(), {"P": True, "N": False, "K": True})        # çakışma diğerlerini durdurmaz
        self.assertTrue(reg.any_registered())

    def test_unregister_all_only_releases_what_was_registered(self):
        api = FakeApi(taken={ID_CAPTURE})
        reg = HotkeyRegistry(api)
        reg.add(spec("focus", "P", ID_FOCUS))
        reg.add(spec("capture", "N", ID_CAPTURE))
        reg.register_all()
        reg.unregister_all()
        self.assertEqual([c for c in api.calls if c[0] == "unreg"], [("unreg", ID_FOCUS)])
        self.assertEqual(api.registered, set())
        self.assertFalse(reg.any_registered())
        self.assertEqual(reg.status(), {"P": False, "N": False})

    def test_register_all_twice_does_not_double_register(self):
        api = FakeApi()
        reg = HotkeyRegistry(api)
        reg.add(spec("focus", "P", ID_FOCUS))
        reg.register_all()
        reg.register_all()
        self.assertEqual(len([c for c in api.calls if c[0] == "reg"]), 1)
        self.assertEqual(reg.status(), {"P": True})

    def test_api_exception_is_a_failure_not_a_crash(self):
        class Boom(FakeApi):
            def register(self, *a):
                raise OSError("x")
        reg = HotkeyRegistry(Boom())
        reg.add(spec("focus", "P", ID_FOCUS))
        with mock.patch.object(hotkey_registry.log, "exception"):
            self.assertEqual(reg.register_all(), {"focus": False})

    def test_handle_dispatches_only_registered_ids(self):
        hits = []
        reg = HotkeyRegistry(FakeApi(taken={ID_CAPTURE}))
        reg.add(spec("focus", "P", ID_FOCUS, lambda: hits.append("focus")))
        reg.add(spec("capture", "N", ID_CAPTURE, lambda: hits.append("capture")))
        reg.register_all()
        self.assertTrue(reg.handle(ID_FOCUS))
        self.assertFalse(reg.handle(ID_CAPTURE))          # kayıtlı değil
        self.assertFalse(reg.handle(0x9999))
        self.assertEqual(hits, ["focus"])

    def test_callback_error_is_contained(self):
        def boom():
            raise RuntimeError("x")
        reg = HotkeyRegistry(FakeApi())
        reg.add(spec("focus", "P", ID_FOCUS, boom))
        reg.register_all()
        with mock.patch.object(hotkey_registry.log, "exception"):
            self.assertTrue(reg.handle(ID_FOCUS))

    def test_duplicate_name_or_id_rejected(self):
        reg = HotkeyRegistry(FakeApi())
        reg.add(spec("focus", "P", ID_FOCUS))
        with self.assertRaises(ValueError):
            reg.add(spec("focus", "N", ID_CAPTURE))
        with self.assertRaises(ValueError):
            reg.add(spec("other", "N", ID_FOCUS))

    def test_ids_and_default_set(self):
        self.assertEqual((ID_FOCUS, ID_CAPTURE, ID_CORNER), (0x5045, 0x5046, 0x5047))
        reg = default_hotkeys(lambda: None)
        reg.api = FakeApi()
        reg.register_all()
        self.assertEqual(reg.status(), {"P": True})          # bu sürümde yalnızca Ctrl+Alt+P
        self.assertEqual(reg.api.calls[0], ("reg", 0x5045, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, 0x50))


class WinapiHotkeyTests(unittest.TestCase):
    def test_non_windows_is_false(self):
        with mock.patch.object(winapi, "IS_WINDOWS", False):
            self.assertFalse(winapi.hotkey_register(1, 2, 3))
            self.assertFalse(winapi.hotkey_unregister(1))

    def test_windows_calls_register_and_unregister(self):
        import ctypes
        user32 = mock.Mock()
        user32.RegisterHotKey.return_value = 1
        user32.UnregisterHotKey.return_value = 1
        with mock.patch.object(winapi, "IS_WINDOWS", True), \
                mock.patch.object(ctypes, "windll", mock.Mock(user32=user32), create=True):
            self.assertTrue(winapi.hotkey_register(0x5045, 3, 0x50))
            user32.RegisterHotKey.assert_called_once_with(None, 0x5045, 3, 0x50)
            user32.RegisterHotKey.return_value = 0                      # başka uygulama tutuyor
            self.assertFalse(winapi.hotkey_register(0x5045, 3, 0x50))
            self.assertTrue(winapi.hotkey_unregister(0x5045))
            user32.UnregisterHotKey.assert_called_once_with(None, 0x5045)


class HealthHotkeyTests(unittest.TestCase):
    NOW = dt.datetime(2026, 11, 6, 14, 0)

    class Probe(health.Probe):
        is_windows = True
        frozen = True

        def __init__(self, keys):
            self._keys = keys

        def hotkey_status(self):
            return self._keys

    def row(self, keys):
        settings, _ = Settings.load(None)
        store = Store(":memory:")
        self.addCleanup(store.close)

        class Act:
            def snapshot(self):
                return None
        brain = Brain(settings, store, Act(), messages=MessageBook(None), kv=MemoryKV(), trial=False)
        return {c.name: c for c in health.collect(brain, self.Probe(keys), self.NOW)}["Kısayollar"]

    def test_all_registered_is_ok(self):
        c = self.row({"P": True})
        self.assertEqual(c.status, health.OK)
        self.assertIn("P ✔", c.detail)

    def test_conflict_is_warning_with_cross(self):
        c = self.row({"P": True, "N": False})
        self.assertEqual(c.status, health.WARN)
        self.assertIn("P ✔ · N ✖", c.detail)

    def test_no_hotkeys_is_info(self):
        self.assertEqual(self.row({}).status, health.INFO)


if __name__ == "__main__":
    unittest.main()
