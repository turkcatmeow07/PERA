"""Odak Köşesi gösterim mantığı (Qt'siz): ne zaman görünür, hangi boyut/görünüm, süre metni, boşta saydamlık, nefes.

Pencere kendi sayacını tutmaz: kalan süre ve ilerleme `FocusManager`'dan gelir (saat geri alma korumasıyla tutarlı kalır).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

DONE_SHOW_S = 8              # "Tamamlandı" bu kadar sn görünür
IDLE_FADE_S = 4              # etkileşim yoksa bu kadar sn sonra saydamlaşır
IDLE_OPACITY = 0.45
FINAL_MINUTE_S = 60          # odakta son dakika: vurgu nabız atar

SIZES = {"mini": (176, 52), "normal": (288, 116), "break": (288, 220)}   # mantıksal px; mola yüksekliği içeriğe göre ayarlanır

GOLD, GREEN = "#e8c872", "#8fb8a8"
TEXT, DIM, BG = "#ece9e2", "#7d7a73", "#000000"

BREATH_IN_S, BREATH_OUT_S = 4.0, 6.0                                      # 4 sn al, 6 sn ver (10 sn döngü)
BREATH_CYCLE_S = BREATH_IN_S + BREATH_OUT_S
BREATH_SCALE = (0.5, 1.0)
BREATH_OPACITY = (0.35, 1.0)


def format_clock(seconds: int) -> str:
    """MM:SS (99 dakikayı aşarsa dakika alanı genişler)."""
    seconds = max(0, int(seconds))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


@dataclass(frozen=True)
class View:
    visible: bool
    phase: str                  # focus | break | done | idle
    layout: str                 # mini | normal | break
    accent: str                 # renk kodu
    label: str                  # "Odak" | "Mola" | "Tamamlandı" | "Hazır"
    time_text: str              # "24:59" ya da boş (süre gizliyse çizilmez)
    progress: float
    remaining_s: int
    show_time: bool
    pulse: bool                 # son dakika vurgusu
    size: tuple[int, int]


def hidden_view() -> View:
    return View(False, "idle", "mini", GOLD, "", "", 0.0, 0, False, False, SIZES["mini"])


def choose_layout(phase: str, size_cfg: str) -> str:
    """`auto`: odakta normal, molada mola; `mini`/`normal` boyutu sabitler. Boşta hep mini."""
    if phase == "idle":
        return "mini"
    if size_cfg in ("mini", "normal"):
        return size_cfg
    return "break" if phase == "break" else "normal"


def compute_view(*, kind: str, remaining_s: int, progress: float, last_done: tuple[str, int] | None, now_ts: int,
                 cfg: dict, fullscreen: bool = False, night_card_open: bool = False) -> View:
    """`kind` ∈ idle | focus | break (FocusManager.state.kind). Kurallar: `07_ODAK_KOSESI.md` §3–§4."""
    if not cfg.get("enabled", True) or fullscreen or night_card_open:
        return hidden_view()          # gece kapanış kartı/zorunlu kapanış her zaman önde; tam ekranda gizli
    done_kind = None
    if kind == "idle" and last_done and 0 <= now_ts - last_done[1] < DONE_SHOW_S:
        done_kind = last_done[0]
    if kind in ("focus", "break"):
        phase = kind
    elif done_kind:
        phase = "done"
    else:
        phase = "idle"
    if phase == "idle" and not cfg.get("pinned", False):
        return hidden_view()
    layout = choose_layout(phase, cfg.get("size", "auto"))
    if phase == "break" or (phase == "done" and done_kind == "break_done"):
        accent = GREEN
    else:
        accent = GOLD
    label = {"focus": "Odak", "break": "Mola", "idle": "Hazır"}.get(phase) or ("Mola" if done_kind == "break_done" else "Odak")
    show_time = phase in ("focus", "break") and not cfg.get("hide_time", False)
    clock = format_clock(remaining_s) if phase in ("focus", "break") else ""
    pulse = phase == "focus" and 0 < remaining_s <= FINAL_MINUTE_S
    return View(True, phase, layout, accent, label, clock, max(0.0, min(1.0, float(progress))), int(remaining_s),
                show_time, pulse, SIZES[layout])


def idle_opacity(idle_for_s: float, fade_idle: bool, reduce_motion: bool = False) -> float:
    """4 sn etkileşim yoksa ~0,45; fare gelince 1,0. Hareketi azaltta geçiş anlıktır (burada yalnızca hedef değer)."""
    if not fade_idle:
        return 1.0
    return IDLE_OPACITY if idle_for_s >= IDLE_FADE_S else 1.0


def breath_state(elapsed_s: float, reduce_motion: bool = False) -> tuple[str, float, float]:
    """Nefes dairesi: (yazı, ölçek, opaklık). 4 sn al (0,5→1), 6 sn ver (1→0,5); opaklık 0,35→1→0,35. Hareketi azaltta sabit."""
    if reduce_motion:
        return "Nefes", 0.75, 0.7
    t = elapsed_s % BREATH_CYCLE_S
    if t < BREATH_IN_S:
        p, label, rising = t / BREATH_IN_S, "Nefes al", True
    else:
        p, label, rising = (t - BREATH_IN_S) / BREATH_OUT_S, "Nefes ver", False
    ease = 0.5 - 0.5 * math.cos(math.pi * p)
    k = ease if rising else 1.0 - ease
    scale = BREATH_SCALE[0] + (BREATH_SCALE[1] - BREATH_SCALE[0]) * k
    opacity = BREATH_OPACITY[0] + (BREATH_OPACITY[1] - BREATH_OPACITY[0]) * k
    return label, scale, opacity


def pulse_alpha(t: float, reduce_motion: bool = False) -> float:
    """Son dakikada vurgunun nabzı (0,6–1,0); hareketi azaltta sabit 1,0."""
    if reduce_motion:
        return 1.0
    return 0.8 + 0.2 * math.sin(2 * math.pi * t / 1.2)
