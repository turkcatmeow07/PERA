"""Geri dönüş kartı (T8.2, K-37): dün aksadıysa ertesi sabah tek, suçlamasız kart. Saf mantık; saat/veri dışarıdan gelir.

Seri ve ceza yoktur. Dün "aksadı" demek için üç şart birlikte gerekir: dün Pera'da bilgisayar yeterince açıktı (normal bir gündü),
dün tamamlanan odak yok ve işaretlenen iş yok; ayrıca kullanıcı Pera'yı daha önce kullanmış olmalı (yeni kullanıcıya söylenmez).
"""
from __future__ import annotations

import datetime as dt

MIN_PC_S = 30 * 60            # dün bilgisayar en az bu kadar açıksa "normal gün" sayılır
LATEST_HOUR = 21              # bu saatten sonra kart gelmez (gün bitti)


def needs_comeback(prev_focus_min: int, prev_tasks_done: int, prev_pc_s: int, had_history: bool) -> bool:
    return bool(had_history) and prev_pc_s >= MIN_PC_S and prev_focus_min <= 0 and prev_tasks_done <= 0


def due_now(now: dt.datetime, wake: dt.time) -> bool:
    """Kart yalnızca uyanış saatinden sonra, akşam 21'e kadar gelir."""
    return wake <= now.time() and now.hour < LATEST_HOUR


def card_text(floor_goal: str | None) -> tuple[str, str]:
    goal = " ".join(str(floor_goal or "").split())
    body = "Dün aksadı, sistem bitmedi."
    body += f" Bugünün taban hedefi: {goal}" if goal else " Bugün tek küçük bir iş yeter."
    return "Yeniden başlamak yeter", body
