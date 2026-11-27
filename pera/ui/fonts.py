"""Odak Köşesi yazı tipleri. Anton (SIL OFL) pakette gelir; yoksa Windows'un Bahnschrift'i. Çalışma zamanında internetten yüklenmez."""
from __future__ import annotations

from PySide6.QtGui import QFont, QFontDatabase

from ..logs import get_logger
from ..paths import resource_path

log = get_logger("fonts")
ANTON_FILE = "assets/fonts/Anton-Regular.ttf"
DIGIT_FALLBACKS = ("Bahnschrift", "Segoe UI Semibold", "Arial Narrow")
SERIF = ("Georgia", "Cambria", "Times New Roman", "DejaVu Serif")
CJK = ("Malgun Gothic", "Yu Gothic", "Microsoft YaHei", "Noto Sans CJK KR", "Noto Sans CJK JP", "Noto Sans CJK SC")

_anton_family: str | None = None
_loaded = False


def load_fonts() -> str | None:
    """Anton'u yazı tipi veritabanına ekler; ailesini (ya da None) döndürür. Birden çok kez çağrılabilir."""
    global _anton_family, _loaded
    if _loaded:
        return _anton_family
    _loaded = True
    path = resource_path(ANTON_FILE)
    try:
        if path.is_file():
            font_id = QFontDatabase.addApplicationFont(str(path))
            families = QFontDatabase.applicationFontFamilies(font_id) if font_id >= 0 else []
            if families:
                _anton_family = families[0]
            else:
                log.warning("Anton yüklenemedi; yedek yazı tipi kullanılacak")
        else:
            log.warning("Anton dosyası yok (%s); yedek yazı tipi kullanılacak", ANTON_FILE)
    except Exception:
        log.exception("yazı tipi yüklenemedi")
    return _anton_family


def _font(families: tuple[str, ...], px: int, weight=QFont.Weight.Normal, italic: bool = False) -> QFont:
    f = QFont()
    f.setFamilies(list(families))
    f.setPixelSize(px)
    f.setWeight(weight)
    f.setItalic(italic)
    return f


def digit_font(px: int) -> QFont:
    """Süre rakamları: Anton; yoksa Bahnschrift (yedek sırası)."""
    families = ((_anton_family,) if _anton_family else ()) + DIGIT_FALLBACKS
    return _font(families, px)


def serif_font(px: int, italic: bool = True) -> QFont:
    return _font(SERIF, px, italic=italic)


def cjk_font(px: int) -> QFont:
    return _font(CJK + SERIF, px)


def sans_font(px: int, weight=QFont.Weight.Medium) -> QFont:
    return _font(("Segoe UI", "Inter", "DejaVu Sans", "Arial"), px, weight)
