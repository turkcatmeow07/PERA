"""Bugünün işleri ve açık işler (T4.4). Saf mantık; veri `store.task_list` satırlarıdır (`done_ts` boşsa açık).

Bugünün yeri `limit` kadardır (3; zor günde 1). Bugün tamamlananlar da yeri doldurur; geri kalan açık işler
"açık işler" listesinde sırada bekler (ilk eklenen önce). Şema değişmez: ayrım yalnızca sıralamadandır.
"""
from __future__ import annotations

from dataclasses import dataclass

TODAY_LIMIT = 3
HARD_DAY_LIMIT = 1
OPEN_MAX = 50                   # en çok bu kadar açık iş tutulur


@dataclass(frozen=True)
class DayPlan:
    today_open: tuple[dict, ...]
    today_done: tuple[dict, ...]
    backlog: tuple[dict, ...]

    @property
    def today_full(self) -> bool:
        return False


def today_limit(hard_day: bool) -> int:
    return HARD_DAY_LIMIT if hard_day else TODAY_LIMIT


def plan_day(tasks: list[dict], limit: int) -> DayPlan:
    """`tasks`: açık işler (eklenme sırasıyla) + bugün tamamlananlar. Bugünün yerleri limitle sınırlıdır."""
    limit = max(0, int(limit))
    open_ = [t for t in tasks if t.get("done_ts") is None]
    done = [t for t in tasks if t.get("done_ts") is not None][:limit]
    slots = max(0, limit - len(done))
    return DayPlan(tuple(open_[:slots]), tuple(done), tuple(open_[slots:]))


def open_count(tasks: list[dict]) -> int:
    return sum(1 for t in tasks if t.get("done_ts") is None)


def can_add(tasks: list[dict]) -> bool:
    return open_count(tasks) < OPEN_MAX


def lands_in_backlog(plan_after: DayPlan, task_id: int) -> bool:
    """Eklenen iş bugünün yerine mi geçti, sırada mı bekliyor?"""
    return any(t.get("id") == task_id for t in plan_after.backlog)


def shown_text(task: dict, hard_day: bool) -> str:
    """Görevin gösterilen metni (T8.1): zor günde "taban" (en kötü günde yapılacak minimum) varsa o, yoksa normal metin."""
    floor = str(task.get("floor_text") or "").strip()
    return floor if hard_day and floor else str(task.get("text", ""))
