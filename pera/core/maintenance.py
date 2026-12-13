"""Bakım: Pera'nın nasıl kurulduğu ve kaldırılabilirliği. Saf mantık; dosya varlığı `exists` ile dışarıdan gelir."""
from __future__ import annotations

import ntpath
from dataclasses import dataclass
from typing import Callable

INSTALLED, PORTABLE, DEV = "installed", "portable", "dev"
UNINSTALLER_NAME = "unins000.exe"          # Inno Setup'ın kaldırıcısı, Pera.exe ile aynı klasöre kurulur


@dataclass(frozen=True)
class InstallInfo:
    kind: str                       # installed | portable | dev
    uninstaller: str | None = None


def uninstaller_path(exe_path: str) -> str:
    """Pera.exe'nin yanındaki kaldırıcının tam yolu (Windows yolu; her işletim sisteminde aynı çalışır)."""
    return ntpath.join(ntpath.dirname(exe_path), UNINSTALLER_NAME)


def install_info(exe_path: str | None, exists: Callable[[str], bool], frozen: bool = True) -> InstallInfo:
    """Paketlenmemiş çalışma `dev`; paketli ve yanında kaldırıcı varsa `installed`; yoksa `portable`."""
    if not frozen or not exe_path or not exe_path.lower().endswith(".exe"):
        return InstallInfo(DEV)
    path = uninstaller_path(exe_path)
    try:
        found = bool(exists(path))
    except OSError:
        found = False
    return InstallInfo(INSTALLED, path) if found else InstallInfo(PORTABLE)


def install_kind(exe_path: str | None, exists: Callable[[str], bool], frozen: bool = True) -> str:
    return install_info(exe_path, exists, frozen).kind


def uninstall_blocked_reason(*, exit_locked: bool, hard_zone: bool) -> str:
    """Kaldırma çıkış demektir (K-05): çıkış kilidinde ve uyku bölgesinde kapalıdır. Boş metin = serbest."""
    if hard_zone or exit_locked:
        return "Uyku saati yaklaşıyor ya da başladı; bu sırada Pera kaldırılamaz."
    return ""


def kind_text(kind: str) -> str:
    return {
        INSTALLED: "Pera kurulum dosyasıyla kurulmuş. Ayarlar > Uygulamalar'da görünür ve oradan ya da buradan kaldırılabilir. Verilerin korunur.",
        PORTABLE: "Bu kopya kurulu değil (taşınabilir). Klasörü silerek kaldırılır; Ayarlar > Uygulamalar'da görünmez.",
        DEV: "Bu, kurulmamış bir geliştirme kopyası; kaldırılacak kayıt yok.",
    }.get(kind, "")


def cleanup_available(kind: str) -> bool:
    """Temizleme (T13.5) kurulmamış (taşınabilir) kopya içindir; kurulu kopya normal kaldırıcıyı kullanır, geliştirme kopyasında kayıt yoktur."""
    return kind == PORTABLE


CLEANUP_TEXT = ("Klasörü silmeden önce \"Pera'yı temizle\"yi kullan: Windows ile başlama kaydını ve gözcü görevini siler, "
                "yoksa klasör silinince bu kayıtlar yetim kalır. Çıkış sayılır: gerekçe ister, bekleme vardır ve kayda geçer. "
                "Verilerin silinmez.")
