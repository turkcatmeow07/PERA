"""Global kısayol kayıt listesi. Qt'siz ve Windows'tan bağımsız sınanır: gerçek çağrılar `api` üzerinden gelir.

Yalnızca `RegisterHotKey` kullanılır (tuş kancası, tuş okuma yok). Çakışma kayıt başarısızlığı olarak görünür;
Pera çalışmaya devam eder, Sağlık kontrolü sayfası hangi kısayolun kaydedilemediğini gösterir.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .logs import get_logger

log = get_logger("hotkey")

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312

# Kimlikler sabittir. Odak başlat/durdur kimliği 4.1.0'dan beri 0x5045; yeniler sırayla artar.
ID_FOCUS = 0x5045        # Ctrl+Alt+P — odak başlat/durdur
ID_CAPTURE = 0x5046      # Ctrl+Alt+N — aklıma takılanı yaz (Tur 7)
ID_CORNER = 0x5047       # Ctrl+Alt+K — Odak Köşesi göster/gizle (Tur 7)
VK_P, VK_N, VK_K = 0x50, 0x4E, 0x4B


@dataclass(frozen=True)
class HotkeySpec:
    name: str                       # dahili ad: "focus", ...
    label: str                      # Sağlık sayfasında görünen tuş: "P" (hep Ctrl+Alt+<tuş>)
    ident: int
    modifiers: int
    vk: int
    callback: Callable[[], None]


class WinHotkeyApi:
    """Gerçek kayıt çağrıları (winapi üzerinden; Windows dışında False döner)."""

    def register(self, ident: int, modifiers: int, vk: int) -> bool:
        from .activity import winapi
        return winapi.hotkey_register(ident, modifiers, vk)

    def unregister(self, ident: int) -> bool:
        from .activity import winapi
        return winapi.hotkey_unregister(ident)


class HotkeyRegistry:
    def __init__(self, api=None):
        self.api = api or WinHotkeyApi()
        self._specs: list[HotkeySpec] = []
        self._ok: dict[str, bool] = {}

    def add(self, spec: HotkeySpec) -> None:
        if any(s.name == spec.name or s.ident == spec.ident for s in self._specs):
            raise ValueError(f"kısayol adı ya da kimliği zaten kayıtlı: {spec.name}")
        self._specs.append(spec)

    def register_all(self) -> dict[str, bool]:
        """Hepsini kaydetmeyi dener; ad -> başarılı mı sözlüğü döner. Bir kısayolun hatası diğerlerini durdurmaz."""
        for spec in self._specs:
            if self._ok.get(spec.name):
                continue
            try:
                self._ok[spec.name] = bool(self.api.register(spec.ident, spec.modifiers, spec.vk))
            except Exception:
                log.exception("global kısayol kaydı hata verdi")
                self._ok[spec.name] = False
            if not self._ok[spec.name]:
                log.info("Ctrl+Alt+%s kaydedilemedi; başka bir uygulama kullanıyor olabilir", spec.label)
        return dict(self._ok)

    def unregister_all(self) -> None:
        for spec in self._specs:
            if self._ok.get(spec.name):
                try:
                    self.api.unregister(spec.ident)
                except Exception:
                    log.exception("global kısayol kaldırılamadı")
            self._ok[spec.name] = False

    def any_registered(self) -> bool:
        return any(self._ok.values())

    def status(self) -> dict[str, bool]:
        """Sağlık kontrolü için: tuş etiketi -> kayıtlı mı. Henüz denenmemiş kısayol False sayılır."""
        return {spec.label: bool(self._ok.get(spec.name)) for spec in self._specs}

    def handle(self, ident: int) -> bool:
        """WM_HOTKEY kimliğini ilgili geri çağrıya yönlendirir. Tanıdık kimlikse True döner."""
        for spec in self._specs:
            if spec.ident == ident and self._ok.get(spec.name):
                try:
                    spec.callback()
                except Exception:
                    log.exception("global kısayol işlemi hata verdi")
                return True
        return False


def default_hotkeys(on_focus: Callable[[], None], on_capture: Callable[[], None] | None = None,
                    on_corner: Callable[[], None] | None = None) -> HotkeyRegistry:
    """Ctrl+Alt+P odak başlat/durdur; N aklıma takılanı yaz (yakala kutusu); K Odak Köşesi'ni göster/gizle (Tur 11)."""
    reg = HotkeyRegistry()
    reg.add(HotkeySpec("focus", "P", ID_FOCUS, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_P, on_focus))
    if on_capture is not None:
        reg.add(HotkeySpec("capture", "N", ID_CAPTURE, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_N, on_capture))
    if on_corner is not None:
        reg.add(HotkeySpec("corner", "K", ID_CORNER, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_K, on_corner))
    return reg
