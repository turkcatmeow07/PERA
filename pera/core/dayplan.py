"""Günün odak planı ve gerçek (T8.3). Saf mantık. Dil nötrdür: "planın %80'i"; başarı/başarısızlık, seri, ceza yok."""
from __future__ import annotations

from .clock import fmt_duration


def percent(plan_min: int, actual_min: int) -> int | None:
    if not plan_min or plan_min <= 0:
        return None
    return round(max(0, actual_min) * 100 / plan_min)


def today_line(plan_min: int | None, actual_min: int) -> str:
    """Odak sayfası/Günlük satırı: "Plan: 2 sa · şimdiye kadar: 45 dk (planın %38'i)"."""
    actual = fmt_duration(actual_min * 60) if actual_min > 0 else "henüz yok"
    if not plan_min:
        return f"Bugün şimdiye kadar odak: {actual}"
    return f"Plan: {fmt_duration(plan_min * 60)} · şimdiye kadar: {actual} (planın %{percent(plan_min, actual_min)}'i)"


def weekly_line(pairs: list[tuple[int, int]]) -> str | None:
    """`pairs`: planı olan günlerin (plan_dk, gerçek_dk) çiftleri. Ortalama gerçek/plan oranı; plan yoksa satır yok."""
    ratios = [percent(p, a) for p, a in pairs if p and p > 0]
    ratios = [r for r in ratios if r is not None]
    if not ratios:
        return None
    return f"Odak planı: planlı {len(ratios)} günde gerçek ortalama planın %{round(sum(ratios) / len(ratios))}'i"
