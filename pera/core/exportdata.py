"""Verileri kullanıcıya dışa aktarma (JSON ve CSV)."""
from __future__ import annotations

import csv
import datetime as dt
import json
import os
import tempfile
from pathlib import Path

from . import usage
from .clock import day_bounds
from .store import Store

_DANGEROUS_START = ("=", "+", "-", "@", "\t", "\r")


def csv_safe(value: object) -> object:
    """Excel'de formül olarak çalışabilecek hücreleri etkisizleştirir (CSV enjeksiyonu)."""
    if isinstance(value, str) and value.startswith(_DANGEROUS_START):
        return "'" + value
    return value


def _atomic_write(path: Path, writer) -> None:
    path = Path(path)
    if path.is_symlink():
        raise OSError("Hedef bir sembolik bağ; başka bir dosya seç.")
    fd, tmp = tempfile.mkstemp(prefix=".pera-export-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8-sig", newline="") as handle:
            writer(handle)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def export_days_csv(store: Store, path: Path, last_day: dt.date, days: int) -> int:
    reports = usage.week_totals(store, last_day, days)

    def write(handle) -> None:
        w = csv.writer(handle)
        w.writerow(["gun", "pc_acik_sn", "aktif_sn", "bosta_sn", "bilinmeyen_sn", "kaynak"])
        for r in reports:
            w.writerow([r.day.isoformat(), r.uptime_s, r.active_s, r.idle_s, r.unknown_s, csv_safe(r.source_label)])
    _atomic_write(path, write)
    return len(reports)


def export_json(store: Store, path: Path, last_day: dt.date, days: int, *, include_apps: bool = True,
                include_reasons: bool = False) -> int:
    reports = usage.week_totals(store, last_day, days)
    lo, _ = day_bounds(reports[0].day)
    _, hi = day_bounds(last_day)
    payload = {
        "surum": 1,
        "olusturulma": dt.datetime.now().isoformat(timespec="seconds"),
        "gunler": [{
            "gun": r.day.isoformat(), "pc_acik_sn": r.uptime_s, "aktif_sn": r.active_s, "bosta_sn": r.idle_s,
            "bilinmeyen_sn": r.unknown_s, "kaynak": r.source_label,
            **({"uygulamalar": [{"ad": a, "sn": s} for a, s in r.apps]} if include_apps else {}),
        } for r in reports],
        "odak_oturumlari": [{"tur": f["kind"], "baslangic": f["start_ts"], "planlanan_sn": f["planned_s"],
                              "gerceklesen_sn": f["actual_s"], "durum": f["status"],
                              "baslama_gecikmesi_sn": f.get("start_delay_s"), "dagildim_sayisi": f.get("distract_count", 0),
                              "ilk_dagildim_sn": f.get("first_distract_s")}
                             for f in store.focus_rows(lo, hi)],
    }
    if include_reasons:
        payload["susturma_gecmisi"] = [{"tur": s["kind"], "baslangic": s["start_ts"], "bitis": s["until_ts"],
                                        "gerekce": s["reason"]} for s in store.snooze_list(200)]
    _atomic_write(path, lambda h: json.dump(payload, h, ensure_ascii=False, indent=2))
    return len(reports)
