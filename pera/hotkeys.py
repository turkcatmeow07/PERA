"""Windows global kısayol olayları (Qt tarafı). Kayıt mantığı `hotkey_registry.py`'dedir; burada yalnızca
WM_HOTKEY iletisini yakalayıp kayıt listesine yönlendiren yerel olay süzgeci var. Tuş kancası ya da tuş kaydı yok."""
from __future__ import annotations

import ctypes
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter

from .hotkey_registry import WM_HOTKEY, HotkeyRegistry
from .logs import get_logger

log = get_logger("hotkey")


class HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, registry: HotkeyRegistry):
        super().__init__()
        self.registry = registry

    def nativeEventFilter(self, eventType, message):
        if not self.registry.any_registered():
            return False, 0
        try:
            msg = ctypes.cast(int(message), ctypes.POINTER(wintypes.MSG)).contents
            if msg.message == WM_HOTKEY and self.registry.handle(int(msg.wParam)):
                return True, 0
        except Exception:
            log.exception("global kısayol olayı okunamadı")
        return False, 0
