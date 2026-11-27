"""Pera'nın fiziksel hareketi (saf mantık). Qt katmanı yalnızca zaman verir, çizer."""
from __future__ import annotations

import math
from dataclasses import dataclass

from .rails import (Rail, choose_adjacent_rail, find_contact_rail, find_landing_rail, gravity_step)

FOOT_RATIO = 89 / 96
SUPPORT_GRACE = 0.72
WALK_BASE = 38.0          # px/s, ölçek 1.0'da
JUMP_TIME = 0.55


@dataclass
class Frame:
    x: int                # pencerenin sol üstü (fiziksel piksel)
    y: int
    hint: str | None      # None: dinlenme animasyonunu çağıran seçsin
    mirrored: bool


class PetBody:
    def __init__(self, size: int, bounds: tuple[int, int, int, int]):
        self.size = int(size)
        self.bounds = bounds                       # (sol, üst, sağ, alt) sanal ekran
        self.cx = float(bounds[0] + (bounds[2] - bounds[0]) // 2)
        self.foot = float(bounds[1])
        self.vy = 0.0
        self.vx = 0.0
        self.state = "fall"
        self.facing = 1
        self.rail: Rail | None = None
        self.rails: list[Rail] = []
        self.target_x: float | None = None
        self._rest_left = 3.0
        self._unsupported = 0.0
        self._missing = False
        self._actions = 0
        self._jump: tuple[float, float, float, float, Rail] | None = None
        self._jump_t = 0.0
        self._drag_hist: list[tuple[float, float, float]] = []
        self.landed_hard = False

    # ---- yardımcılar ---------------------------------------------------------------
    @property
    def top(self) -> float:
        return self.foot - self.size * FOOT_RATIO

    def frame(self, hint: str | None = None) -> Frame:
        return Frame(int(round(self.cx - self.size / 2)), int(round(self.top)), hint, self.facing < 0)

    def _clamp_x(self) -> None:
        lo, hi = self.bounds[0] + self.size / 2, self.bounds[2] - self.size / 2
        self.cx = max(lo, min(hi, self.cx))

    def set_bounds(self, bounds: tuple[int, int, int, int]) -> None:
        self.bounds = bounds
        self._clamp_x()

    def set_size(self, size: int) -> None:
        self.size = int(size)

    def place_on(self, rail: Rail, cx: float) -> None:
        self.rail, self.cx, self.foot = rail, cx, float(rail.y)
        self.state, self.vy, self.vx = "rest", 0.0, 0.0
        self._clamp_rail_x()
        self._rest_left = 2.0

    def _clamp_rail_x(self) -> None:
        if self.rail:
            half = self.size / 2
            lo, hi = self.rail.left + half + 4, self.rail.right - half - 4
            self.cx = (self.rail.left + self.rail.right) / 2 if hi < lo else max(lo, min(hi, self.cx))
        self._clamp_x()

    # ---- raylar güncellendiğinde --------------------------------------------------------
    def set_rails(self, rails: list[Rail]) -> None:
        self.rails = list(rails)
        if self.state in ("rest", "walk") and self.rail:
            match = find_contact_rail(self.rails, foot_y=self.foot, center_x=self.cx, sprite_width=self.size,
                                      above_tolerance=40, below_tolerance=40)
            if match:
                self.rail, self.foot = match, float(match.y)   # pencere hafifçe oynadıysa onunla birlikte taşın
                self._unsupported, self._missing = 0.0, False
            else:
                self._missing = True                            # süre update() içinde birikir
        if self.state == "rest" and not self.rail:
            self.begin_fall()

    # ---- olaylar ---------------------------------------------------------------------------
    def begin_fall(self, vx: float = 0.0) -> None:
        self.state, self.rail, self.vy, self.vx = "fall", None, 0.0, vx
        self.target_x = None

    def begin_drag(self, px: float, py: float, now: float) -> None:
        self.state, self.rail = "drag", None
        self._drag_hist = [(now, px, py)]
        self.vx = self.vy = 0.0

    def drag_to(self, px: float, py: float, now: float) -> None:
        """px, py: işaretçinin ekran konumu; Pera işaretçiye göre ortalanır."""
        self.cx, self.foot = px, py + self.size * 0.25
        self._clamp_x()
        self._drag_hist.append((now, px, py))
        self._drag_hist = [h for h in self._drag_hist if now - h[0] <= 0.12]

    def release(self, now: float) -> str:
        """Bırakma: ayaklar yüzeye yakınsa konar, değilse savrulup düşer. 'land' | 'throw'."""
        hist = self._drag_hist
        vx = vy = 0.0
        if len(hist) >= 2 and hist[-1][0] > hist[0][0]:
            span = hist[-1][0] - hist[0][0]
            vx, vy = (hist[-1][1] - hist[0][1]) / span, (hist[-1][2] - hist[0][2]) / span
        contact = find_contact_rail(self.rails, foot_y=self.foot, center_x=self.cx, sprite_width=self.size)
        if contact and abs(vx) < 400 and abs(vy) < 400:
            self.place_on(contact, self.cx)
            return "land"
        self.begin_fall(max(-900.0, min(900.0, vx)))
        self.vy = max(0.0, min(900.0, vy))
        return "throw"

    # ---- zaman adımı ---------------------------------------------------------------------------
    def update(self, dt: float, *, wander: bool, speed: float, reduced_motion: bool = False) -> Frame:
        dt = max(0.0, min(0.1, dt))
        self.landed_hard = False
        if self.state == "fall":
            return self._fall(dt)
        if self.state == "drag":
            return self.frame("dragged")
        if self.state == "jump":
            return self._jumping(dt)
        if self.rail is None:
            self.begin_fall()
            return self._fall(dt)
        if self._missing:
            self._unsupported += dt
            if self._unsupported >= SUPPORT_GRACE:
                self._missing, self._unsupported = False, 0.0
                self.begin_fall()
                return self._fall(dt)
        if self.state == "walk":
            return self._walk(dt, speed)
        self._rest_left -= dt
        if self._rest_left <= 0 and wander and not reduced_motion and speed > 0:
            self._choose_action()
        return self.frame(None)

    def _choose_action(self) -> None:
        self._actions += 1
        assert self.rail is not None
        if self._actions % 3 == 0:
            hop = choose_adjacent_rail(self.rail, self.rails, center_x=int(self.cx), sprite_width=self.size)
            if hop:
                self._start_jump(*hop)
                return
        half = self.size / 2
        lo, hi = self.rail.left + half + 4, self.rail.right - half - 4
        if hi - lo < 30:
            self._rest_left = 6.0
            return
        # Ray boyunca sırayla ileri-geri: hedef, bulunulan yarının karşısında
        mid = (lo + hi) / 2
        target = hi - 0.15 * (hi - lo) if self.cx < mid else lo + 0.15 * (hi - lo)
        if abs(target - self.cx) < 40:
            target = lo if self.cx > mid else hi
        self.target_x = target
        self.facing = 1 if target > self.cx else -1
        self.state = "walk"

    def _walk(self, dt: float, speed: float) -> Frame:
        assert self.rail is not None and self.target_x is not None
        step = WALK_BASE * (self.size / 132.0) * max(0.2, speed) * dt
        if abs(self.target_x - self.cx) <= step:
            self.cx = self.target_x
            self.state, self.target_x = "rest", None
            self._rest_left = 5.0 + (self._actions % 3) * 2.0
            self.foot = float(self.rail.y)
            return self.frame(None)
        self.cx += math.copysign(step, self.target_x - self.cx)
        self._clamp_rail_x()
        self.foot = float(self.rail.y)
        return self.frame("walk")

    def _start_jump(self, rail: Rail, landing_x: int) -> None:
        self._jump = (self.cx, self.foot, float(landing_x), float(rail.y), rail)
        self._jump_t = 0.0
        self.state = "jump"
        self.facing = 1 if landing_x > self.cx else -1

    def _jumping(self, dt: float) -> Frame:
        assert self._jump is not None
        x0, y0, x1, y1, rail = self._jump
        self._jump_t += dt
        t = min(1.0, self._jump_t / JUMP_TIME)
        self.cx = x0 + (x1 - x0) * t
        arc = 4 * t * (1 - t) * (60 + abs(y1 - y0) * 0.3)
        self.foot = y0 + (y1 - y0) * t - arc
        if t >= 1.0:
            self.place_on(rail, x1)
            self._jump = None
            return self.frame("land_soft")
        return self.frame("jump_air")

    def _fall(self, dt: float) -> Frame:
        prev = self.foot
        self.vy, drop = gravity_step(self.vy, dt)
        self.cx += self.vx * dt
        self.vx *= math.exp(-2.1 * dt)
        self._clamp_x()
        self.foot = prev + drop
        landing = find_landing_rail(self.rails, previous_foot_y=prev, next_foot_y=self.foot,
                                    center_x=self.cx, sprite_width=self.size)
        floor = self.bounds[3]
        if landing is None and self.foot >= floor:
            landing = Rail(self.bounds[0], self.bounds[2], floor, "floor")
        if landing:
            self.landed_hard = self.vy > 700
            self.place_on(landing, self.cx)
            return self.frame("land_hard" if self.landed_hard else "land_soft")
        return self.frame("thrown" if abs(self.vx) > 250 else "fall")
