"""Yatay yüzeyler ('raylar') ve düşme/konma geometrisi. Saf mantık; Qt gerektirmez.

Koordinatlar fiziksel ekran pikselidir. Pera yalnızca görünür pencerelerin üst
kenarlarını kullanır; başlık, içerik ya da ekran görüntüsü okunmaz.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class Rail:
    left: int
    right: int
    y: int
    source: str = "window"

    @property
    def width(self) -> int:
        return max(0, self.right - self.left)


def subtract_occluded_segments(left: int, right: int, blockers: Iterable[tuple[int, int]]) -> list[tuple[int, int]]:
    segments = [(int(left), int(right))] if right > left else []
    for b_left, b_right in sorted((int(a), int(b)) for a, b in blockers if b > a):
        nxt: list[tuple[int, int]] = []
        for s_left, s_right in segments:
            if b_right <= s_left or b_left >= s_right:
                nxt.append((s_left, s_right))
                continue
            if b_left > s_left:
                nxt.append((s_left, min(b_left, s_right)))
            if b_right < s_right:
                nxt.append((max(b_right, s_left), s_right))
        segments = nxt
        if not segments:
            break
    return [(a, b) for a, b in segments if b > a]


def merge_rails(rails: Iterable[Rail], *, y_tolerance: int = 4, gap: int = 28) -> list[Rail]:
    ordered = sorted((r for r in rails if r.right > r.left), key=lambda r: (r.y, r.left, r.right))
    merged: list[Rail] = []
    for rail in ordered:
        if merged:
            prev = merged[-1]
            if abs(prev.y - rail.y) <= y_tolerance and rail.left <= prev.right + gap:
                total = prev.width + rail.width
                y = round((prev.y * prev.width + rail.y * rail.width) / max(1, total))
                source = prev.source if prev.source == rail.source else "combined"
                merged[-1] = Rail(min(prev.left, rail.left), max(prev.right, rail.right), y, source)
                continue
        merged.append(rail)
    return sorted(merged, key=lambda r: (r.y, r.left))


def choose_adjacent_rail(current: Rail, rails: Iterable[Rail], *, center_x: int, sprite_width: int,
                         max_horizontal: int = 220, max_vertical: int = 190) -> tuple[Rail, int] | None:
    """Ulaşılabilir en yakın komşu yüzeyi belirler (rastgele dolaşma yok)."""
    half = sprite_width // 2
    candidates: list[tuple[float, int, int, Rail, int]] = []
    current_key = (current.left, current.right, current.y)
    for rail in rails:
        if (rail.left, rail.right, rail.y) == current_key or rail.width < sprite_width + 12:
            continue
        dy = abs(rail.y - current.y)
        if dy > max_vertical:
            continue
        overlap = max(0, min(rail.right, current.right) - max(rail.left, current.left))
        if dy <= 10 and overlap >= min(rail.width, current.width) * 0.6:
            continue
        lo, hi = rail.left + half + 4, rail.right - half - 4
        if hi < lo:
            continue
        landing_x = max(lo, min(hi, center_x))
        dx = abs(landing_x - center_x)
        if dx > max_horizontal:
            continue
        score = dy * 1.15 + dx - min(rail.width, 700) * 0.015
        candidates.append((score, rail.y, rail.left, rail, landing_x))
    if not candidates:
        return None
    _, _, _, rail, landing_x = min(candidates, key=lambda row: (row[0], row[1], row[2]))
    return rail, landing_x


def gravity_step(velocity: float, dt: float, *, gravity: float = 1850.0,
                 max_speed: float = 1450.0) -> tuple[float, float]:
    safe_dt = max(0.0, min(0.09, float(dt)))
    new_velocity = min(float(max_speed), max(0.0, float(velocity)) + float(gravity) * safe_dt)
    return new_velocity, new_velocity * safe_dt


def find_landing_rail(rails: Iterable[Rail], *, previous_foot_y: float, next_foot_y: float,
                      center_x: float, sprite_width: int, min_overlap_ratio: float = 0.35) -> Rail | None:
    if next_foot_y < previous_foot_y:
        return None
    half = sprite_width / 2.0
    candidates: list[tuple[float, int, int, Rail]] = []
    for rail in rails:
        if not (previous_foot_y - 2 <= rail.y <= next_foot_y + 2):
            continue
        overlap = max(0.0, min(center_x + half, rail.right) - max(center_x - half, rail.left))
        if overlap < sprite_width * min_overlap_ratio:
            continue
        candidates.append((float(rail.y), rail.left, rail.right, rail))
    if not candidates:
        return None
    return min(candidates, key=lambda row: (row[0], row[1], row[2]))[3]


def find_contact_rail(rails: Iterable[Rail], *, foot_y: float, center_x: float, sprite_width: int,
                      above_tolerance: float = 8.0, below_tolerance: float = 12.0) -> Rail | None:
    half = sprite_width / 2.0
    candidates: list[tuple[float, int, int, Rail]] = []
    for rail in rails:
        gap = rail.y - foot_y
        if gap < -above_tolerance or gap > below_tolerance:
            continue
        overlap = max(0.0, min(center_x + half, rail.right) - max(center_x - half, rail.left))
        if overlap < sprite_width * 0.35:
            continue
        candidates.append((abs(gap), rail.y, rail.left, rail))
    if not candidates:
        return None
    return min(candidates, key=lambda row: (row[0], row[1], row[2]))[3]
