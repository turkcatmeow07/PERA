"""Tarayıcı site türü sayacı (Tur 14, K-45). Saf mantık; saat dışarıdan gelir.

Pera adres görmez: tarayıcı eklentisi türü kendi içinde hesaplar ve yalnızca bir tür etiketi gönderir.
Burada etiket doğrulanır ve süre toplanır. `adult` (kullanıcının kendi listesi) ayrı tutulur: kalıcı
yazımı şifrelidir (core dışında) ve dışa aktarmaya/haftalık özete/arkadaş kartına girmez.
"""
from __future__ import annotations

import json

CATS = ("video", "social", "game", "other")      # normal türler (`web:<gün>` kaydında)
ADULT = "adult"
ALL_CATS = CATS + (ADULT,)
LABELS = {"video": "video", "social": "sosyal medya", "game": "oyun", "other": "diğer"}
MAX_GAP_S = 60                                  # iki sinyal arası bundan uzunsa yalnızca bu kadar sayılır
DAY_CAP_S = 24 * 3600
KEEP_DAYS = 60


EVENTS = ("redirect", "proceed")                # +18 araya giren sayfa: yönlendirildi / bekleyip yine de girdi (yalnızca sayı)


def valid_event(value) -> str | None:
    return value if isinstance(value, str) and value in EVENTS else None


def valid_cat(value) -> str | None:
    """Etiket geçerliyse döndürür, değilse None (kesin eşleşme; başka hiçbir alan okunmaz)."""
    return value if isinstance(value, str) and value in ALL_CATS else None


class WebUsage:
    """Gün başına tür saniyeleri. `add` iki sinyal arasındaki süreyi (en çok MAX_GAP_S) son sinyalin türüne yazar."""

    def __init__(self) -> None:
        self.day: str | None = None
        self.secs: dict[str, int] = {c: 0 for c in ALL_CATS}
        self._last_ts: int | None = None

    def load(self, day: str, normal: dict | None, adult_s: int = 0) -> None:
        self.day = day
        self.secs = {c: 0 for c in ALL_CATS}
        for c in CATS:
            v = (normal or {}).get(c, 0)
            self.secs[c] = v if isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= DAY_CAP_S else 0
        self.secs[ADULT] = adult_s if isinstance(adult_s, int) and 0 <= adult_s <= DAY_CAP_S else 0

    def add(self, cat: str, now_ts: int, day: str) -> bool:
        """Sinyali işler; gün değiştiyse False döner (çağıran önce kaydedip `load` ile yeni güne geçer)."""
        if valid_cat(cat) is None:
            return True
        if self.day != day:
            return False
        gap = 0 if self._last_ts is None else max(0, min(MAX_GAP_S, int(now_ts) - self._last_ts))
        self._last_ts = int(now_ts)
        self.secs[cat] = min(DAY_CAP_S, self.secs[cat] + gap)
        return True

    def normal_json(self) -> str:
        return json.dumps({c: self.secs[c] for c in CATS})

    def adult_seconds(self) -> int:
        return self.secs[ADULT]


def adult_events_text(redirected: int, proceeded: int) -> str:
    """'Araya giren sayfa 3 kez açıldı, 1 kez bekleyip girdin' (suçlamayan, sayı dışında bilgi yok)."""
    if not redirected and not proceeded:
        return ""
    parts = []
    if redirected:
        parts.append(f"araya giren sayfa {redirected} kez açıldı")
    if proceeded:
        parts.append(f"{proceeded} kez bekleyip girdin")
    return ", ".join(parts)


def summary_text(secs: dict[str, int], include_adult: bool = False) -> str:
    """Kullanıcıya gösterilen tek satır ('video 40 dk, sosyal medya 12 dk'); +18 yalnızca `include_adult` ile."""
    parts = []
    for c in CATS:
        m = int(secs.get(c, 0)) // 60
        if m:
            parts.append(f"{LABELS[c]} {m} dk")
    if include_adult:
        m = int(secs.get(ADULT, 0)) // 60
        if m:
            parts.append(f"kendi listendeki siteler {m} dk")
    return ", ".join(parts)


def prune_days(days: list[str], today: str) -> list[str]:
    """`YYYY-MM-DD` günlerinden en yeni KEEP_DAYS'ten eski olanları döndürür (silinecekler)."""
    ordered = sorted(d for d in days if d <= today)
    return ordered[:-KEEP_DAYS] if len(ordered) > KEEP_DAYS else []
