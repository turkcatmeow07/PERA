"""Kendi sabit saatlerin / çıpalar (T10.7). Saf mantık: ders, vardiya, namaz gibi kullanıcının kendi yazdığı saatler.

Gün bu saatler arasındaki bloklara bölünür. Pera vakit çekmez ve hiçbir şeyi ölçmez; yalnızca kullanıcının yazdığını gösterir.
`days` yedi karakterlik dizgedir (Pzt..Paz); "1" o gün geçerli demektir.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

LABEL_MAX = 24
MAX_ANCHORS = 20
ALL_DAYS = "1111111"
WEEKDAYS = "1111100"
_DAY_NAMES = ("Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz")


@dataclass(frozen=True)
class Block:
    kind: str            # "anchor" (kullanıcının sabit saati) | "free" (aradaki boşluk)
    start_min: int       # günün başından dakika
    end_min: int
    label: str = ""

    @property
    def length(self) -> int:
        return self.end_min - self.start_min


def to_min(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def fmt(minute: int) -> str:
    minute = max(0, min(1440, minute))
    return f"{minute // 60:02d}:{minute % 60:02d}"


def valid_hhmm(text: str) -> bool:
    try:
        h, m = str(text).split(":")
        return len(h) in (1, 2) and len(m) == 2 and 0 <= int(h) <= 23 and 0 <= int(m) <= 59
    except (ValueError, AttributeError):
        return False


def clean_days(days: str) -> str:
    text = "".join("1" if c == "1" else "0" for c in str(days or "")[:7]).ljust(7, "0")
    return text if "1" in text else ALL_DAYS


def days_text(days: str) -> str:
    days = clean_days(days)
    if days == ALL_DAYS:
        return "her gün"
    if days == WEEKDAYS:
        return "hafta içi"
    if days == "0000011":
        return "hafta sonu"
    return ", ".join(n for n, c in zip(_DAY_NAMES, days) if c == "1")


def validate(label: str, start: str, end: str) -> tuple[str, str, str]:
    """(temiz ad, başlangıç, bitiş) döner; geçersizse ValueError (Türkçe ileti)."""
    clean = " ".join(str(label).split())[:LABEL_MAX]
    if not clean:
        raise ValueError("Ad boş olamaz.")
    if not (valid_hhmm(start) and valid_hhmm(end)):
        raise ValueError("Saat SS:DD biçiminde olmalı.")
    s, e = to_min(start), to_min(end)
    if e <= s:
        raise ValueError("Bitiş saati başlangıçtan sonra olmalı (gece yarısını aşan saat yazma; iki parçaya böl).")
    return clean, f"{s // 60:02d}:{s % 60:02d}", f"{e // 60:02d}:{e % 60:02d}"


def for_day(anchors: list[dict], day: dt.date) -> list[dict]:
    wd = day.weekday()
    return sorted((a for a in anchors if clean_days(a.get("days", ALL_DAYS))[wd] == "1"),
                  key=lambda a: (to_min(a["start"]), to_min(a["end"])))


def day_blocks(anchors: list[dict], day: dt.date, *, day_start: int = 0, day_end: int = 1440) -> list[Block]:
    """O günün blokları: sabit saatler ve aralarındaki boşluklar, üst üste binenler birleştirilir (kendi saatine saygı: çakışma ilk sabitin bitişine kırpılır)."""
    blocks: list[Block] = []
    cursor = day_start
    for a in for_day(anchors, day):
        s, e = max(to_min(a["start"]), day_start), min(to_min(a["end"]), day_end)
        if e <= s:
            continue
        s = max(s, cursor)                                  # çakışmada sonrakini kırp
        if e <= s:
            continue
        if s > cursor:
            blocks.append(Block("free", cursor, s))
        blocks.append(Block("anchor", s, e, str(a.get("label", ""))))
        cursor = e
    if cursor < day_end:
        blocks.append(Block("free", cursor, day_end))
    return blocks


def current(blocks: list[Block], minute: int) -> Block | None:
    for b in blocks:
        if b.start_min <= minute < b.end_min:
            return b
    return None


def next_anchor(blocks: list[Block], minute: int) -> Block | None:
    for b in blocks:
        if b.kind == "anchor" and b.start_min > minute:
            return b
    return None


def free_minutes_until_next(blocks: list[Block], minute: int) -> int | None:
    """Şimdi boşluktaysan sıradaki sabit saate kalan dakika; sıradaki yoksa None."""
    cur = current(blocks, minute)
    if cur is None or cur.kind != "free":
        return None
    nxt = next_anchor(blocks, minute)
    return (nxt.start_min - minute) if nxt else None


def now_line(blocks: list[Block], minute: int) -> str:
    """Tek satır: "Şimdi: Ders (09:00–12:00) · sonra boşluk 12:00–14:00"; sabit saat yoksa boş metin."""
    if not any(b.kind == "anchor" for b in blocks):
        return ""
    cur = current(blocks, minute)
    if cur is None:
        return ""
    if cur.kind == "anchor":
        text = f"Şimdi: {cur.label} ({fmt(cur.start_min)}–{fmt(cur.end_min)})"
    else:
        nxt = next_anchor(blocks, minute)
        text = f"Şimdi boşluktasın ({fmt(cur.start_min)}–{fmt(cur.end_min)})"
        if nxt:
            text += f" · sıradaki: {nxt.label} {fmt(nxt.start_min)}"
    return text


def focus_fits(blocks: list[Block], minute: int, focus_min: int) -> bool:
    """Seçilen odak süresi şimdiki boşluğa sığıyor mu? Sabit saat yoksa her zaman True."""
    left = free_minutes_until_next(blocks, minute)
    return True if left is None else focus_min <= left
