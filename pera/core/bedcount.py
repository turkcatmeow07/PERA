"""Yatış öncesi geri sayım (T8.5, K-37): kafein, yemek, içecek, ekran için kullanıcının kendi koyduğu süreler/saatler.

Pera ne içtiğini ya da yediğini göremez: hatırlatma yalnızca saate bakar, "yaptın" demez, tıbbi iddia kurmaz. Varsayılan kapalı.
Saf mantık; saat ve yatış anı dışarıdan gelir.
"""
from __future__ import annotations

import datetime as dt

from .clock import fmt_duration, parse_hhmm

ITEMS = ("caffeine", "meal", "drink", "screen")
LABELS = {"caffeine": "Kafein", "meal": "Son yemek", "drink": "Son içecek", "screen": "Ekranı kısma"}
DEFAULT_MIN = {"caffeine": 360, "meal": 180, "drink": 120, "screen": 60}          # 6-3-2-1 (kullanıcı değiştirir)
DEFAULT_AT = {"caffeine": "15:00", "meal": "20:00", "drink": "21:00", "screen": "22:00"}
MIN_RANGE = (15, 720)
WINDOW_MIN = 10                  # saat geldikten sonra kart en çok bu kadar süre geçerlidir (geç açılışta eski kart gelmez)


def due_at(mode: str, before_min: int, at: str, bedtime: dt.datetime) -> dt.datetime:
    """`before`: yatıştan şu kadar dakika önce; `clock`: yatıştan önceki akşamın o saati (yatış gece yarısını aşsa da)."""
    if mode == "clock":
        t = parse_hhmm(at) or dt.time(15, 0)
        moment = dt.datetime.combine(bedtime.date(), t)
        while moment > bedtime:
            moment -= dt.timedelta(days=1)
        return moment
    return bedtime - dt.timedelta(minutes=int(before_min))


def due_items(cfg: dict, now: dt.datetime, bedtime: dt.datetime, fired: set[str]) -> list[str]:
    """Şimdi kart zamanı gelmiş (ve henüz gösterilmemiş) kalemler."""
    out: list[str] = []
    for item in ITEMS:
        if not cfg.get(f"{item}_on") or item in fired:
            continue
        due = due_at(cfg.get(f"{item}_mode", "before"), int(cfg.get(f"{item}_min", DEFAULT_MIN[item])),
                     cfg.get(f"{item}_at", DEFAULT_AT[item]), bedtime)
        if due <= now < due + dt.timedelta(minutes=WINDOW_MIN) and now < bedtime:
            out.append(item)
    return out


def card_text(item: str, now: dt.datetime, bedtime: dt.datetime) -> tuple[str, str]:
    left = max(0, int((bedtime - now).total_seconds() // 60))
    left_txt = fmt_duration(left * 60) if left else "az"
    title = {"caffeine": "Kafein için koyduğun saat geldi", "meal": "Son yemek için koyduğun saat geldi",
             "drink": "Son içecek için koyduğun saat geldi", "screen": "Ekranı kısma saatin geldi"}[item]
    return title, f"Yatışına {left_txt} var. Bu, senin belirlediğin hatırlatma; karar sende."
