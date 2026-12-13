"""Etki raporu (T10.5). Odak, uyku ve telefon süresi arasındaki ilişkiler için nötr, nedensellik iddiası içermeyen özet.

Yalnızca kullanıcının kendi kayıtlarını (günlük odak dakikası, telefon süresi, gece açık kalma süresi, enerji işareti) karşılaştırır.
Her grupta en az MIN_PER_GROUP gün yoksa karşılaştırma verilmez. Uygulama adı, gerekçe ya da görev metni içermez.
Saf mantık: `days` satırları dışarıdan gelir (her biri bir gün; eksik değer None).
"""
from __future__ import annotations

from dataclasses import dataclass

MIN_PER_GROUP = 3
LATE_OPEN_S = 30 * 60
CLEAN_OPEN_S = 10 * 60
PHONE_HIGH_MIN = 180
PHONE_LOW_MIN = 90
FOCUS_STRONG_MIN = 90


@dataclass(frozen=True)
class DayRow:
    day: str                       # YYYY-MM-DD
    focus_min: int                 # o günün tamamlanan/durdurulan odak dakikası
    phone_min: int | None = None   # kullanıcının girdiği telefon süresi
    open_s: int | None = None      # o günün akşamı başlayan gecede yatış sonrası açık kalma (sn); None = gece kaydı yok
    energy: int | None = None      # o günün enerji işareti 1-5


def _mean(values: list[float]) -> str:
    return f"{sum(values) / len(values):.1f}".replace(".", ",")


def _cmp(a: list[float], b: list[float], text: str) -> str | None:
    if len(a) < MIN_PER_GROUP or len(b) < MIN_PER_GROUP:
        return None
    if not any(a) and not any(b):          # iki grupta da odak kaydı yoksa karşılaştırılacak bir şey yok
        return None
    return text.format(ma=_mean(a), na=len(a), mb=_mean(b), nb=len(b))


def build(rows: list[DayRow]) -> list[str]:
    """Rapor satırları. Önce önceki gün → ertesi gün odak/enerji ilişkileri, sonra aynı gün ilişkisi."""
    by_day = {r.day: r for r in rows}
    ordered = sorted(rows, key=lambda r: r.day)
    nxt: dict[str, DayRow] = {}
    for a, b in zip(ordered, ordered[1:]):
        # yalnızca gerçekten ardışık günler eşleşir (aradaki boşluk eşleşme sayılmaz)
        import datetime as dt
        if dt.date.fromisoformat(b.day) - dt.date.fromisoformat(a.day) == dt.timedelta(days=1):
            nxt[a.day] = b

    focus_after_late, focus_after_clean = [], []        # gece geç açık kaldıysa ertesi günün odağı
    focus_after_phone_hi, focus_after_phone_lo = [], []  # telefon çoksa ertesi günün odağı
    energy_hi_focus, energy_lo_focus = [], []            # aynı gün: enerji ile odak
    for r in ordered:
        n = nxt.get(r.day)
        if n is not None:
            if r.open_s is not None:
                if r.open_s >= LATE_OPEN_S:
                    focus_after_late.append(n.focus_min)
                elif r.open_s < CLEAN_OPEN_S:
                    focus_after_clean.append(n.focus_min)
            if r.phone_min:
                if r.phone_min >= PHONE_HIGH_MIN:
                    focus_after_phone_hi.append(n.focus_min)
                elif r.phone_min <= PHONE_LOW_MIN:
                    focus_after_phone_lo.append(n.focus_min)
        if r.energy:
            (energy_hi_focus if r.energy >= 4 else energy_lo_focus if r.energy <= 2 else []).append(r.focus_min)

    lines = [x for x in (
        _cmp(focus_after_late, focus_after_clean,
             "Ertesi günün odağı (dk): gece geç açık kaldığın günlerden sonra ortalama {ma} ({na} gün); temiz gecelerden sonra {mb} ({nb} gün)."),
        _cmp(focus_after_phone_hi, focus_after_phone_lo,
             "Ertesi günün odağı (dk): telefonda 3 saat ve üzeri kaldığın günlerden sonra ortalama {ma} ({na} gün); 1,5 saat ve altından sonra {mb} ({nb} gün)."),
        _cmp(energy_hi_focus, energy_lo_focus,
             "Aynı günün odağı (dk): enerjini 4-5 işaretlediğin günlerde ortalama {ma} ({na} gün); 1-2 işaretlediğin günlerde {mb} ({nb} gün)."),
    ) if x]
    if not lines:
        have = sum(1 for r in rows if r.focus_min)
        return [f"Henüz yeterli veri yok: her karşılaştırma için her iki grupta en az {MIN_PER_GROUP} gün gerekir (odaklı {have} günün var). "
                "Plan sayfasında enerjini ve telefon süreni işaretlemek raporu doldurur."]
    lines.append("Bunlar bir birlikteliği gösterir; neden-sonuç kanıtlamaz. Az veriyle yorum yaparken dikkatli ol.")
    return lines
