"""Oturum modu: uzun odağı hareket molalı bloklara böler (K-21, `context/08_OTURUM_MODU.md`).

Saf mantık: Qt yok, saat yok. `T` net çalışma süresidir; hareket molasında sayaç durur, `T`'ye girmez.
Süreler ayarlanabilir varsayılandır, tıbbi kural değildir; Pera hareketi ölçemez (metinlerde "yaptın" denmez).
"""
from __future__ import annotations

from dataclasses import dataclass

BLOCK_DEFAULT, BLOCK_MIN, BLOCK_MAX = 30, 15, 45          # blok hedefi (dk) varsayılan / ayar sınırı
MIN_BLOCK = 15                                              # hiçbir blok bundan kısa olmaz
LIGHT_MIN, FULL_MIN = 2, 5                                  # hafif / tam hareket molası (dk)
LIGHT_UPTO_DEFAULT = 45                                     # T bu değere kadar hafif (2 dk) mola


@dataclass(frozen=True)
class SessionPlan:
    blocks: tuple[int, ...]       # net çalışma blokları (dk)
    move_break_min: int           # blok arası hareket molası (dk); blok tek ise 0
    final_break_min: int          # oturum sonu mola (K-03)

    @property
    def move_breaks(self) -> int:
        return max(0, len(self.blocks) - 1)

    @property
    def total_focus_min(self) -> int:
        return sum(self.blocks)

    @property
    def wall_min(self) -> int:
        """Duvar saati süresi: T + n·M + son mola."""
        return self.total_focus_min + self.move_breaks * self.move_break_min + self.final_break_min

    @property
    def split(self) -> bool:
        return len(self.blocks) > 1


def plan_session(total_min: int, cfg: dict | None = None) -> SessionPlan:
    """`cfg`: focus ayarları (`move_break`, `move_block_min`, `move_break_min`, `move_light_upto_min` + mola ayarları).

    Hareket molası kapalıysa tek blok (eski davranış); son mola her durumda K-03'ten gelir.
    """
    from .focus import break_minutes        # döngüsel içe aktarmayı önler (focus.py bu modülü kullanır)
    cfg = cfg or {}
    total = max(1, int(total_min))
    final = break_minutes(total, cfg)
    if not cfg.get("move_break", True):
        return SessionPlan((total,), 0, final)
    block = _clamp(cfg.get("move_block_min"), BLOCK_MIN, BLOCK_MAX, BLOCK_DEFAULT)
    n = max(0, -(-total // block) - 1)                      # ceil(T/B) - 1
    while n > 0 and total / (n + 1) < MIN_BLOCK:
        n -= 1
    if n == 0:
        return SessionPlan((total,), 0, final)
    manual = _clamp(cfg.get("move_break_min"), 0, 10, 0)
    light_upto = _clamp(cfg.get("move_light_upto_min"), 15, 120, LIGHT_UPTO_DEFAULT)
    move = manual or (LIGHT_MIN if total <= light_upto else FULL_MIN)
    k = n + 1
    blocks = tuple(total // k + (1 if i < total % k else 0) for i in range(k))
    return SessionPlan(blocks, move, final)


def preview_text(plan: SessionPlan) -> str:
    """Odak sayfası önizlemesi: "90 dk → 3 × 30 dk, 2 hareket molası (5 dk), sonda 15 dk mola"."""
    total = plan.total_focus_min
    if not plan.split:
        return f"{total} dk tek parça, sonda {plan.final_break_min} dk mola."
    blocks = plan.blocks
    parts = f"{len(blocks)} × {blocks[0]} dk" if len(set(blocks)) == 1 else " + ".join(str(b) for b in blocks) + " dk"
    return (f"{total} dk → {parts}, {plan.move_breaks} hareket molası ({plan.move_break_min} dk), "
            f"sonda {plan.final_break_min} dk mola. Toplam {plan.wall_min} dk.")


def _clamp(value, lo: int, hi: int, default: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, number))
