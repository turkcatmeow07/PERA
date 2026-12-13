"""Odak Köşesi gösterim mantığı (Qt'siz): ne zaman görünür, hangi boyut/görünüm, süre metni, boşta saydamlık, nefes.

Pencere kendi sayacını tutmaz: kalan süre ve ilerleme `FocusManager`'dan gelir (saat geri alma korumasıyla tutarlı kalır).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from . import sessionclock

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
# Nefes düzenleri (T6.2): (al, tut, ver) sn. 4-7-8'in üstünlüğüne dair güçlü kanıt yoktur; seçenek olarak sunulur.
BREATH_PATTERNS = {"4-6": (4.0, 0.0, 6.0), "4-7-8": (4.0, 7.0, 8.0)}
BREATH_DEFAULT = "4-6"

# Söz yenileme aralıkları (sn): HTML'de çalışmada 300, molada 120 (K-22: odakta da gösterilir).
QUOTE_FOCUS_S, QUOTE_BREAK_S = 300, 120
NORMAL_HEIGHT = 116
FOCUS_QUOTE_LINE_H = 15
FOCUS_QUOTE_MAX_LINES = 2


def breath_cycle_s(pattern: str = BREATH_DEFAULT) -> float:
    """Bir nefes döngüsünün süresi (sn): 4-6 → 10, 4-7-8 → 19."""
    return sum(BREATH_PATTERNS.get(pattern, BREATH_PATTERNS[BREATH_DEFAULT]))


NIGHT_BREATH_ROUNDS = 4


def night_breath_hint(pattern: str = BREATH_DEFAULT) -> str:
    """Gece kapanış önerisi kartının altındaki isteğe bağlı nefes satırı (4 tur). Yalnızca metindir; kart süresi ve düğmeleri değişmez."""
    inhale, hold, exhale = BREATH_PATTERNS.get(pattern, BREATH_PATTERNS[BREATH_DEFAULT])
    secs = int(round(NIGHT_BREATH_ROUNDS * (inhale + hold + exhale)))
    how = f"{inhale:g} sn al, {hold:g} sn tut, {exhale:g} sn ver" if hold else f"{inhale:g} sn al, {exhale:g} sn ver"
    return f"İstersen kapatmadan önce {NIGHT_BREATH_ROUNDS} tur nefes al (≈ {secs} sn): {how}. Başın dönerse bırak."


def quote_interval(phase: str, reduce_motion: bool = False) -> int | None:
    """Söz yenileme aralığı. Odakta hareketi azaltta söz oturum boyunca sabit kalır (None = yenileme yok)."""
    if phase == "focus":
        return None if reduce_motion else QUOTE_FOCUS_S
    return QUOTE_BREAK_S


def focus_quote_visible(phase: str, layout: str, cfg: dict) -> bool:
    """Odakta tek söz: yalnızca normal boyutta ve süre gizli değilken; `corner.quotes_focus` ile kapatılır (K-22)."""
    return phase == "focus" and layout == "normal" and bool(cfg.get("quotes_focus", True)) and not cfg.get("hide_time", False)


NORMAL_LINE_H = 16               # normal boyutta süre altındaki her satır (sayaç satırı, amaç) bu kadar yer tutar


def normal_tops(has_purpose: bool, has_sub: bool = False) -> tuple[int, int, int]:
    """Normal boyutta (sayaç satırı, amaç, söz) üst koordinatları. Süre 26–80; sonraki satırlar sırayla 16 px ekler."""
    y = 80
    sub_top = y - 2
    if has_sub:
        y += NORMAL_LINE_H
    purpose_top = y - 2
    if has_purpose:
        y += NORMAL_LINE_H
    return sub_top, purpose_top, y + 2


def normal_height(has_purpose: bool, quote_lines: int, has_sub: bool = False) -> int:
    """Normal boyutun yüksekliği: sayaç satırı, tek odak ve söz satırları için uzar (süre 26–80, sayaç satırı 78'den, amaç sonra, söz en altta)."""
    _sub, _purpose, quote_top = normal_tops(has_purpose, has_sub)
    if quote_lines <= 0:
        return max(NORMAL_HEIGHT, quote_top - 2 + 20)
    return max(NORMAL_HEIGHT, quote_top + min(quote_lines, FOCUS_QUOTE_MAX_LINES) * FOCUS_QUOTE_LINE_H + 21)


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
    focus_quote: bool = False   # odakta söz satırı gösterilsin mi
    sub_text: str = ""          # oturum modu: "Hareket molasına 24:10" / "Son blok" / "Odak 60:00 · bekliyor" (K-40)
    sub_alert: int = 0          # alt satırın vurgusu: 0 yok, 1 son 5 dk (yumuşak), 2 son 1 dk (belirgin)
    move: bool = False          # hareket molasında (etiket "Hareket")
    marks: tuple[float, ...] = ()   # ilerleme çubuğundaki hareket molası çentikleri (0..1)
    end_text: str = ""          # "Bitiş 17:25" (hareket molaları dahil tahmini odak bitişi); boş = gösterme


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
                 cfg: dict, fullscreen: bool = False, night_card_open: bool = False,
                 clock: sessionclock.SessionClock | None = None, warn_levels: tuple[int, ...] = sessionclock.ALERT_LEVELS_S,
                 end_text: str = "") -> View:
    """`kind` ∈ idle | focus | break (FocusManager.state.kind). Kurallar: `07_ODAK_KOSESI.md` §3–§4.

    `clock` (bölünmüş oturum, K-40): ana sayaç kalan **net** çalışma süresidir, hareket molasında roller yer değiştirir
    (büyük sayı molanın kalan süresi, küçük satır donmuş odak süresi). `end_text`: tahmini odak bitişi, çağıran hesaplar."""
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
    sub_text, sub_alert, move, marks = "", 0, False, ()
    shown_s = remaining_s
    if clock is not None and phase in ("focus", "break"):
        move = clock.in_move
        sub_text = sessionclock.sub_line(clock, format_clock)
        if phase == "focus":
            shown_s, progress, marks = clock.net_remaining_s, clock.progress, clock.marks
            sub_alert = sessionclock.alert_level(clock, warn_levels)
        else:
            label = "Hareket"
    else:
        end_text = ""
    show_time = phase in ("focus", "break") and not cfg.get("hide_time", False)
    clock_text = format_clock(shown_s) if phase in ("focus", "break") else ""
    pulse = phase == "focus" and 0 < shown_s <= FINAL_MINUTE_S
    return View(True, phase, layout, accent, label, clock_text, max(0.0, min(1.0, float(progress))), int(shown_s),
                show_time, pulse, SIZES[layout], focus_quote_visible(phase, layout, cfg), sub_text, sub_alert, move, marks,
                end_text if phase == "focus" else "")


