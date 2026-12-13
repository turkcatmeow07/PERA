"""Pera'nın fiziksel hareketi (saf mantık). Qt katmanı yalnızca zaman verir, çizer."""
from __future__ import annotations

import math
from dataclasses import dataclass

from .grab import FRAME as GRAB_FRAME, drag_hint, grab_kind
from .rails import (Rail, choose_adjacent_rail, find_contact_rail, find_landing_rail, gravity_step)

FOOT_RATIO = 89 / 96
SUPPORT_GRACE = 0.72
WALK_BASE = 38.0          # px/s, ölçek 1.0'da
JUMP_TIME = 0.55
GOTO_REACH = 260.0           # goto_surface: bu yatay uzaklıktan sıçranır (yalnızca bu hedef için gevşek)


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
        self._grab_off = (size / 2.0, size * 0.25)      # basış noktasının pencere içi ofseti (fiziksel px)
        self.grab_kind = "sap"                           # 'sap' (yaprak+sap) | 'body' (gövde)
        self._drag_vx = 0.0
        self._drag_idle = 0.0
        self.landed_hard = False
        self.extra_rails: list[Rail] = []                # Odak Köşesi gibi Pear'ın taramayla göremediği yüzeyler (source == "corner")
        self.goto: tuple[Rail, int] | None = None        # goto_surface hedefi: (yüzey, iniş x)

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
        self.rails = [r for r in rails if r.source != "corner"] + self.extra_rails
        if self.state in ("rest", "walk") and self.rail and self.rail.source != "corner":
            match = find_contact_rail(self.rails, foot_y=self.foot, center_x=self.cx, sprite_width=self.size,
                                      above_tolerance=40, below_tolerance=40)
            if match:
                self.rail, self.foot = match, float(match.y)   # pencere hafifçe oynadıysa onunla birlikte taşın
                self._unsupported, self._missing = 0.0, False
            else:
                self._missing = True                            # süre update() içinde birikir
        if self.state == "rest" and not self.rail:
            self.begin_fall()

    # ---- ek yüzeyler ve hedefe gitme (Tur 11, T11.5) ----------------------------------------------------
    def set_extra_rails(self, extra: list[Rail]) -> None:
        """Odak Köşesi yüzeyini verir (tarama beklemeden). Pear o yüzeydeyse widget oynayınca `surface_follow` karar verir:
        `stay` yerinde, `slide` birlikte taşınır, `drop` doğal düşüş. Mevcut ray toleransı değişmez; bu yüzey için ayrı kural."""
        from ..core import corner as geo
        prev = self.rail if (self.rail is not None and self.rail.source == "corner") else None
        self.extra_rails = list(extra)
        self.rails = [r for r in self.rails if r.source != "corner"] + self.extra_rails
        if self.goto is not None and not self.extra_rails:
            self.goto = None
        if prev is None or self.state not in ("rest", "walk"):
            return
        new = self.extra_rails[0] if self.extra_rails else None
        decision = geo.surface_follow(prev, new, bounds=self.bounds)
        if decision == "drop":
            self.begin_fall()
            return
        if decision == "slide":
            self.cx += new.left - prev.left
        self.rail, self.foot = new, float(new.y)
        self._clamp_rail_x()

    def goto_surface(self, rail: Rail, x: float) -> None:
        """Pear yürüyüp zıplayarak verilen yüzeye çıkar. Dikey sıçrama sınırı yalnızca bu hedef için gevşer; rastgele dolaşma açılmaz."""
        self.goto = (rail, int(x))

    def _goto_step(self) -> Frame | None:
        """Yerdeyken (rest) hedefe doğru bir adım: önce yatayda yaklaş, sonra zıpla. Hedef yüzeydeyse sonlanır."""
        assert self.goto is not None and self.rail is not None
        target, x = self.goto
        if self.rail.source == "corner":
            self.goto = None
            return None
        half = self.size / 2
        land = max(target.left + half + 4, min(target.right - half - 4, x)) if target.width > self.size + 8 else (target.left + target.right) / 2
        if abs(self.cx - land) > GOTO_REACH:                 # sıçrama menzilinin içine kadar yürü
            lo, hi = self.rail.left + half + 4, self.rail.right - half - 4
            side = -1 if self.cx > land else 1
            wx = land - side * GOTO_REACH * 0.7
            wx = (self.rail.left + self.rail.right) / 2 if hi < lo else max(lo, min(hi, wx))
            if abs(self.cx - wx) > 8:
                self.target_x = wx
                self.facing = 1 if wx > self.cx else -1
                self.state = "walk"
                return self.frame("walk")
        self.goto = None
        self._start_jump(target, int(land))
        return self.frame("jump_air")

    # ---- olaylar ---------------------------------------------------------------------------
    def begin_fall(self, vx: float = 0.0) -> None:
        self.state, self.rail, self.vy, self.vx = "fall", None, 0.0, vx
        self.target_x = None

    def begin_drag(self, px: float, py: float, now: float) -> None:
        """Basış noktası pencere içi ofset olarak saklanır: sürüklerken sprite = imleç − ofset (imleç tuttuğun noktada kalır,
        sıçrama yok). Nokta yaprak+sap bölgesindeyse saptan, değilse gövdeden tutma (`grab_kind`)."""
        self.state, self.rail = "drag", None
        off_x = max(0.0, min(float(self.size), px - (self.cx - self.size / 2)))
        off_y = max(0.0, min(float(self.size), py - self.top))
        self._grab_off = (off_x, off_y)
        self.grab_kind = grab_kind(off_x / self.size * GRAB_FRAME, off_y / self.size * GRAB_FRAME)
        self._drag_hist = [(now, px, py)]
        self._drag_vx, self._drag_idle = 0.0, 0.0
        self.vx = self.vy = 0.0

    def drag_to(self, px: float, py: float, now: float) -> None:
        """px, py: işaretçinin ekran konumu; sprite, basış ofseti korunarak işaretçiyle birlikte taşınır."""
        off_x, off_y = self._grab_off
        self.cx = px - off_x + self.size / 2
        self.foot = (py - off_y) + self.size * FOOT_RATIO
        self._clamp_x()
        self._drag_hist.append((now, px, py))
        self._drag_hist = [h for h in self._drag_hist if now - h[0] <= 0.12]
        first, last = self._drag_hist[0], self._drag_hist[-1]
        self._drag_vx = (last[1] - first[1]) / (last[0] - first[0]) if last[0] > first[0] else 0.0
        self._drag_idle = 0.0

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
            self._drag_idle += dt
            vx = self._drag_vx if self._drag_idle < 0.15 else 0.0       # fare durduysa eğik kare bırakılır
            return self.frame(drag_hint(self.grab_kind, vx, self.size))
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
        if self.goto is not None and self.state == "rest":
            frame = self._goto_step()
            if frame is not None:
                return frame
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
