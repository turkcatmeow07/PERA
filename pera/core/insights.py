"""Bağlantı raporu: uyku/gece alışkanlıkların ile sabah uyanma hissin arasındaki ilişkiler.

Yalnızca kendi kayıtlarını (sabah check-in'i, gece açık kalma süresi, tahmini uyku aralığı) karşılaştırır.
Bağlantı gösterir, neden-sonuç kanıtlamaz; yeterli veri yoksa bunu açıkça söyler.
"""
from __future__ import annotations

import datetime as dt

MIN_PER_GROUP = 3
LATE_OPEN_S = 30 * 60          # yatma saatinden sonra 30+ dk açık kalan gece = "geç gece"
CLEAN_OPEN_S = 10 * 60         # 10 dk'dan az = "temiz gece"
SHORT_SLEEP_S = int(6.5 * 3600)
LONG_SLEEP_S = 7 * 3600
PHONE_HIGH_MIN = 180
PHONE_LOW_MIN = 90


def _mean(values: list[int]) -> str:
    return f"{sum(values) / len(values):.1f}".replace(".", ",")


def _compare(low: list[int], high: list[int], low_name: str, high_name: str) -> str | None:
    if len(low) < MIN_PER_GROUP or len(high) < MIN_PER_GROUP:
        return None
    return (f"Uyanma puanın (1 zor – 3 iyi) {low_name}: ortalama {_mean(low)} ({len(low)} sabah); "
            f"{high_name}: {_mean(high)} ({len(high)} sabah).")


def build_insights(brain, now: dt.datetime, days: int = 30) -> list[str]:
    start = (now.date() - dt.timedelta(days=days + 1)).isoformat()
    every = brain.store.daily_checkins(start, now.date().isoformat())
    by_day = {c["day"]: c for c in every}
    checkins = [c for c in every if c.get("wake_quality")]
    rests = [r for r in (brain.store.get_json("rests", []) or []) if isinstance(r, list) and len(r) == 2]
    late, clean, short, long_, phone_hi, phone_lo = [], [], [], [], [], []
    for c in checkins:
        day = dt.date.fromisoformat(c["day"])
        anchor = day - dt.timedelta(days=1)
        state = brain.store.night_get(anchor.isoformat())
        if state:
            open_s = int(state.get("open_s", 0) or 0)
            if open_s >= LATE_OPEN_S:
                late.append(int(c["wake_quality"]))
            elif open_s < CLEAN_OPEN_S and state.get("fired"):
                clean.append(int(c["wake_quality"]))
        prev_phone = (by_day.get(anchor.isoformat()) or {}).get("phone_min")
        if prev_phone:
            if prev_phone >= PHONE_HIGH_MIN:
                phone_hi.append(int(c["wake_quality"]))
            elif prev_phone <= PHONE_LOW_MIN:
                phone_lo.append(int(c["wake_quality"]))
        night = brain.night_for_anchor(anchor)
        window = brain.night_window(night, rests) if night else None
        if window is not None:
            if window < SHORT_SLEEP_S:
                short.append(int(c["wake_quality"]))
            elif window >= LONG_SLEEP_S:
                long_.append(int(c["wake_quality"]))
    lines = [x for x in (
        _compare(late, clean, "geç kaldığın gecelerden sonra", "temiz gecelerden sonra"),
        _compare(short, long_, "tahmini uykun 6,5 saatten kısaysa", "7 saat ve üzeriyse"),
        _compare(phone_hi, phone_lo, "bir önceki gün telefonda 3 saat ve üzeri kaldıysan", "1,5 saat ve altındaysa"),
    ) if x]
    if not lines:
        lines.append(f"Henüz yeterli veri yok: karşılaştırma için her iki grupta en az {MIN_PER_GROUP} sabah gerekir "
                     f"(şu an {len(checkins)} uyanma kaydın var). Sabahları Günlük sayfasında uyanma hissini işaretle.")
    else:
        lines.append("Bunlar bir bağlantıyı gösterir; neden-sonuç kanıtlamaz. Az veriyle yorum yaparken dikkatli ol.")
    return lines