def idle_opacity(idle_for_s: float, fade_idle: bool, reduce_motion: bool = False) -> float:
    """4 sn etkileşim yoksa ~0,45; fare gelince 1,0. Hareketi azaltta geçiş anlıktır (burada yalnızca hedef değer)."""
    if not fade_idle:
        return 1.0
    return IDLE_OPACITY if idle_for_s >= IDLE_FADE_S else 1.0


def breath_state(elapsed_s: float, reduce_motion: bool = False, pattern: str = BREATH_DEFAULT) -> tuple[str, float, float]:
    """Nefes dairesi: (yazı, ölçek, opaklık). Al: 0,5→1; tut (4-7-8): 1'de sabit; ver: 1→0,5. Hareketi azaltta sabit."""
    if reduce_motion:
        return "Nefes", 0.75, 0.7
    inhale, hold, exhale = BREATH_PATTERNS.get(pattern, BREATH_PATTERNS[BREATH_DEFAULT])
    t = elapsed_s % (inhale + hold + exhale)
    if t < inhale:
        p, label, rising = t / inhale, "Nefes al", True
    elif t < inhale + hold:
        return "Nefes tut", BREATH_SCALE[1], BREATH_OPACITY[1]
    else:
        p, label, rising = (t - inhale - hold) / exhale, "Nefes ver", False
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
