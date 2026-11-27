"""Kullanım süreleri: kaynakları çift saymadan birleştirir ve günlük rapor üretir.

Ölçümler ayrı tutulur ve toplanmaz:
- PC açık: bilgisayarın açık olduğu bilinen süre (nabız kayıtları + etkinlik kapsamı)
- Aktif: kullanıcının AFK olmadığı süre
- Boşta: AFK / kilitli / hareketsiz süre
- Bilinmeyen: PC açıkken hiçbir kaynağın bilgi vermediği süre (tahmin edilmez)
"""
from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field

from . import intervals as iv
from .categories import UNKNOWN_LABEL
from .clock import day_bounds
from .store import Store

CALC_VERSION = 1
GAP_MIN_S = 300


def effective_rows(store: Store, lo: int, hi: int) -> list[tuple[int, int, str, str, str | None]]:
    """ActivityWatch kayıtları öncelikli; Pera kayıtları yalnızca AW'nin örtmediği yerde geçerli."""
    raw = store.activity_rows(lo, hi)
    aw = iv.trim_overlaps(iv.clip_tagged([(s, e, st, app) for s, e, src, st, app in raw if src == "aw"], lo, hi))
    pera = iv.trim_overlaps(iv.clip_tagged([(s, e, st, app) for s, e, src, st, app in raw if src == "pera"], lo, hi))
    pera = iv.subtract_tagged(pera, [(s, e) for s, e, *_ in aw])
    merged = [(s, e, "aw", st, app) for s, e, st, app in aw] + [(s, e, "pera", st, app) for s, e, st, app in pera]
    merged.sort(key=lambda r: (r[0], r[1]))
    return merged


@dataclass
class DayReport:
    day: dt.date
    lo: int
    hi: int
    uptime_s: int = 0
    active_s: int = 0
    idle_s: int = 0
    unknown_s: int = 0
    apps: list[tuple[str, int]] = field(default_factory=list)          # (uygulama, saniye)
    hourly_active: list[int] = field(default_factory=lambda: [0] * 24)
    segments: list[tuple[int, int, str]] = field(default_factory=list)  # (başlangıç, bitiş, active|idle|unknown)
    gaps: list[tuple[int, int]] = field(default_factory=list)
    sources: set[str] = field(default_factory=set)
    switches: list[dict] = field(default_factory=list)

    @property
    def has_data(self) -> bool:
        return bool(self.uptime_s or self.active_s or self.idle_s)

    @property
    def source_label(self) -> str:
        if self.sources == {"aw"}:
            return "ActivityWatch"
        if self.sources == {"pera"}:
            return "Pera takipçisi"
        if self.sources:
            return "ActivityWatch ve Pera takipçisi"
        return "Veri yok"


def day_report(store: Store, day: dt.date, now_ts: int | None = None,
               tz: dt.tzinfo | None = None) -> DayReport:
    lo, hi = day_bounds(day, tz)
    if now_ts is not None:
        hi = min(hi, max(lo, now_ts))
    report = DayReport(day=day, lo=lo, hi=hi)
    if hi <= lo:
        return report

    rows = effective_rows(store, lo, hi)
    active = [(s, e) for s, e, _src, st, _a in rows if st == "active"]
    idle = [(s, e) for s, e, _src, st, _a in rows if st == "idle"]
    covered = iv.normalize(active + idle)
    pc_on = iv.clip(iv.normalize(store.pc_on_rows(lo, hi)), lo, hi)
    pc_cover = iv.normalize(pc_on + covered)
    unknown = iv.subtract(pc_cover, covered)

    report.active_s = iv.total(active)
    report.idle_s = iv.total(idle)
    report.uptime_s = iv.total(pc_cover)
    report.unknown_s = iv.total(unknown)
    report.sources = {src for _s, _e, src, _st, _a in rows}
    report.gaps = [(s, e) for s, e in unknown if e - s >= GAP_MIN_S]
    report.switches = store.source_events(lo, hi)

    totals: dict[str, int] = defaultdict(int)
    for s, e, _src, st, app in rows:
        if st != "active":
            continue
        totals[app or UNKNOWN_LABEL] += e - s
        cursor = s
        while cursor < e:                       # saatlik dilimlere böl (gün başından 3600 sn'lik adımlar)
            index = min(23, (cursor - lo) // 3600)
            boundary = lo + (index + 1) * 3600 if index < 23 else hi
            piece_end = min(e, boundary if boundary > cursor else e)
            report.hourly_active[index] += piece_end - cursor
            cursor = piece_end
    report.apps = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))

    segs: list[tuple[int, int, str]] = [(s, e, "active") for s, e in iv.normalize(active)]
    segs += [(s, e, "idle") for s, e in iv.subtract(iv.normalize(idle), iv.normalize(active))]
    segs += [(s, e, "unknown") for s, e in unknown]
    report.segments = sorted(segs)
    return report


def week_totals(store: Store, last_day: dt.date, days: int = 7, now_ts: int | None = None) -> list[DayReport]:
    return [day_report(store, last_day - dt.timedelta(days=offset), now_ts)
            for offset in range(days - 1, -1, -1)]
