"""Bildirim profilleri (T4.1, K-12): tek seçimle hazır bir ayar seti. Gece kilidi ayarlarına asla dokunmaz.

Profil kaydedilmez; ayarlar bir profille birebir eşleşiyorsa o profil, değilse "özel" sayılır.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

CUSTOM = "custom"


@dataclass(frozen=True)
class Profile:
    key: str
    name: str
    blurb: str
    values: tuple[tuple[str, str, object], ...]        # (bölüm, anahtar, değer)


PROFILES: dict[str, Profile] = {
    "calm": Profile("calm", "Sakin",
                    "Seyrek ve yumuşak: günde en çok 4 hatırlatma, yalnız Pera kartı, yok sayılan mola uyarısı sertleşmez.",
                    (("reminders", "intensity", "low"), ("reminders", "daily_budget", 4),
                     ("notifications", "mode", "card"), ("reminders", "escalation", False))),
    "balanced": Profile("balanced", "Dengeli",
                        "Varsayılan: günde en çok 8 hatırlatma, Windows bildirimi + Pera kartı, yok sayılan mola uyarısı kademeli sertleşir.",
                        (("reminders", "intensity", "normal"), ("reminders", "daily_budget", 8),
                         ("notifications", "mode", "both"), ("reminders", "escalation", True))),
    "strict": Profile("strict", "Sıkı",
                      "Sık ve kararlı: günde en çok 16 hatırlatma, Windows bildirimi + Pera kartı, mola uyarısı yok sayılınca sertleşir.",
                      (("reminders", "intensity", "normal"), ("reminders", "daily_budget", 16),
                       ("notifications", "mode", "both"), ("reminders", "escalation", True))),
}

ORDER = ("calm", "balanced", "strict")

# Profillerin dokunabileceği tek yerler. Uyku, gece, disiplin, gözcü ve korunan ayarlar bu listede yoktur.
TOUCHED = frozenset((s, k) for p in PROFILES.values() for s, k, _v in p.values)


def values_for(key: str) -> tuple[tuple[str, str, object], ...]:
    return PROFILES[key].values


def detect(get: Callable[[str, str], object]) -> str:
    """Ayarlar bir profille birebir eşleşiyorsa anahtarını, yoksa `custom` döndürür. `get(bölüm, anahtar)`."""
    for key in ORDER:
        if all(get(s, k) == v for s, k, v in PROFILES[key].values):
            return key
    return CUSTOM
