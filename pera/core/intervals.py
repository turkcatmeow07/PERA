"""Yarı açık [başlangıç, bitiş) zaman aralıkları üzerinde küme işlemleri.

Tüm değerler epoch saniyesidir. Sınır anında aralıklar çakışmaz: [0, 10) ile
[10, 20) bitişiktir ama kesişmez.
"""
from __future__ import annotations

from typing import Iterable, Sequence

Interval = tuple[int, int]


def normalize(intervals: Iterable[Sequence[int]]) -> list[Interval]:
    """Sıralar, boş/ters aralıkları atar, çakışan ve bitişik olanları birleştirir."""
    items = sorted((int(a), int(b)) for a, b, *_ in intervals if int(b) > int(a))
    merged: list[Interval] = []
    for start, end in items:
        if merged and start <= merged[-1][1]:
            if end > merged[-1][1]:
                merged[-1] = (merged[-1][0], end)
        else:
            merged.append((start, end))
    return merged


def intersect(a: Iterable[Sequence[int]], b: Iterable[Sequence[int]]) -> list[Interval]:
    left, right = normalize(a), normalize(b)
    out: list[Interval] = []
    i = j = 0
    while i < len(left) and j < len(right):
        start = max(left[i][0], right[j][0])
        end = min(left[i][1], right[j][1])
        if end > start:
            out.append((start, end))
        if left[i][1] < right[j][1]:
            i += 1
        else:
            j += 1
    return out


def subtract(a: Iterable[Sequence[int]], b: Iterable[Sequence[int]]) -> list[Interval]:
    cover = normalize(b)
    out: list[Interval] = []
    for start, end in normalize(a):
        cursor = start
        for c_start, c_end in cover:
            if c_end <= cursor:
                continue
            if c_start >= end:
                break
            if c_start > cursor:
                out.append((cursor, c_start))
            cursor = max(cursor, c_end)
            if cursor >= end:
                break
        if cursor < end:
            out.append((cursor, end))
    return out


def clip(intervals: Iterable[Sequence[int]], low: int, high: int) -> list[Interval]:
    return intersect(intervals, [(low, high)])


def total(intervals: Iterable[Sequence[int]]) -> int:
    return sum(end - start for start, end in normalize(intervals))


# ---- Etiketli aralıklar: (başlangıç, bitiş, *etiket) ------------------------

def trim_overlaps(rows: Iterable[tuple]) -> list[tuple]:
    """Aynı kaynaktaki çakışmaları giderir: önce başlayan korunur, sonrakinin başı kırpılır."""
    out: list[tuple] = []
    cursor: int | None = None
    for row in sorted(rows, key=lambda r: (int(r[0]), int(r[1]))):
        start, end, *tag = int(row[0]), int(row[1]), *row[2:]
        if cursor is not None and start < cursor:
            start = cursor
        if end <= start:
            continue
        out.append((start, end, *tag))
        cursor = end if cursor is None else max(cursor, end)
    return out


def subtract_tagged(rows: Iterable[tuple], cover: Iterable[Sequence[int]]) -> list[tuple]:
    """Etiketli aralıklardan 'cover' ile örtülen kısımları çıkarır; etiket korunur."""
    cover_norm = normalize(cover)
    out: list[tuple] = []
    for row in rows:
        start, end, *tag = int(row[0]), int(row[1]), *row[2:]
        for s, e in subtract([(start, end)], cover_norm):
            out.append((s, e, *tag))
    return out


def clip_tagged(rows: Iterable[tuple], low: int, high: int) -> list[tuple]:
    out: list[tuple] = []
    for row in rows:
        start, end, *tag = max(int(row[0]), low), min(int(row[1]), high), *row[2:]
        if end > start:
            out.append((start, end, *tag))
    return out
