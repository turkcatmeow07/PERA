"""Çökme güvenliği (T13.2): üst üste beklenmedik kapanmaları sayar ve çökme döngüsünü sınırlar.

Her açılışta bir kayıt eklenir; temiz kapanışta kayıt `clean` olur. Kısa sürede (varsayılan 15 dk)
en az 3 temizlik dışı kapanış varsa Pera "güvenli mod"a girer: zorunlu kapanışın kısaltılmış
(5 sn) geri sayımı kullanılmaz, normal geri sayım uygulanır. Bölge kuralının kendisi (uyku
bölgesinde kapanış) değişmez; yalnızca çöküp yeniden açılma döngüsünün kapanmaya zorlaması kesilir.
Saf mantık: dosya okuma/yazma `load_json/dump_json` ile dışarıda; saat `now_ts` ile gelir.
"""
from __future__ import annotations

import json
from typing import Any

WINDOW_S = 15 * 60
LOOP_COUNT = 3
KEEP = 20


def _clean(entries: Any) -> list[dict]:
    out = []
    for e in entries if isinstance(entries, list) else []:
        if isinstance(e, dict) and isinstance(e.get("ts"), int) and isinstance(e.get("clean"), bool):
            out.append({"ts": e["ts"], "clean": e["clean"]})
    return out[-KEEP:]


def parse(text: str | None) -> list[dict]:
    try:
        return _clean(json.loads(text)) if text else []
    except ValueError:
        return []


def dump(entries: list[dict]) -> str:
    return json.dumps(_clean(entries))


def record_start(entries: list[dict], now_ts: int) -> list[dict]:
    """Yeni açılış: kaydı `clean=False` ekler (temiz kapanış gelince True olur)."""
    return _clean(_clean(entries) + [{"ts": int(now_ts), "clean": False}])


def record_clean_exit(entries: list[dict]) -> list[dict]:
    items = _clean(entries)
    if items:
        items[-1] = {"ts": items[-1]["ts"], "clean": True}
    return items


def unclean_recent(entries: list[dict], now_ts: int, window_s: int = WINDOW_S) -> int:
    """Son açılış hariç, pencere içindeki temizlik dışı kapanan açılışların sayısı."""
    items = _clean(entries)[:-1]           # son kayıt şu anki açılış
    return sum(1 for e in items if not e["clean"] and now_ts - e["ts"] <= window_s)


def loop_detected(entries: list[dict], now_ts: int) -> bool:
    return unclean_recent(entries, now_ts) >= LOOP_COUNT


def countdown_seconds(full_s: int, killed_short_s: int, killed_start: bool, safe_mode: bool) -> int:
    """Zorunlu kapanış geri sayımı: güvenli modda kısaltma uygulanmaz."""
    if killed_start and not safe_mode:
        return min(full_s, killed_short_s)
    return full_s
