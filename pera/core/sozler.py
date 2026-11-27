"""Sözler (HTML'den betikle aktarılan `pera/data/sozler.json`, K-15): tekrarsız karıştırılmış sıra, yenileme zamanı."""
from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

REFRESH_S = 120          # söz molada 120 sn'de bir döner (HTML'de çalışmada 300, molada 120; Pera'da yalnızca molada)


@dataclass(frozen=True)
class Orig:
    lang: str            # Korece | Japonca | Çince
    text: str
    roman: str
    read: str            # Türkçe okunuş


@dataclass(frozen=True)
class Soz:
    text: str
    author: str = ""
    note: str = ""
    orig: Orig | None = None


def parse(data: dict, pools: Sequence[str] = ("rest", "work")) -> list[Soz]:
    """JSON sözlüğünden `Soz` listesi. Boş metinler atılır."""
    out: list[Soz] = []
    for pool in pools:
        for item in data.get(pool, []):
            text = str(item.get("t", "")).strip()
            if not text:
                continue
            o = item.get("orig")
            orig = Orig(str(o["lang"]), str(o["text"]), str(o.get("roman", "")), str(o.get("read", ""))) if isinstance(o, dict) else None
            out.append(Soz(text, str(item.get("a", "")).strip(), str(item.get("note", "")).strip(), orig))
    return out


def load(path: Path | str, pools: Sequence[str] = ("rest", "work")) -> list[Soz]:
    return parse(json.loads(Path(path).read_text(encoding="utf-8")), pools)


class SozQueue:
    """Tekrarsız karıştırılmış sıra: kuyruk bitince yeniden karıştırılır; yeni turun ilk sözü öncekinin sonuncusu olmaz."""

    def __init__(self, items: Sequence[Soz], rng: random.Random | None = None):
        self.items = list(items)
        self.rng = rng or random.Random()
        self._queue: list[Soz] = []
        self._last: Soz | None = None

    def _refill(self) -> None:
        self._queue = self.items[:]
        self.rng.shuffle(self._queue)
        if len(self._queue) > 1 and self._queue[-1] == self._last:      # pop() sondan alır
            self._queue[0], self._queue[-1] = self._queue[-1], self._queue[0]

    def next(self) -> Soz | None:
        if not self.items:
            return None
        if not self._queue:
            self._refill()
        self._last = self._queue.pop()
        return self._last


def refresh_due(last_change_ts: int | None, now_ts: int, interval_s: int = REFRESH_S, card_open: bool = False) -> bool:
    """Söz yenileme zamanı geldi mi? "Orijinali gör" kartı açıkken yenileme bekler."""
    if card_open:
        return False
    return last_change_ts is None or now_ts - last_change_ts >= interval_s
