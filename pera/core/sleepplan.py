"""Uyku planı: yatma, uyanma ve kapanış saatleri.

Kurallar
- Mavi ışık, yatmadan en az 30 dakika önce bırakılır; önerilen kapanış
  'yatma saati - 30 dk'dır.
- Kapanış, uyanma saatinden en fazla 6 saat öncesine ertelenebilir
  (uyanış 05:00 ise en geç 23:00). Plan bu sınırın dışına taşamaz.
- Bir 'gece' akşam başladığı tarihe (anchor) bağlıdır. Yatma saati gece
  yarısından sonraysa gece bir sonraki takvim gününe taşar.
"""
from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass

BLUE_LIGHT_GAP_MIN = 30
MIN_SLEEP_H = 6.0
STANDARD_POSTPONES = (15, 30, 60, 90, 120)


@dataclass(frozen=True)
class Night:
    anchor: dt.date
    bedtime: dt.datetime
    wake: dt.datetime
    default_shutdown: dt.datetime
    latest_shutdown: dt.datetime

    @property
    def shutdown(self) -> dt.datetime:
        return min(self.default_shutdown, self.latest_shutdown)

    @property
    def clamped(self) -> bool:
        """Önerilen kapanış, 6 saat kuralı yüzünden öne alındı mı?"""
        return self.latest_shutdown < self.default_shutdown

    @property
    def sleep_minutes(self) -> int:
        return int((self.wake - self.bedtime).total_seconds() // 60)


def build_night(anchor: dt.date, bedtime: dt.time, wake: dt.time, *,
                gap_min: int = BLUE_LIGHT_GAP_MIN, min_sleep_h: float = MIN_SLEEP_H) -> Night:
    noon = dt.datetime.combine(anchor, dt.time(12, 0))
    bed = dt.datetime.combine(anchor, bedtime)
    if bed < noon:
        bed += dt.timedelta(days=1)
    wake_dt = dt.datetime.combine(bed.date(), wake)
    if wake_dt <= bed:
        wake_dt += dt.timedelta(days=1)
    return Night(
        anchor=anchor,
        bedtime=bed,
        wake=wake_dt,
        default_shutdown=bed - dt.timedelta(minutes=gap_min),
        latest_shutdown=wake_dt - dt.timedelta(hours=min_sleep_h),
    )


def find_night(now: dt.datetime, bedtime: dt.time, wake: dt.time, weekdays: set[int], *,
               lead_min: int = 60, gap_min: int = BLUE_LIGHT_GAP_MIN,
               min_sleep_h: float = MIN_SLEEP_H) -> tuple[Night, str]:
    """'now' anına göre geçerli ya da bir sonraki geceyi döndürür.

    Durum 'active' ise hatırlatma penceresi (kapanıştan lead_min önce) başlamıştır
    ve uyanış saati henüz gelmemiştir; aksi halde 'upcoming'.
    """
    start_day = now.date() - dt.timedelta(days=1)
    for offset in range(0, 10):
        anchor = start_day + dt.timedelta(days=offset)
        if weekdays and anchor.weekday() not in weekdays:
            continue
        night = build_night(anchor, bedtime, wake, gap_min=gap_min, min_sleep_h=min_sleep_h)
        if now < night.wake:
            window_start = night.shutdown - dt.timedelta(minutes=lead_min)
            return night, ("active" if now >= window_start else "upcoming")
    # Hiç gün seçili değilse bile çökme; bugünün gecesini döndür.
    night = build_night(now.date(), bedtime, wake, gap_min=gap_min, min_sleep_h=min_sleep_h)
    return night, "upcoming"


ZONE_MAX_BEFORE_BED_H = 3


def zone_valid(night: "Night") -> bool:
    """Zorunlu kapanış bölgesi yalnızca anlamlı planlarda uygulanır (yatmadan çok önce başlamaz)."""
    return night.bedtime - night.latest_shutdown <= dt.timedelta(hours=ZONE_MAX_BEFORE_BED_H)


def sleep_warnings(bedtime: dt.time, wake: dt.time, *, gap_min: int = BLUE_LIGHT_GAP_MIN,
                   min_sleep_h: float = MIN_SLEEP_H) -> list[str]:
    """Kullanıcıya gösterilecek kısa, suçlamayan uyarılar."""
    if bedtime == wake:
        return ["Yatma ve uyanma saati aynı olamaz."]
    night = build_night(dt.date(2026, 1, 5), bedtime, wake, gap_min=gap_min, min_sleep_h=min_sleep_h)
    notes: list[str] = []
    if night.clamped:
        notes.append(
            f"Uyku süren {min_sleep_h:g} saatin altına inmesin diye kapanış "
            f"{night.latest_shutdown:%H:%M} ile sınırlandı.")
    hours, minutes = divmod(night.sleep_minutes, 60)
    if night.sleep_minutes < min_sleep_h * 60:
        notes.append(f"Bu planla yaklaşık {hours} sa {minutes:02d} dk uyuyabilirsin.")
    return notes


@dataclass(frozen=True)
class PostponeOption:
    label: str
    until: dt.datetime


def postpone_options(now: dt.datetime, night: Night) -> list[PostponeOption]:
    """Kapanışı ertelemek için sunulacak seçenekler; en geç saati asla aşmaz."""
    latest = night.latest_shutdown
    if now >= latest:
        return []
    options: list[PostponeOption] = []
    for minutes in STANDARD_POSTPONES:
        until = (now + dt.timedelta(minutes=minutes)).replace(second=0, microsecond=0)
        if until <= latest:
            options.append(PostponeOption(f"{minutes} dk", until))
    remaining = math.floor((latest - now).total_seconds() / 60)
    if remaining >= 5 and (not options or options[-1].until < latest):
        options.append(PostponeOption(f"En geç {latest:%H:%M}", latest))
    return options
