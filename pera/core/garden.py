"""Pera bahçesi: tamamlanan odak oturumları armut olarak görünür.

Hiçbir şey azalmaz ya da çürümez; yarım bırakılan oturum yalnızca sayılmaz.
"""
from __future__ import annotations

import datetime as dt

from .clock import day_bounds
from .store import Store

MIN_COUNTED_S = 10 * 60
FOCUS_KINDS = ("focus", "focus_part")      # focus_part: bölünmüş oturumun son bloktan önceki blokları (yalnızca dakikaya girer, armut vermez)


def pears_for_day(store: Store, day: dt.date) -> int:
    lo, hi = day_bounds(day)
    return sum(1 for r in store.focus_rows(lo, hi)
               if r["kind"] == "focus" and r["status"] == "completed" and (r["actual_s"] or 0) >= MIN_COUNTED_S)


def week_pears(store: Store, last_day: dt.date, days: int = 7) -> list[tuple[dt.date, int]]:
    return [(d, pears_for_day(store, d)) for d in (last_day - dt.timedelta(days=i) for i in range(days - 1, -1, -1))]


def focus_minutes_for_day(store: Store, day: dt.date) -> int:
    lo, hi = day_bounds(day)
    return sum((r["actual_s"] or 0) for r in store.focus_rows(lo, hi)
               if r["kind"] in FOCUS_KINDS and r["status"] in ("completed", "stopped")) // 60
