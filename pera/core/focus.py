"""Odak ve mola oturumları."""
from __future__ import annotations

from dataclasses import dataclass

from .store import Store


# Varsayılan mola tablosu (K-03): odak dk -> kısa mola dk. Tabloda olmayan süreler formüle düşer.
DEFAULT_BREAK_PLAN: dict[int, int] = {25: 5, 45: 15, 50: 10, 60: 15, 90: 15}
BREAK_LO_DEFAULT, BREAK_HI_DEFAULT = 5, 15
BREAK_ABS_MIN, BREAK_ABS_MAX = 1, 60
LONG_BREAK_CAP = 30


def break_bounds(cfg: dict | None = None) -> tuple[int, int]:
    """Mola alt/üst sınırı (dk). Mutlak sınır 1–60; alt > üst ise alt esas alınır, üst yükseltilir."""
    cfg = cfg or {}

    def clamp(value, default: int) -> int:
        try:
            number = int(value)
        except (TypeError, ValueError):
            return default
        return max(BREAK_ABS_MIN, min(BREAK_ABS_MAX, number))

    lo = clamp(cfg.get("break_min_lo"), BREAK_LO_DEFAULT)
    hi = clamp(cfg.get("break_min_hi"), BREAK_HI_DEFAULT)
    return lo, max(lo, hi)


def break_plan(cfg: dict | None = None) -> dict[int, int]:
    """Ayardaki mola tablosu (anahtar odak dk). Bozuk/boş tablo varsayılana düşer."""
    raw = (cfg or {}).get("break_plan")
    if not isinstance(raw, dict):
        return dict(DEFAULT_BREAK_PLAN)
    out: dict[int, int] = {}
    for key, value in raw.items():
        try:
            out[int(key)] = int(value)
        except (TypeError, ValueError):
            continue
    return out or dict(DEFAULT_BREAK_PLAN)


def _formula_break(focus_min: int) -> int:
    """Eski çeyrek formülü: odak süresinin dörtte biri, 5'in katına yarım yukarı yuvarlanır."""
    return (int(focus_min) + 10) // 20 * 5


def break_minutes(focus_min: int, cfg: dict | None = None, *, long_break: bool = False) -> int:
    """Mola süresi (dk). Çözüm sırası: elle değer -> tablo (tam eşleşme) -> formül -> [alt, üst] sıkıştırma.

    Uzun mola = min(30, 3 × kısa mola); kısa mola sınırlara sıkıştırıldıktan sonra hesaplanır.
    `cfg` focus ayar sözlüğüdür (`break_min_lo/hi`, `break_plan`, `break_manual_min`); yoksa varsayılanlar.
    """
    lo, hi = break_bounds(cfg)
    manual = 0
    try:
        manual = int((cfg or {}).get("break_manual_min") or 0)
    except (TypeError, ValueError):
        manual = 0
    if manual > 0:
        short = manual
    else:
        plan = break_plan(cfg)
        short = plan.get(int(focus_min))
        if short is None:
            short = _formula_break(focus_min)
    short = max(lo, min(hi, short))
    return min(LONG_BREAK_CAP, short * 3) if long_break else short


def auto_break_minutes(focus_min: int, cfg: dict | None = None) -> int:
    """Kısa mola süresi (tabloya yönlendirir). 25 -> 5, 45 -> 15, 50 -> 10, 60 -> 15, 90 -> 15."""
    return break_minutes(focus_min, cfg)


def auto_long_break_minutes(focus_min: int, cfg: dict | None = None) -> int:
    return break_minutes(focus_min, cfg, long_break=True)


@dataclass
class FocusState:
    kind: str = "idle"           # idle | focus | break
    session_id: int | None = None
    start_ts: int = 0
    planned_s: int = 0
    long_break: bool = False


