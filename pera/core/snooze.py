"""Hatırlatma susturma kuralları (sıkı disiplin)."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

MIN_REASON_CHARS = 30               # susturma, erteleme, koruma kapatma
EXIT_MIN_REASON_CHARS = 60          # Pera'dan çıkış
PASS_MIN_REASON_CHARS = 100         # haftalık iptal hakkı
GRACE_MIN_REASON_CHARS = 180        # hak bittikten sonra ek süre
MAX_REASON_CHARS = 400              # üst sınır (hepsi için)
PRESET_MINUTES = (15, 30, 60, 120)
MAX_CUSTOM_MINUTES = 8 * 60


def normalize_reason(text: str) -> str:
    return " ".join(str(text).split())


def validate_reason(text: str, *, min_chars: int = MIN_REASON_CHARS,
                    max_chars: int = MAX_REASON_CHARS) -> tuple[bool, str]:
    """Gerekçe için yalnızca alt ve üst karakter sınırı vardır; içeriği kullanıcının vicdanına kalmıştır."""
    clean = normalize_reason(text)
    if len(clean) > max_chars:
        return False, f"En fazla {max_chars} karakter yazabilirsin."
    if min_chars > 0 and len(clean) < min_chars:
        return False, f"En az {min_chars} karakter yaz."
    return True, ""


def validate_custom_minutes(minutes: int) -> tuple[bool, str]:
    if not isinstance(minutes, int) or minutes < 1:
        return False, "Süre en az 1 dakika olmalı."
    if minutes > MAX_CUSTOM_MINUTES:
        return False, f"Süre en fazla {MAX_CUSTOM_MINUTES // 60} saat olabilir."
    return True, ""


def next_wake_after(now: dt.datetime, wake: dt.time) -> dt.datetime:
    """'Bugünlük' susturmanın bitişi: gece yarısı değil, bir sonraki uyanma saati."""
    candidate = dt.datetime.combine(now.date(), wake)
    if candidate <= now:
        candidate += dt.timedelta(days=1)
    return candidate


@dataclass(frozen=True)
class SnoozePlan:
    start: dt.datetime
    until: dt.datetime
    reason: str
    kind: str  # 'minutes' | 'today'


def plan_snooze(now: dt.datetime, *, kind: str, minutes: int | None, wake: dt.time,
                reason: str, min_reason_chars: int = MIN_REASON_CHARS) -> SnoozePlan:
    ok, message = validate_reason(reason, min_chars=min_reason_chars)
    if not ok:
        raise ValueError(message)
    clean = normalize_reason(reason)
    if kind == "today":
        until = next_wake_after(now, wake)
    elif kind == "minutes":
        ok, message = validate_custom_minutes(minutes if isinstance(minutes, int) else 0)
        if not ok:
            raise ValueError(message)
        until = now + dt.timedelta(minutes=int(minutes))
    else:
        raise ValueError("Bilinmeyen susturma türü.")
    return SnoozePlan(start=now, until=until, reason=clean, kind=kind)
