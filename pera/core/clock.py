"""Saat ve gün sınırı yardımcıları.

Plan mantığı (uyku, hatırlatma) duvar saatiyle çalışır: yerel, saat dilimsiz
datetime. Depolanan zaman damgaları UTC epoch saniyesidir; yerel gün sınırları
yaz/kış saati geçişlerinde 23 veya 25 saatlik olabilir.
"""
from __future__ import annotations

import datetime as dt
import re
import time

_HHMM = re.compile(r"^\s*([01]?\d|2[0-3]):([0-5]\d)\s*$")


def parse_hhmm(value: object) -> dt.time | None:
    if not isinstance(value, str):
        return None
    match = _HHMM.match(value)
    if not match:
        return None
    return dt.time(int(match.group(1)), int(match.group(2)))


def fmt_hhmm(value: dt.time | dt.datetime) -> str:
    return f"{value.hour:02d}:{value.minute:02d}"


def now_local() -> dt.datetime:
    """Saat dilimsiz yerel duvar saati."""
    return dt.datetime.now()


def to_epoch(local_naive: dt.datetime) -> int:
    return int(local_naive.astimezone().timestamp())


def from_epoch(ts: float) -> dt.datetime:
    return dt.datetime.fromtimestamp(ts)


def day_bounds(day: dt.date, tz: dt.tzinfo | None = None) -> tuple[int, int]:
    """Yerel günün [başlangıç, bitiş) epoch değerleri.

    tz verilmezse sistemin yerel saat dilimi kullanılır. Açık tz parametresi
    DST testlerini Windows dahil tüm işletim sistemlerinde çalıştırabilmek ve
    raporlamada saat dilimini açıkça taşımak içindir.
    """
    start = dt.datetime.combine(day, dt.time())
    end = dt.datetime.combine(day + dt.timedelta(days=1), dt.time())
    if tz is None:
        try:
            start, end = start.astimezone(), end.astimezone()
        except (OSError, OverflowError):
            local_tz = dt.datetime.now().astimezone().tzinfo
            start, end = start.replace(tzinfo=local_tz), end.replace(tzinfo=local_tz)
    else:
        start, end = start.replace(tzinfo=tz), end.replace(tzinfo=tz)
    return int(start.timestamp()), int(end.timestamp())


def fmt_duration(seconds: float, *, short: bool = False) -> str:
    """'2 sa 14 dk' biçimi; bir dakikadan kısa süreler 'az önce' demek yerine saniye gösterir."""
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes = rest // 60
    if hours:
        return f"{hours} sa {minutes:02d} dk" if not short else f"{hours}:{minutes:02d}"
    if minutes:
        return f"{minutes} dk"
    return f"{seconds} sn"


def minutes_between(a: dt.datetime, b: dt.datetime) -> float:
    return (b - a).total_seconds() / 60.0


class TrustedClock:
    """Windows saati geri alınırsa son bilinen zamandan devam eden saat.

    Geri atlama (> tolerans) algılanınca gerçek saat düzelene kadar 'gölge saat' kullanılır:
    son görülen an + geçen monotonik süre. İleri atlamalar uykudan dönüşten ayırt edilemez, bu yüzden izlenmez.
    """
    BACK_TOLERANCE_S = 120

    def __init__(self, wall=time.time, mono=time.monotonic, max_seen: float | None = None):
        self._wall, self._mono = wall, mono
        self.max_seen = float(max_seen or 0)
        self._shadow: tuple[float, float] | None = None       # (taban epoch, taban monotonik)
        self._tamper_events = 0

    @property
    def tampered(self) -> bool:
        return self._shadow is not None

    def consume_tamper(self) -> bool:
        """Yeni bir saat geri alma olayı olduysa bir kez True döner."""
        if self._tamper_events:
            self._tamper_events = 0
            return True
        return False

    def epoch(self) -> float:
        w, m = self._wall(), self._mono()
        if self._shadow is None:
            if self.max_seen and w < self.max_seen - self.BACK_TOLERANCE_S:
                self._shadow = (self.max_seen, m)
                self._tamper_events += 1
            else:
                self.max_seen = max(self.max_seen, w)
                return w
        base_epoch, base_mono = self._shadow
        shadow = base_epoch + (m - base_mono)
        if w >= shadow:                                         # gerçek saat düzeldi
            self._shadow = None
            self.max_seen = max(self.max_seen, w)
            return w
        self.max_seen = max(self.max_seen, shadow)
        return shadow

    def now(self) -> dt.datetime:
        return dt.datetime.fromtimestamp(self.epoch())
