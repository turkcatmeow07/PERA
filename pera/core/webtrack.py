"""Tarayıcı süresi kaydı (Tur 14, K-45): köprüden gelen türleri kuyruğa alır, günlük toplamı yerel depoya yazar.

Normal türler `meta` `web:<gün>` (JSON). +18 sayısı `web_adult:<gün>` altında, `protect` ile şifrelenmiş
(base64) durur; `protect` None döndürürse (Windows dışı/hata) kalıcı yazılmaz, yalnızca bellekte kalır.
Qt'ye bağlı değildir; `protect/unprotect` dışarıdan verilir (Windows'ta DPAPI).
"""
from __future__ import annotations

import base64
import threading
from typing import Callable

from . import webcat

PREFIX, ADULT_PREFIX = "web:", "web_adult:"


class WebTracker:
    def __init__(self, store, protect: Callable[[bytes], bytes | None], unprotect: Callable[[bytes], bytes | None]):
        self.store, self._protect, self._unprotect = store, protect, unprotect
        self.usage = webcat.WebUsage()
        self._queue: list[tuple[str, int]] = []
        self._lock = threading.Lock()
        self._dirty = False
        self.adult_enabled = False

    # -- iş parçacığı güvenli giriş -------------------------------------------------------------
    def push(self, cat: str, now_ts: int) -> None:
        if webcat.valid_cat(cat) is None:
            return
        with self._lock:
            if len(self._queue) < 200:
                self._queue.append((cat, int(now_ts)))

    # -- ana iş parçacığı -----------------------------------------------------------------------
    def drain(self, day: str) -> None:
        with self._lock:
            items, self._queue = self._queue, []
        for cat, ts in items:
            if cat == webcat.ADULT and not self.adult_enabled:
                continue                                  # +18 kapalıyken hiç sayılmaz
            if self.usage.day != day:
                self.save()
                self._load(day)
            if self.usage.add(cat, ts, day):
                self._dirty = True

    def _load(self, day: str) -> None:
        normal = self.store.get_json(PREFIX + day, {})
        adult = 0
        raw = self.store.get_meta(ADULT_PREFIX + day)
        if raw:
            try:
                plain = self._unprotect(base64.b64decode(raw))
                adult = int(plain.decode("ascii")) if plain else 0
            except (ValueError, UnicodeDecodeError):
                adult = 0
        self.usage.load(day, normal if isinstance(normal, dict) else {}, adult)
        self.usage._last_ts = None

    def save(self) -> None:
        day = self.usage.day
        if not day or not self._dirty:
            return
        self.store.set_meta(PREFIX + day, self.usage.normal_json())
        if self.adult_enabled and self.usage.adult_seconds():
            blob = self._protect(str(self.usage.adult_seconds()).encode("ascii"))
            if blob:                                       # şifrelenemiyorsa yazılmaz
                self.store.set_meta(ADULT_PREFIX + day, base64.b64encode(blob).decode("ascii"))
        self._dirty = False

    def today(self, day: str) -> dict[str, int]:
        """Bugünün saniyeleri (kayıttan yüklenmemişse yükler)."""
        if self.usage.day != day:
            self.save()
            self._load(day)
        return dict(self.usage.secs)

    def purge_old(self, today: str) -> None:
        keys = [r["key"] for r in self.store._all("SELECT key FROM meta WHERE key LIKE ? OR key LIKE ?",
                                                   (PREFIX + "%", ADULT_PREFIX + "%"))]
        days = sorted({k.split(":", 1)[1] for k in keys})
        for d in webcat.prune_days(days, today):
            self.store._exec("DELETE FROM meta WHERE key IN (?, ?)", (PREFIX + d, ADULT_PREFIX + d))

    def clear_adult(self) -> None:
        """+18 sayımını kapatınca/silince şifreli kayıtlar silinir."""
        self.store._exec("DELETE FROM meta WHERE key LIKE ?", (ADULT_PREFIX + "%",))
        self.usage.secs[webcat.ADULT] = 0
