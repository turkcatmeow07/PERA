"""Bağlama duyarlı Pera durumu: rastgele döngü yerine açık kurallar."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Ambient:
    mode: str                    # settled | free | sleepy | asleep | alert
    rest: tuple[str, ...]        # yüzeyde dururken sırayla oynatılacak animasyonlar
    wander: bool
    speed: float                 # yürüme hızı çarpanı


CUES: dict[str, tuple[str, ...]] = {
    "done": ("done", "cheer"),
    "alert": ("alert",),
    "wave": ("wave",),
    "hello": ("wake_up", "wave"),
}


def choose_ambient(ctx: dict) -> Ambient:
    """Öncelik sırası: sessiz > gece vakti > odak > mola > boşta > akşam > sabah > gün."""
    hour = int(ctx.get("hour", 12))
    wake = int(ctx.get("wake_hour", 7))
    afk_s = float(ctx.get("afk_s", 0))
    focus = ctx.get("focus", "idle")
    night = ctx.get("night", "none")

    if ctx.get("quiet"):
        return Ambient("settled", ("sit",), False, 0.0)
    if night == "due":
        return Ambient("alert", ("sleepy", "idle_yawn"), False, 0.5)
    if focus == "focus":
        return Ambient("settled", ("working", "sit"), False, 0.0)
    if focus == "break":
        return Ambient("free", ("idle_stretch", "idle_hum", "idle_dance"), True, 1.2)
    if afk_s >= 15 * 60:
        return Ambient("asleep", ("sleep",), False, 0.0)
    if afk_s >= 5 * 60:
        return Ambient("sleepy", ("sleepy", "sit"), False, 0.0)
    if night in ("pre", "evening"):
        return Ambient("sleepy", ("idle_yawn", "sleepy", "sit"), True, 0.6)
    if (hour - wake) % 24 < 3:
        return Ambient("free", ("idle_stretch", "idle_hum", "idle"), True, 1.0)
    return Ambient("free", ("idle", "idle_look", "sit", "idle_hum"), True, 1.0)


def rest_animation(ambient: Ambient, minute_of_day: int) -> str:
    """Her 3 dakikada bir sıradaki animasyona geçer; rastgelelik yoktur."""
    return ambient.rest[(minute_of_day // 3) % len(ambient.rest)]


def transition(prev_mode: str | None, mode: str) -> str | None:
    if mode == "asleep" and prev_mode != "asleep":
        return "fall_asleep"
    if prev_mode == "asleep" and mode != "asleep":
        return "wake_up"
    return None
