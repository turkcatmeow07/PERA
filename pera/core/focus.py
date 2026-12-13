"""Odak ve mola oturumları."""
from __future__ import annotations

from dataclasses import dataclass

from .focusstats import DISTRACT_DEBOUNCE_S
from .session import SessionPlan, plan_session
from .sessionclock import SessionClock, session_clock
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
    move: bool = False           # oturum modunda blok arası hareket molası
    block_index: int = 0         # oturum modunda şu anki blok (0'dan)
    block_total: int = 1         # oturumdaki blok sayısı (1 = bölünmemiş)


SESSION_META_KEY = "focus_session"      # oturum planı (uygulama kapanıp açılırsa sürdürmek için); içerik/amaç metni saklanmaz


class FocusManager:
    def __init__(self, store: Store, cfg_getter):
        self.store = store
        self._cfg = cfg_getter           # callable -> focus ayarları sözlüğü
        self.state = FocusState()
        self.completed_in_row = 0
        self.last_completed_session_id: int | None = None
        self.last_focus_min: int | None = None
        self.last_done: tuple[str, int] | None = None     # son biten oturum: ("focus_done" | "break_done", bitiş anı) — Odak Köşesi "Tamamlandı" gösterir
        self._last_distract_ts: int | None = None
        self.session: SessionPlan | None = None           # oturum modu: bölünmüş oturumun planı (None = tek parça)
        self._purpose = ""

    # -- sorgular --------------------------------------------------------------------
    @property
    def running(self) -> bool:
        return self.state.kind != "idle"

    @property
    def in_session(self) -> bool:
        """Bölünmüş (hareket molalı) bir oturum sürüyor mu? Blok de, hareket molası da sayılır."""
        return self.session is not None and self.running

    def remaining(self, now_ts: int) -> int:
        if not self.running:
            return 0
        return max(0, self.state.start_ts + self.state.planned_s - now_ts)

    def clock(self, now_ts: int) -> SessionClock | None:
        """Bölünmüş oturumun sayaç değerleri (ana sayaç net kalan süre, hareket molasına kalan süre); bölünmemişte None."""
        if self.session is None or not self.running:
            return None
        return session_clock(self.session, in_move=self.state.kind == "break" and self.state.move,
                             block_index=self.state.block_index, segment_remaining_s=self.remaining(now_ts))

    def progress(self, now_ts: int) -> float:
        if not self.running or self.state.planned_s <= 0:
            return 0.0
        return min(1.0, (now_ts - self.state.start_ts) / self.state.planned_s)

    # -- komutlar ----------------------------------------------------------------------
    def start_focus(self, now_ts: int, minutes: int | None = None, purpose: str = "",
                    start_delay_s: int | None = None) -> None:
        """Odak başlatır. Hareket molası açıksa ve süre bölünüyorsa oturum modu: `minutes` net çalışma süresidir.

        `start_delay_s`: amaca ilk yazma ile Başlat arası süre (ölçülmediyse None); oturumun ilk satırına yazılır."""
        self._close_current(now_ts, "stopped")
        minutes = int(minutes or self._cfg()["focus_min"])
        minutes = max(1, min(minutes, 240))
        self.last_focus_min = minutes
        self.last_completed_session_id = None
        plan = plan_session(minutes, self._cfg())
        if plan.split:
            self.session, self._purpose = plan, purpose
            self._start_block(now_ts, 0, start_delay_s)
            return
        sid = self.store.focus_start("focus", minutes * 60, now_ts, purpose=purpose, start_delay_s=start_delay_s)
        self.state = FocusState("focus", sid, now_ts, minutes * 60)

    def record_distraction(self, now_ts: int) -> int | None:
        """"Dağıldım" beyanı (kullanıcının dokunuşu; Pera dağılmayı ölçemez). Odak sürerken geçerli; süren bloğun satırına yazılır.

        Dönüş: bu bloktaki beyan sayısı; odakta değilse ya da 5 sn içinde ikinci dokunuşsa None (tek sayılır)."""
        if not (self.running and self.state.kind == "focus"):
            return None
        if self._last_distract_ts is not None and 0 <= now_ts - self._last_distract_ts < DISTRACT_DEBOUNCE_S:
            return None
        self._last_distract_ts = now_ts
        elapsed = max(0, now_ts - self.state.start_ts)
        return self.store.focus_distraction(self.state.session_id, elapsed)

    def skip_move_break(self, now_ts: int) -> bool:
        """Hareket molasını atlayıp sıradaki bloğu başlatır. Hareket molası yoksa False."""
        if not (self.session and self.state.kind == "break" and self.state.move):
            return False
        self.store.focus_end(self.state.session_id, now_ts, "stopped")
        self.last_done = ("move_done", now_ts)
        self._start_block(now_ts, self.state.block_index + 1)
        return True

    # -- oturum modu iç işleri ------------------------------------------------------------------
    def _start_block(self, now_ts: int, index: int, start_delay_s: int | None = None) -> None:
        plan = self.session
        last = index >= len(plan.blocks) - 1
        sid = self.store.focus_start("focus" if last else "focus_part", plan.blocks[index] * 60, now_ts, purpose=self._purpose,
                                     start_delay_s=start_delay_s)
        self.state = FocusState("focus", sid, now_ts, plan.blocks[index] * 60, block_index=index, block_total=len(plan.blocks))
        self._save_session("block")

    def _start_move_break(self, now_ts: int, index: int) -> None:
        plan = self.session
        sid = self.store.focus_start("break", plan.move_break_min * 60, now_ts)
        self.state = FocusState("break", sid, now_ts, plan.move_break_min * 60, move=True,
                                block_index=index, block_total=len(plan.blocks))
        self._save_session("move")

    def _save_session(self, phase: str) -> None:
        plan = self.session
        self.store.set_json(SESSION_META_KEY, {
            "blocks": list(plan.blocks), "move": plan.move_break_min, "final": plan.final_break_min,
            "index": self.state.block_index, "phase": phase, "row": self.state.session_id})

    def _drop_session(self) -> None:
        if self.session is not None or self.store.get_meta(SESSION_META_KEY) is not None:
            self.store.set_meta(SESSION_META_KEY, "")
        self.session, self._purpose = None, ""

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
        self._drop_session()            # durdurma ya da elle mola/yeni odak: bölünmüş oturum biter (varsayım, 08 §7)

    def tick(self, now_ts: int) -> str | None:
        """Süre dolduysa 'focus_done' / 'break_done' döndürür. Oturum modunda ara geçişler:
        'block_done' (blok bitti, hareket molası başladı) ve 'move_done' (hareket molası bitti, sıradaki blok başladı)."""
        if not self.running or self.remaining(now_ts) > 0:
            return None
        kind = self.state.kind
        end = self.state.start_ts + self.state.planned_s
        if self.session is not None:
            index, total = self.state.block_index, self.state.block_total
            if kind == "break" and self.state.move:
                self.store.focus_end(self.state.session_id, end, "completed")
                self.last_done = ("move_done", now_ts)
                self._start_block(now_ts, index + 1)
                return "move_done"
            if kind == "focus" and index < total - 1:
                self.store.focus_end(self.state.session_id, end, "completed")
                self.last_done = ("block_done", now_ts)
                self._start_move_break(now_ts, index)
                return "block_done"
        self.last_done = ("focus_done" if kind == "focus" else "break_done", now_ts)
        if self.state.session_id is not None:
            self.store.focus_end(self.state.session_id, end, "completed")
            if kind == "focus":
                self.last_completed_session_id = self.state.session_id
        self.state = FocusState()
        self._drop_session()
        if kind == "focus":
            self.completed_in_row += 1          # bölünmüş oturum da tek odak turu sayılır
            if self._cfg()["auto_break"]:
                self.start_break(now_ts)
            return "focus_done"
        return "break_done"

    def resume(self, now_ts: int) -> str | None:
        """Uygulama oturum sürerken kapanıp açıldıysa oturumu sürdürür ya da sonlandırır.

        Bölünmüş oturumda: süren satır oturum kaydındaki satırsa blok/hareket molası kaldığı yerden sürer; süresi
        dolmuşsa oturum sessizce biter (bir sonraki bloğa kendiliğinden geçilmez)."""
        row = self.store.focus_running()
        if not row:
            self._drop_session()
            return None
        planned_end = row["start_ts"] + row["planned_s"]
        if now_ts >= planned_end:
            self.store.focus_end(row["id"], planned_end, "completed")
            self._drop_session()
            return None
        kind = "focus" if row["kind"] in ("focus", "focus_part") else "break"
        saved = self._load_session(row["id"])
        if kind == "focus":
            self.last_focus_min = max(1, int(row["planned_s"]) // 60)
        if saved is not None:
            plan, index, phase = saved
            self.session = plan
            self.last_focus_min = plan.total_focus_min
            self.state = FocusState(kind, row["id"], row["start_ts"], row["planned_s"], False, phase == "move",
                                    index, len(plan.blocks))
            return kind
        self.state = FocusState(kind, row["id"], row["start_ts"], row["planned_s"], row["kind"] == "long_break")
        return kind

    def _load_session(self, row_id: int) -> tuple[SessionPlan, int, str] | None:
        """Kaydedilmiş oturum planı, yalnızca süren satıra aitse ve geçerliyse döner."""
        try:
            data = self.store.get_json(SESSION_META_KEY)
            if not isinstance(data, dict) or int(data["row"]) != int(row_id):
                return None
            blocks = tuple(int(b) for b in data["blocks"])
            index, phase = int(data["index"]), str(data["phase"])
            if len(blocks) < 2 or any(not 1 <= b <= 240 for b in blocks) or not 0 <= index < len(blocks) or phase not in ("block", "move"):
                return None
            move, final = int(data["move"]), int(data["final"])
            return SessionPlan(blocks, max(1, min(move, 10)), max(1, min(final, 120))), index, phase
        except (TypeError, ValueError, KeyError):
            return None
