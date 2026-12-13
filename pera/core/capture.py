"""Yakala kutusu mantığı (T11.3): aklıma takılan ya da tek odak yazımı. Saf mantık; pencere `ui/capture.py`'dedir.

Metin yalnızca kullanıcının yazdığıdır; pencere başlığı/içeriği okunmaz. Aklıma takılan ≤ 90 karakter (`store.PARKED_TEXT_MAX`),
tek odak (oturum amacı) ≤ 80 karakter.
"""
from __future__ import annotations

MODES = ("park", "purpose")
MODE_NAMES = {"park": "Aklıma takılan", "purpose": "Tek odak"}
PURPOSE_MAX = 80
PARK_MAX = 90


def clean(text: str, mode: str) -> str:
    limit = PURPOSE_MAX if mode == "purpose" else PARK_MAX
    return " ".join(str(text or "").split())[:limit]


def can_save(text: str, mode: str, focus_running: bool) -> tuple[bool, str]:
    """(kaydedilebilir mi, değilse nedeni). Tek odak yalnızca süren bir odak varken yazılır."""
    if mode not in MODES:
        return False, "Bilinmeyen tür."
    if not clean(text, mode):
        return False, "Önce bir şey yaz."
    if mode == "purpose" and not focus_running:
        return False, "Tek odak, odak sürerken yazılır. Odağı başlatınca tekrar dene."
    return True, ""


def ack(mode: str) -> str:
    return "Not aldım. Odağına dön." if mode == "park" else "Tek odak güncellendi."
