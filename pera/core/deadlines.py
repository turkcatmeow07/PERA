"""Sınav ve teslim geri sayımı (T8.4). Saf mantık; `today` dışarıdan gelir. Ad varsayılan dışa aktarmada ve haftalık özette yok."""
from __future__ import annotations

import datetime as dt
import math

from .clock import fmt_duration


def days_left(due_iso: str, today: dt.date) -> int:
    return (dt.date.fromisoformat(due_iso) - today).days


def daily_share_min(target_min: int, left_days: int) -> int:
    """Günlük pay = hedef süre ÷ kalan gün (yukarı yuvarlanır). Bugün/geçmiş: tamamı bugünün payı."""
    if target_min <= 0:
        return 0
    return math.ceil(target_min / max(1, left_days))


def when_text(left_days: int) -> str:
    if left_days < 0:
        return "tarihi geçti"
    if left_days == 0:
        return "bugün"
    if left_days == 1:
        return "yarın"
    return f"{left_days} gün kaldı"


def line(deadline: dict, today: dt.date) -> str:
    """"Fizik sınavı: 12 gün kaldı · günde yaklaşık 1 sa 30 dk"."""
    left = days_left(deadline["due_day"], today)
    text = f"{deadline['name']}: {when_text(left)}"
    share = daily_share_min(int(deadline.get("target_min") or 0), left)
    if share and left >= 0:
        text += f" · günde yaklaşık {fmt_duration(share * 60)}"
    return text


def split_active(deadlines: list[dict], today: dt.date) -> tuple[list[dict], list[dict]]:
    """(aktif, geçmiş): tarihi bugünden önce olanlar geçmiştir (arşive taşınır)."""
    active = [d for d in deadlines if days_left(d["due_day"], today) >= 0]
    past = [d for d in deadlines if days_left(d["due_day"], today) < 0]
    return sorted(active, key=lambda d: (d["due_day"], d.get("id", 0))), past


def today_share_total(deadlines: list[dict], today: dt.date) -> int:
    """Bugünün toplam payı (dk): aktif geri sayımların günlük paylarının toplamı."""
    total = 0
    for d in deadlines:
        left = days_left(d["due_day"], today)
        if left >= 0:
            total += daily_share_min(int(d.get("target_min") or 0), left)
    return total
