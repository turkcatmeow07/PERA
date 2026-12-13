"""Gün tipine göre plan (T10.1). Saf mantık: `now` ve tarih dışarıdan gelir; Qt ve veri tabanı yok.

Üç gün tipi: hafta içi, hafta sonu, "bugün özel" (yalnızca o güne özel işaret). Her tipin dört değeri vardır:
günün odak planı (dk), varsayılan odak süresi (dk), mola süresi (dk; 0 = otomatik) ve ekran bütçesi (dk; 0 = Ayarlar'daki bütçe).
Değer 0 ise o alan için gün tipi hiçbir şeyi değiştirmez. Gece kilidi, uyku saatleri ve çıkış kapısı bu modülün dışındadır.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

KINDS = ("weekday", "weekend", "special")
KIND_NAMES = {"weekday": "Hafta içi", "weekend": "Hafta sonu", "special": "Bugün özel"}
FIELDS = ("plan_min", "focus_min", "break_min", "screen_min")
LIMITS = {"plan_min": (0, 1440), "focus_min": (0, 240), "break_min": (0, 60), "screen_min": (0, 1440)}


@dataclass(frozen=True)
class DayProfile:
    kind: str = "weekday"
    plan_min: int = 0        # günün odak planı; 0 = tür planı yok
    focus_min: int = 0       # varsayılan odak süresi; 0 = Ayarlar'daki
    break_min: int = 0       # mola süresi; 0 = otomatik (K-03)
    screen_min: int = 0      # ekran bütçesi; 0 = Ayarlar'daki

    @property
    def name(self) -> str:
        return KIND_NAMES[self.kind]


def kind_of(day: dt.date, special: bool = False) -> str:
    """Özel işaret varsa `special`; yoksa cumartesi/pazar `weekend`, diğerleri `weekday`."""
    if special:
        return "special"
    return "weekend" if day.weekday() >= 5 else "weekday"


def profile_for(cfg: dict, day: dt.date, special: bool = False) -> DayProfile | None:
    """`cfg`: `daytype` ayar bölümü. Kapalıysa None (hiçbir değer değişmez)."""
    if not cfg or not cfg.get("enabled"):
        return None
    kind = kind_of(day, special)
    values = {f: int(cfg.get(f"{kind}_{f}", 0) or 0) for f in FIELDS}
    return DayProfile(kind, **values)


def clamp(field: str, value: int) -> int:
    lo, hi = LIMITS[field]
    return max(lo, min(hi, int(value)))


def apply_focus_cfg(focus_cfg: dict, profile: DayProfile | None) -> dict:
    """Odak ayarlarının gün tipine göre kopyası: yalnızca `focus_min` ve `break_manual_min` değişir; `lo/hi` sınırı yine geçerlidir."""
    out = dict(focus_cfg)
    if profile is None:
        return out
    if profile.focus_min > 0:
        out["focus_min"] = max(5, min(180, profile.focus_min))
    if profile.break_min > 0:
        out["break_manual_min"] = profile.break_min
    return out


def screen_limit_min(base_min: int, profile: DayProfile | None) -> int:
    return profile.screen_min if profile and profile.screen_min > 0 else base_min


def plan_min(stored: int | None, profile: DayProfile | None) -> int:
    """Günün plan dakikası: kullanıcı o gün yazdıysa o, yoksa gün tipinin planı, yoksa 0."""
    if stored:
        return int(stored)
    return profile.plan_min if profile else 0


def summary_line(profile: DayProfile | None) -> str:
    if profile is None:
        return "Gün tipi kapalı."
    parts = []
    if profile.plan_min:
        parts.append(f"odak planı {profile.plan_min} dk")
    if profile.focus_min:
        parts.append(f"odak süresi {profile.focus_min} dk")
    if profile.break_min:
        parts.append(f"mola {profile.break_min} dk")
    if profile.screen_min:
        parts.append(f"ekran bütçesi {profile.screen_min // 60} sa {profile.screen_min % 60} dk")
    return f"{profile.name}: " + (", ".join(parts) if parts else "özel bir değer yok, Ayarlar'daki değerler geçerli.")
