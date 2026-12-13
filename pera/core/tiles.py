"""Gün dokusu takvimi (T10.6). Saf mantık: her gün bir hücre; rengi kullanıcının işaretlediği enerji ya da zor gün.

Seri, puan, ceza yok: işaretsiz gün gri, tabloyu bozmaz. Enerji 1–5 (kullanıcı beyanı); zor gün ayrı bir hücre türüdür.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

ENERGY_NAMES = {1: "çok düşük", 2: "düşük", 3: "orta", 4: "iyi", 5: "çok iyi"}


@dataclass(frozen=True)
class Cell:
    day: dt.date
    kind: str            # "energy" | "hard" | "empty" | "future" | "pad"
    energy: int = 0      # kind == "energy" ise 1–5

    @property
    def tip(self) -> str:
        if self.kind == "pad":
            return ""
        base = self.day.strftime("%d.%m.%Y")
        if self.kind == "energy":
            return f"{base}: enerji {ENERGY_NAMES[self.energy]} ({self.energy}/5)"
        if self.kind == "hard":
            return f"{base}: zor gündü"
        if self.kind == "future":
            return base
        return f"{base}: işaret yok"


def cell_for(day: dt.date, today: dt.date, energy: int | None, hard: bool) -> Cell:
    if day > today:
        return Cell(day, "future")
    if energy and 1 <= energy <= 5:
        return Cell(day, "energy", int(energy))
    if hard:
        return Cell(day, "hard")
    return Cell(day, "empty")


def month_grid(year: int, month: int, today: dt.date, energy_by_day: dict[str, int], hard_days: set[str]) -> list[list[Cell]]:
    """Haftalar (Pzt..Paz) listesi; ay dışı günler `pad`. Enerji ve zor gün ikisi de varsa enerji gösterilir (zor gün ayrıca ipucunda)."""
    first = dt.date(year, month, 1)
    nxt = dt.date(year + (month == 12), month % 12 + 1, 1)
    days = (nxt - first).days
    cells: list[Cell] = [Cell(first - dt.timedelta(days=first.weekday() - i), "pad") for i in range(first.weekday())]
    for i in range(days):
        d = first + dt.timedelta(days=i)
        cells.append(cell_for(d, today, energy_by_day.get(d.isoformat()), d.isoformat() in hard_days))
    while len(cells) % 7:
        cells.append(Cell(nxt + dt.timedelta(days=len(cells) % 7), "pad"))
    return [cells[i:i + 7] for i in range(0, len(cells), 7)]


def month_summary(weeks: list[list[Cell]]) -> str:
    real = [c for w in weeks for c in w if c.kind in ("energy", "hard", "empty")]
    marked = [c for c in real if c.kind in ("energy", "hard")]
    if not marked:
        return "Bu ay henüz işaret yok. Plan sayfasında enerjini işaretleyebilirsin."
    energies = [c.energy for c in marked if c.kind == "energy"]
    hard = sum(1 for c in marked if c.kind == "hard")
    parts = [f"{len(marked)} gün işaretli"]
    if energies:
        parts.append(f"ortalama enerji {sum(energies) / len(energies):.1f}".replace(".", ",") + "/5")
    if hard:
        parts.append(f"{hard} zor gün")
    return "; ".join(parts) + ". İşaretsiz günler eksik değil, yalnızca boş."


def shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    idx = year * 12 + (month - 1) + delta
    return idx // 12, idx % 12 + 1
