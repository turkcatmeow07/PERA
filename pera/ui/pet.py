"""Maskot penceresi: şeffaf, tıklanabilir, odak çalmayan. Fizik pera.mascot.body'dedir."""
from __future__ import annotations

import json
import os
import time
from collections import OrderedDict

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtGui import QGuiApplication, QPainter, QPixmap, QTransform
from PySide6.QtWidgets import QWidget

from ..core.clock import now_local
from ..logs import get_logger
from ..mascot import desktop
from ..mascot.body import PetBody
from ..mascot.logic import CUES, choose_ambient, rest_animation, transition
from ..paths import resource_path

log = get_logger("pet")
BASE_PX = 132
FRAME = 96
SPEED = {"slow": 0.7, "normal": 1.0, "fast": 1.45}
HINT_ANIM = {"walk": "walk", "dragged": "dragged", "fall": "fall", "thrown": "thrown", "jump_air": "jump_air",
             "land_soft": "land_soft", "land_hard": "land_hard"}


def _cursor_pos() -> tuple[int, int] | None:
    if os.name != "nt":
        return None
    try:
        import ctypes
        from ctypes import wintypes
        pt = wintypes.POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
        return pt.x, pt.y
    except Exception:
        return None


class SpriteBank:
    """Şerit PNG'lerden kareleri yükler (en yakın komşu ölçekleme, küçük LRU önbellek)."""

    def __init__(self) -> None:
        base = resource_path("assets/pear/sprites")
        manifest_path = base / "manifest.json"
        if not manifest_path.is_file():
            raise FileNotFoundError(f"Pear animasyon manifesti bulunamadı: {manifest_path}")
        with manifest_path.open("r", encoding="utf-8") as fh:
            payload = json.load(fh)
        self.manifest = payload.get("anims") if isinstance(payload, dict) else None
        if not isinstance(self.manifest, dict) or "idle" not in self.manifest:
            raise ValueError("Pear animasyon manifesti geçersiz veya idle animasyonu eksik.")
        missing = [name for name in self.manifest if not (base / f"{name}.png").is_file()]
        if missing:
            raise FileNotFoundError("Pear animasyon dosyaları eksik: " + ", ".join(missing[:5]))
        self.base = base
        self.cache: OrderedDict[tuple, list[QPixmap]] = OrderedDict()

    def has(self, name: str) -> bool:
        return name in self.manifest

    def info(self, name: str) -> dict:
        return self.manifest[name]

    def frames(self, name: str, size: int, mirrored: bool, dpr: float) -> list[QPixmap]:
        key = (name, size, mirrored, round(dpr, 2))
        if key in self.cache:
            self.cache.move_to_end(key)
            return self.cache[key]
        meta = self.manifest[name]
        sprite_path = self.base / f"{name}.png"
        strip = QPixmap(str(sprite_path))
        if strip.isNull():
            raise OSError(f"Pear animasyonu yüklenemedi: {sprite_path.name}")
        expected = int(self.manifest[name]["frames"]) * FRAME
        if strip.width() < expected or strip.height() < FRAME:
            raise ValueError(f"Pear animasyonu bozuk: {sprite_path.name} ({strip.width()}x{strip.height()})")
        out: list[QPixmap] = []
        for i in range(int(meta["frames"])):
            frame = strip.copy(i * FRAME, 0, FRAME, FRAME)
            if mirrored:
                frame = frame.transformed(QTransform().scale(-1, 1))
            frame = frame.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation)
            frame.setDevicePixelRatio(dpr)
            out.append(frame)
        self.cache[key] = out
        while len(self.cache) > 4:
            self.cache.popitem(last=False)
        return out


