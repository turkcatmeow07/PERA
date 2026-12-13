"""Haftalık kart verisi (T10.4). Saf mantık: kartın gösterdiği sayılar; çizim `ui/cardview.py`'de.

Yalnızca sayılar ve süreler: uygulama adı, görev, gerekçe, amaç metni, sınav adı kartta yoktur. Kart yerelde kaydedilir/kopyalanır; ağ yok.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from .clock import fmt_duration


@dataclass(frozen=True)
class Card:
    title: str                       # "Pera · 03.12 – 09.12"
    rows: tuple[tuple[str, str], ...]  # (etiket, değer) çiftleri
    energy: tuple[int, ...]          # son 7 günün enerjisi (0 = işaret yok)
    focus_days: tuple[int, ...]      # son 7 günün odak dakikası

    @property
    def has_data(self) -> bool:
        return bool(self.rows) or any(self.energy) or any(self.focus_days)


def build(start: dt.date, end: dt.date, *, focus_by_day: list[int], pears: int, clean_nights: int | None, nights: int,
          phone_avg_min: int | None, screen_avg_s: int | None, energy_by_day: list[int], verified_breaks: int,
          unverified_breaks: int, games_s: int | None = None) -> Card:
    rows: list[tuple[str, str]] = []
    total = sum(focus_by_day)
    rows.append(("Odak", f"{pears} oturum · {fmt_duration(total * 60)}"))
    if nights and clean_nights is not None:
        rows.append(("Temiz gece", f"{clean_nights}/{nights}"))
    if screen_avg_s:
        rows.append(("Ekran (günlük ort.)", fmt_duration(screen_avg_s)))
    if phone_avg_min:
        rows.append(("Telefon (günlük ort.)", fmt_duration(phone_avg_min * 60)))
    if verified_breaks or unverified_breaks:
        rows.append(("Mola", f"{verified_breaks} gerçekten alındı"))
    if games_s:
        rows.append(("Oyun", fmt_duration(games_s)))
    return Card(f"Pera · {start:%d.%m} – {end:%d.%m}", tuple(rows), tuple(energy_by_day), tuple(focus_by_day))