class FocusManager:
    def __init__(self, store: Store, cfg_getter):
        self.store = store
        self._cfg = cfg_getter           # callable -> focus ayarları sözlüğü
        self.state = FocusState()
        self.completed_in_row = 0
        self.last_completed_session_id: int | None = None
        self.last_focus_min: int | None = None
        self.last_done: tuple[str, int] | None = None     # son biten oturum: ("focus_done" | "break_done", bitiş anı) — Odak Köşesi "Tamamlandı" gösterir

    # -- sorgular --------------------------------------------------------------------
    @property
    def running(self) -> bool:
        return self.state.kind != "idle"

    def remaining(self, now_ts: int) -> int:
        if not self.running:
            return 0
        return max(0, self.state.start_ts + self.state.planned_s - now_ts)

    def progress(self, now_ts: int) -> float:
        if not self.running or self.state.planned_s <= 0:
            return 0.0
        return min(1.0, (now_ts - self.state.start_ts) / self.state.planned_s)

    # -- komutlar ----------------------------------------------------------------------
    def start_focus(self, now_ts: int, minutes: int | None = None, purpose: str = "") -> None:
        self._close_current(now_ts, "stopped")
        minutes = int(minutes or self._cfg()["focus_min"])
        minutes = max(1, min(minutes, 240))
        self.last_focus_min = minutes
        sid = self.store.focus_start("focus", minutes * 60, now_ts, purpose=purpose)
        self.last_completed_session_id = None
        self.state = FocusState("focus", sid, now_ts, minutes * 60)

    def start_break(self, now_ts: int, long_break: bool | None = None, minutes: int | None = None) -> None:
        self._close_current(now_ts, "stopped")
        cfg = self._cfg()
        if long_break is None:
            long_break = self.completed_in_row >= cfg["cycles"]
        if not minutes and cfg.get("break_auto_len"):
            base = int(self.last_focus_min or cfg["focus_min"])
            minutes = break_minutes(base, cfg, long_break=long_break)
        minutes = int(minutes or (cfg["long_break_min"] if long_break else cfg["short_break_min"]))
        minutes = max(1, min(minutes, 120))
        if long_break:
            self.completed_in_row = 0
        self.last_completed_session_id: int | None = None
        sid = self.store.focus_start("long_break" if long_break else "break", minutes * 60, now_ts)
        self.state = FocusState("break", sid, now_ts, minutes * 60, long_break)

    def stop(self, now_ts: int) -> None:
        self._close_current(now_ts, "stopped")

    def _close_current(self, now_ts: int, status: str) -> None:
        if self.state.session_id is not None:
            self.store.focus_end(self.state.session_id, now_ts, status)
        self.state = FocusState()

    def tick(self, now_ts: int) -> str | None:
        """Süre dolduysa 'focus_done' ya da 'break_done' döndürür."""
        if not self.running or self.remaining(now_ts) > 0:
            return None
        kind = self.state.kind
        end = self.state.start_ts + self.state.planned_s
        self.last_done = ("focus_done" if kind == "focus" else "break_done", now_ts)
        if self.state.session_id is not None:
            self.store.focus_end(self.state.session_id, end, "completed")
            if kind == "focus":
                self.last_completed_session_id = self.state.session_id
        self.state = FocusState()
        if kind == "focus":
            self.completed_in_row += 1
            if self._cfg()["auto_break"]:
                self.start_break(now_ts)
            return "focus_done"
        return "break_done"

    def resume(self, now_ts: int) -> str | None:
        """Uygulama oturum sürerken kapanıp açıldıysa oturumu sürdürür ya da sonlandırır."""
        row = self.store.focus_running()
        if not row:
            return None
        planned_end = row["start_ts"] + row["planned_s"]
        if now_ts >= planned_end:
            self.store.focus_end(row["id"], planned_end, "completed")
            return None
        kind = "focus" if row["kind"] == "focus" else "break"
        if kind == "focus":
            self.last_focus_min = max(1, int(row["planned_s"]) // 60)
        self.state = FocusState(kind, row["id"], row["start_ts"], row["planned_s"], row["kind"] == "long_break")
        return kind