class PetWindow(QWidget):
    failed = Signal(str)

    def __init__(self, brain, settings):
        flags = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                 | Qt.WindowType.WindowDoesNotAcceptFocus)
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.brain, self.settings = brain, settings
        self.bank = SpriteBank()
        self.body: PetBody | None = None
        self.areas: list[tuple[int, int, int, int]] = []
        self._anim = "idle"
        self._anim_started = time.monotonic()
        self._mirrored = False
        self._cue: list[str] = []
        self._cue_name: str | None = None
        self._prev_mode: str | None = None
        self._last_t = time.monotonic()
        self._rail_t = 0.0
        self._screen_t = 0.0
        self._last_place: tuple[int, int] | None = None
        self._last_draw_key: tuple | None = None
        self._ambient = choose_ambient({})
        self._ctx_t = 0.0
        self._fullscreen = False
        self._dragging = False
        self._pix: QPixmap | None = None
        self._phys = BASE_PX
        self.timer = QTimer(self)
        self.timer.setInterval(80)  # 12.5 FPS; sprite temposuyla uyumlu, daha az CPU uyandırması
        self.timer.timeout.connect(self._tick)

    # ---- yaşam döngüsü -----------------------------------------------------------------------
    def start(self) -> None:
        self._setup()
        self.show()
        self.timer.start()

    def stop(self) -> None:
        self.timer.stop()
        self.hide()

    def apply_settings(self) -> None:
        if self.body is not None:
            self._resize_for_scale()

    def cue(self, name: str) -> None:
        for anim in CUES.get(name, ()):
            if self.bank.has(anim):
                self._cue.append(anim)

    def _setup(self) -> None:
        self.areas = desktop.monitor_work_areas()
        if not self.areas:
            screen = self.screen() or QGuiApplication.primaryScreen()
            if screen is None:
                raise RuntimeError("Windows ekran çalışma alanı alınamadı; bir ekran algılanmadı.")
            geo = screen.availableGeometry()
            dpr = self.devicePixelRatioF()
            self.areas = [(int(geo.left() * dpr), int(geo.top() * dpr), int(geo.right() * dpr), int(geo.bottom() * dpr))]
        bounds = self._bounds()
        self._phys = self._phys_size()
        self.body = PetBody(self._phys, bounds)
        s = self.settings.get("mascot")
        floor = desktop.floor_rails(self.areas)
        self.body.set_rails(floor)
        first = max(self.areas, key=lambda a: a[2] - a[0])
        self.body.cx = float(s["x"] if s["x"] is not None else first[2] - 220)
        self.body.foot = float(first[1] + 50)
        self._resize_for_scale()

    def _bounds(self) -> tuple[int, int, int, int]:
        return (min(a[0] for a in self.areas), min(a[1] for a in self.areas),
                max(a[2] for a in self.areas), max(a[3] for a in self.areas))

    def _phys_size(self) -> int:
        return max(64, int(round(BASE_PX * float(self.settings.get("mascot", "scale")) * self.devicePixelRatioF())))

    def _resize_for_scale(self) -> None:
        self._phys = self._phys_size()
        if self.body:
            self.body.set_size(self._phys)
        dpr = self.devicePixelRatioF()
        logical = int(round(self._phys / dpr))
        self.setFixedSize(logical, logical)

    # ---- zaman adımı -----------------------------------------------------------------------------
    def _tick(self) -> None:
        if self.body is None:
            return
        try:
            self._step()
        except Exception as exc:
            log.exception("maskot adımı başarısız; animasyon durduruldu")
            self.timer.stop()
            self.failed.emit(f"{type(exc).__name__}: {exc}")

    def _step(self) -> None:
        now = time.monotonic()
        dt = max(0.001, now - self._last_t)
        self._last_t = now
        if now - self._ctx_t > 3.0:
            self._ctx_t = now
            context = self.brain.mascot_context()
            self._ambient = choose_ambient(context)
            self._fullscreen = bool(context.get("fullscreen"))
        cfg = self.settings.get("mascot")
        if cfg.get("hide_fullscreen", True) and self._fullscreen:
            if self.isVisible():
                self.hide()
            return
        elif not self.isVisible():
            self.show()
        reduce = self.settings.get("ui", "reduce_motion")
        speed = SPEED[cfg["speed"]] * self._ambient.speed
        wander = cfg["wander"] and self._ambient.wander and not reduce
        # EnumWindows/DWM taraması pahalıdır. Yalnızca gerçekten dolaşacaksa
        # pencere yüzeylerini ara; sakin durumda ekran geometrisini seyrek yenile.
        scan_interval = 2.5 if wander else 8.0
        if now - self._rail_t > scan_interval:
            self._rail_t = now
            if now - self._screen_t > 8.0:
                self.areas = desktop.monitor_work_areas() or self.areas
                self.body.set_bounds(self._bounds())
                self._screen_t = now
            rails = desktop.floor_rails(self.areas)
            if wander:
                ignored = {int(self.winId())}
                rails += desktop.window_rails(self.areas, ignored)
            self.body.set_rails(rails)
        frame = self.body.update(dt, wander=wander, speed=speed, reduced_motion=reduce)
        place = (int(round(frame.x)), int(round(frame.y)))
        if self._last_place != place:
            self._place(*place)
            self._last_place = place
        mirrored = frame.mirrored
        name = HINT_ANIM.get(frame.hint) if frame.hint else None
        if name is None:
            name = self._rest_name()
        if not self.bank.has(name):
            name = "idle"
        if name != self._anim or mirrored != self._mirrored:
            self._anim, self._mirrored, self._anim_started = name, mirrored, now
        meta = self.bank.info(self._anim)
        n = int(meta["frames"])
        fps = float(meta.get("fps", 12))
        index = int((now - self._anim_started) * fps)
        one_shot = self._cue_name == self._anim or not meta.get("loop", True)
        if one_shot:
            if (now - self._anim_started) * fps >= n and self._cue_name == self._anim:
                self._cue_name = None
            index = min(index, n - 1)
        else:
            index %= n
        frames = self.bank.frames(self._anim, self._phys, self._mirrored, self.devicePixelRatioF())
        draw_key = (self._anim, self._mirrored, min(index, len(frames) - 1), self._phys)
        if draw_key != self._last_draw_key:
            self._pix = frames[min(index, len(frames) - 1)]
            self._last_draw_key = draw_key
            self.update()

    def _rest_name(self) -> str:
        if self._cue and self._cue_name is None:
            self._cue_name = self._cue.pop(0)
            self._anim_started = time.monotonic()
        if self._cue_name:
            return self._cue_name
        mode = self._ambient.mode
        change = transition(self._prev_mode, mode)
        self._prev_mode = mode
        if change and self.bank.has(change):
            self._cue_name = change
            return change
        return rest_animation(self._ambient, now_local().hour * 60 + now_local().minute)

    def _place(self, x: int, y: int) -> None:
        if os.name == "nt":
            try:
                import ctypes
                from ctypes import wintypes
                user32 = ctypes.windll.user32
                user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                                ctypes.c_int, ctypes.c_int, wintypes.UINT]
                # HWND_TOPMOST=-1, SWP_NOSIZE|SWP_NOACTIVATE = 0x0001|0x0010
                user32.SetWindowPos(int(self.winId()), -1, int(x), int(y), 0, 0, 0x0011)
                return
            except Exception:
                pass
        dpr = self.devicePixelRatioF()
        self.move(int(x / dpr), int(y / dpr))

    # ---- çizim ve fare ---------------------------------------------------------------------------
    def paintEvent(self, _e) -> None:
        if self._pix is None:
            return
        p = QPainter(self)
        p.drawPixmap(0, 0, self._pix)

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton and self.body:
            pos = _cursor_pos() or (int(e.globalPosition().x() * self.devicePixelRatioF()),
                                    int(e.globalPosition().y() * self.devicePixelRatioF()))
            self._dragging = True
            self._press = (pos, time.monotonic())
            self.body.begin_drag(pos[0], pos[1], time.monotonic())

    def mouseMoveEvent(self, e) -> None:
        if self._dragging and self.body:
            pos = _cursor_pos() or (int(e.globalPosition().x() * self.devicePixelRatioF()),
                                    int(e.globalPosition().y() * self.devicePixelRatioF()))
            self.body.drag_to(pos[0], pos[1], time.monotonic())

    def mouseReleaseEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton and self._dragging and self.body:
            self._dragging = False
            (px, py), t0 = self._press
            pos = _cursor_pos() or (px, py)
            moved = abs(pos[0] - px) + abs(pos[1] - py)
            self.body.release(time.monotonic())
            if moved < 6 and time.monotonic() - t0 < 0.4:
                for anim in ("poke", "petted"):
                    if self.bank.has(anim):
                        self._cue.append(anim)
                        break
            self.settings.set("mascot", "x", int(self.body.cx))
