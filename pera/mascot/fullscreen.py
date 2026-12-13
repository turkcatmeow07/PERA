"""Pear ve tam ekran uygulamalar (Tur 12; `context/09_PEAR_DUZENLEME.md` §5, `10_PEAR_YASAM.md` §8): görünürlük kararı,
kenardan bakma (peek), üstte kalma ve tanı raporu. Saf mantık: Qt ve Win32 yok, saat dışarıdan.

Girdiler yalnızca Windows'un bildirim durumu ("busy", "fullscreen", "presentation", ...) ve ön plandaki pencerenin **sınıf adıdır**;
pencere başlığı, belge adı ya da ekran içeriği okunmaz. Oyun ve sunumda Pear her zaman gizli kalır (sakin ilke).
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass

MODES = ("hide", "show", "games_only")
MODE_LABELS = {"hide": "Tam ekranda gizle", "show": "Tam ekran uygulamalarda göster", "games_only": "Yalnızca oyun ve sunumda gizle"}

# Oyun değil, uygulama gibi davranan pencere sınıfları (UWP/WinUI, Chromium/Electron, Firefox, Qt video oynatıcıları, Gezgin ...).
# Bilinmeyen sınıf "oyun benzeri" sayılır ve gizli kalır (temkinli). Liste tanı raporlarıyla genişletilir.
APP_LIKE_CLASSES = frozenset({
    "ApplicationFrameWindow", "Windows.UI.Core.CoreWindow", "WinUIDesktopWin32WindowClass",
    "Chrome_WidgetWin_0", "Chrome_WidgetWin_1", "MozillaWindowClass", "CabinetWClass",
    "Qt5QWindowIcon", "Qt6QWindowIcon", "MediaPlayerClassicW", "mpv", "Notepad", "OpusApp", "PPTFrameClass",
})

PEEK_SHOW_S = 10                  # kenardan bakma: 10 sn görünür ...
PEEK_CYCLE_S = 60                 # ... her dakika bir (sürekli açık kalıp içeriği örtmez)
TOPMOST_REASSERT_S = 5.0          # üstte kalma yenileme aralığı (yalnızca Pear görünürken, odak çalmadan)


def is_app_like(class_name: str | None) -> bool:
    return bool(class_name) and class_name in APP_LIKE_CLASSES


@dataclass(frozen=True)
class Decision:
    visible: bool                 # Pear ekranda mı
    peek: bool                    # kenardan bakan kipte mi (tam ekran uygulama üstünde)
    reason: str                   # tanı raporu için kısa neden kodu


def decide(mode: str, notif: str | None, fg_class: str | None, peek_on: bool = True) -> Decision:
    """Tam ekran durumuna göre Pear görünür mü, kenardan mı bakar?

    - `presentation`: her seçenekte gizli (sunum).
    - `fullscreen` (D3D tam ekran, genelde oyun): `hide` ve `games_only`'de gizli; `show`'da yalnızca uygulama benzeri sınıfta görünür
      (bilinmeyen sınıf oyun sayılır, gizli).
    - `busy` (tam ekran pencereli uygulama ya da sunum ayarı): Pear görünür, ama içeriği örtmesin diye kenardan bakar (peek açıksa).
    - diğer durumlar: normal görünür."""
    if mode not in MODES:
        mode = "hide"
    if notif == "presentation":
        return Decision(False, False, "sunum")
    if notif == "fullscreen":
        if mode == "show" and is_app_like(fg_class):
            return Decision(True, bool(peek_on), "tam_ekran_uygulama_goster")
        if mode == "show":
            return Decision(False, False, "oyun_benzeri_sinif")
        return Decision(False, False, "tam_ekran_gizle" if mode == "hide" else "oyun")
    if notif == "busy":
        return Decision(True, bool(peek_on), "tam_ekran_pencere")
    return Decision(True, False, "normal")


def peek_visible(elapsed_s: float) -> bool:
    """Kenardan bakma döngüsü: her 60 sn'nin ilk 10 sn'sinde görünür."""
    return (max(0.0, elapsed_s) % PEEK_CYCLE_S) < PEEK_SHOW_S


def peek_geometry(edge: str, monitor: tuple[int, int, int, int], size: int) -> tuple[int, int]:
    """Kenardan bakan Pear penceresinin sol-üst konumu (fiziksel px). Çizimler kenara yaslıdır: pencere kenarla aynı hizadadır.

    `monitor`: monitörün TAM dikdörtgeni (görev çubuğu dahil; tam ekran uygulama onu örter)."""
    left, top, right, bottom = monitor
    if edge == "left":
        return left, top + int((bottom - top - size) * 0.6)
    if edge == "right":
        return right - size, top + int((bottom - top - size) * 0.6)
    return left + int((right - left - size) * 0.8), bottom - size       # bottom (varsayılan)


def should_reassert_topmost(keep_on_top: bool, visible: bool, is_topmost: bool | None, notif: str | None,
                            last_t: float, now: float, interval: float = TOPMOST_REASSERT_S) -> bool:
    """Üstte kalmayı yeniden uygula: yalnızca Pear görünürken ve ayar açıkken; pencere üstte değilse ya da tam ekran uygulama varken.

    Her seferinde uygulamak Pera'nın kendi üstte duran pencerelerinin (bildirim kartı, köşe penceresi) önüne geçerdi; bu yüzden
    yalnızca gerektiğinde. Odak çalınmaz (SWP_NOACTIVATE)."""
    if not (keep_on_top and visible) or now - last_t < interval:
        return False
    return is_topmost is False or notif in ("busy", "fullscreen")


@dataclass(frozen=True)
class Observation:
    notif: str
    fg_class: str
    covers_monitor: bool | None
    visible: bool
    peek: bool
    reason: str
    topmost: bool | None
    ts: int


class ObservationLog:
    """Tam ekranla ilgili son gözlemler (en çok 8, (durum, sınıf) çiftine göre tekil): kullanıcı tam ekran uygulamadayken Pear sayfasına
    dönüp raporu kopyalayabilsin diye ön plan o an Pera olmasa da kayıt kalır. Yalnızca sınıf adı saklanır."""

    def __init__(self, limit: int = 8) -> None:
        self.limit = limit
        self._items: OrderedDict[tuple[str, str], Observation] = OrderedDict()

    def add(self, obs: Observation) -> None:
        key = (obs.notif, obs.fg_class)
        self._items.pop(key, None)
        self._items[key] = obs
        while len(self._items) > self.limit:
            self._items.popitem(last=False)

    def items(self) -> list[Observation]:
        return list(reversed(self._items.values()))


def _yn(value: bool | None) -> str:
    return "bilinmiyor" if value is None else ("evet" if value else "hayır")


def format_report(mode: str, peek_on: bool, keep_on_top: bool, current: dict, log: list[Observation], app_version: str = "") -> str:
    """Kopyalanabilir Pear görünürlük raporu (T12.1). Başlık, belge adı ya da içerik yok: yalnızca durum kodları ve pencere SINIF adı."""
    lines = ["Pear görünürlük raporu" + (f" (Pera {app_version})" if app_version else ""),
             f"Seçenek: {MODE_LABELS.get(mode, mode)} · kenardan bakma: {_yn(peek_on)} · üstte kalmayı yenile: {_yn(keep_on_top)}",
             "",
             "Şu an:",
             f"  Bildirim durumu: {current.get('notif') or 'bilinmiyor'}",
             f"  Ön plan pencere sınıfı: {current.get('fg_class') or 'bilinmiyor'} (uygulama benzeri: {_yn(is_app_like(current.get('fg_class')) if current.get('fg_class') else None)})",
             f"  Pear üstte (TOPMOST): {_yn(current.get('topmost'))}",
             f"  Pear görünür: {_yn(current.get('visible'))} ({current.get('reason') or '-'}) · kenardan bakıyor: {_yn(current.get('peek'))}"]
    lines += ["", "Son tam ekran gözlemleri (en yeni üstte):"]
    if not log:
        lines.append("  Henüz yok. Bir uygulamayı tam ekran yapıp birkaç saniye bekle, sonra bu raporu yeniden kopyala.")
    for o in log:
        lines.append(f"  durum={o.notif} sınıf={o.fg_class or '-'} ekranı kaplıyor={_yn(o.covers_monitor)} → "
                     f"Pear görünür={_yn(o.visible)} ({o.reason}) kenardan bakıyor={_yn(o.peek)} üstte={_yn(o.topmost)}")
    return "\n".join(lines)
