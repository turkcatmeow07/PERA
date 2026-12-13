"""Hareket motoru (K-41, saf mantık: Qt yok, saat dışarıdan): hareket seviyeleri, yaylar ve yumuşatma eğrileri.

Premium his az taşmadan gelir: üç hazır yay ayarı vardır ve hiçbiri belirgin sıçramaz. Arayüz yalnızca bu fonksiyonların
çıktısını çizer; böylece hareket Linux'ta sayılarla sınanır (akıcılığın gözle kararı Windows'ta verilir).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

LEVELS = ("full", "calm", "off")
LEVEL_NAMES = {"full": "Tam", "calm": "Sakin", "off": "Kapalı"}


def level(ui_cfg: dict) -> str:
    """Ayarlardaki `ui` bölümünden hareket seviyesi. Tam: azaltma kapalı; Sakin: azaltma açık, geçişler açık; Kapalı: ikisi de kapalı."""
    if not ui_cfg.get("reduce_motion", False):
        return "full"
    return "calm" if ui_cfg.get("transitions", True) else "off"


def settings_for(name: str) -> dict:
    """Seviyeyi ayar değerlerine çevirir (`ui.reduce_motion`, `ui.transitions`)."""
    if name == "full":
        return {"reduce_motion": False, "transitions": True}
    if name == "calm":
        return {"reduce_motion": True, "transitions": True}
    return {"reduce_motion": True, "transitions": False}


def transitions_on(ui_cfg: dict) -> bool:
    """Sayfa geçişi gibi arayüz animasyonları oynasın mı."""
    return bool(ui_cfg.get("transitions", True))


def duration_ms(base_ms: int, ui_cfg: dict) -> int:
    """Seviyeye göre süre: Tam = olduğu gibi, Sakin = yarısı (kısa solma), Kapalı = 0 (anlık)."""
    lv = level(ui_cfg)
    if lv == "off" or not transitions_on(ui_cfg):
        return 0
    return int(base_ms * (0.5 if lv == "calm" else 1.0))


# ---- Yumuşatma eğrileri -----------------------------------------------------------------------------------
def clamp01(x: float) -> float:
    return 0.0 if x < 0.0 else 1.0 if x > 1.0 else x


def ease_out_cubic(t: float) -> float:
    t = clamp01(t)
    return 1.0 - (1.0 - t) ** 3


def ease_in_out_cubic(t: float) -> float:
    t = clamp01(t)
    return 4 * t ** 3 if t < 0.5 else 1.0 - (-2 * t + 2) ** 3 / 2


# ---- Yay fiziği -------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class SpringPreset:
    stiffness: float        # k
    damping_ratio: float    # 1 = kritik sönüm (taşma yok), <1 hafif taşar
    name: str = ""


CALM = SpringPreset(170.0, 1.0, "sakin")       # taşmaz; menü göstergesi, sayfa geçişi
NORMAL = SpringPreset(260.0, 0.92, "normal")   # çok hafif taşar (%1'in altı); pencere yapışması, boyut değişimi
LIVELY = SpringPreset(380.0, 0.78, "canlı")    # hissedilir ama küçük taşma; yalnızca küçük, oyunbaz öğeler (Pear odağı dışında)


class Spring:
    """Tek boyutlu, deterministik yay (yarı örtük Euler, küçük alt adımlarla kararlı). `step(dt)` sn cinsinden ilerletir."""

    def __init__(self, value: float, preset: SpringPreset = NORMAL):
        self.value = float(value)
        self.target = float(value)
        self.velocity = 0.0
        self.preset = preset

    def set_target(self, target: float) -> None:
        self.target = float(target)

    def snap(self, value: float | None = None) -> None:
        """Hareketi azalt: hedefe anında geç."""
        self.value = self.target if value is None else float(value)
        self.target = self.value if value is not None else self.target
        self.velocity = 0.0

    @property
    def settled(self) -> bool:
        return abs(self.target - self.value) < 0.001 and abs(self.velocity) < 0.01

    def step(self, dt: float) -> float:
        dt = max(0.0, min(dt, 0.1))                          # uzun duraksamada patlamasın
        k = self.preset.stiffness
        c = 2.0 * self.preset.damping_ratio * math.sqrt(k)  # kütle 1
        n = max(1, int(dt / 0.004))
        h = dt / n
        for _ in range(n):
            accel = -k * (self.value - self.target) - c * self.velocity
            self.velocity += accel * h
            self.value += self.velocity * h
        if self.settled:
            self.value, self.velocity = self.target, 0.0
        return self.value


def overshoot_ratio(preset: SpringPreset, dt: float = 1 / 120, seconds: float = 3.0) -> float:
    """0'dan 1'e giden yayın hedefi aştığı oran (0 = hiç aşmaz). Test ve ayar için."""
    spring = Spring(0.0, preset)
    spring.set_target(1.0)
    peak = 0.0
    for _ in range(int(seconds / dt)):
        peak = max(peak, spring.step(dt))
    return max(0.0, peak - 1.0)


def settle_time(preset: SpringPreset, dt: float = 1 / 120, limit: float = 3.0) -> float:
    """Yayın hedefe oturma süresi (sn)."""
    spring = Spring(0.0, preset)
    spring.set_target(1.0)
    t = 0.0
    while t < limit:
        spring.step(dt)
        t += dt
        if spring.settled:
            return t
    return limit
