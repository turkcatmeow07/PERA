"""Maskot penceresi: şeffaf, tıklanabilir, odak çalmayan. Fizik pera.mascot.body'dedir."""
from __future__ import annotations

import dataclasses
import json
import os
import time
from collections import OrderedDict, deque

from PySide6.QtCore import QRect, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPixmap, QRegion, QTransform
from PySide6.QtWidgets import QWidget

from ..core.clock import now_local
from ..logs import get_logger
from ..mascot import desktop, fullscreen, ritual
from ..mascot.body import PetBody
from ..mascot.logic import CUES, EXERCISE_COOLDOWN_S, choose_ambient, rest_animation, step_interval_ms, transition
from ..mascot.reactions import GATED, ReactionGate, TapTracker, cue_for_taps
from ..paths import resource_path

log = get_logger("pet")
BASE_PX = 132
FRAME = 96
SPEED = {"slow": 0.7, "normal": 1.0, "fast": 1.45}
HINT_ANIM = {"walk": "walk", "dragged": "dragged", "fall": "fall", "thrown": "thrown", "jump_air": "jump_air",
             "land_soft": "land_soft", "land_hard": "land_hard",
             "dragged_l": "dragged_l", "dragged_r": "dragged_r",                 # saptan tutma: yana sürükleme
             "held_body": "held_body", "held_body_l": "held_body_l", "held_body_r": "held_body_r"}   # gövdeden tutma
CACHE_BUDGET_BYTES = 48 * 1024 * 1024        # kare önbelleği bayt bütçesi (09 §3; `tools/bench_pear.py` ölçümüyle ayarlandı)
WARM_ANIMS = ("idle", "walk", "grab", "dragged", "held_body", "fall", "land_soft")   # boşta ısıtılan (şerit çözülür, ölçeklenmez)
CTX_REFRESH_S = 2.0                          # bağlam (odak/mola) yenileme aralığı; masa ritüeli odak başlangıcına bu kadar gecikmeyle tepki verir
STAGE_SLIDE_PX_S = 900.0                     # Odak Köşesi sahneye değince sahnenin kayma hızı (fiziksel px/sn)
STAGE_SITE_REFRESH_S = 0.25                   # masa sahnesi yerini (widget, ekran) bu aralıkla yeniden hesaplar
STAGE_CUE_BLOCKED = ("entering", "seated", "returning_short")   # odakta Pear tepki vermez (K-26); çıkışta ve molada kuyruk işler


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


# Solma katmanı (4.28.0): her animasyonun üstüne renk bindirilir; (R, G, B, opaklık) — `SourceAtop` yalnızca çizili pikselleri etkiler.
WILT_TINT = {1: (200, 190, 90, 70), 2: (165, 140, 75, 125), 3: (125, 115, 100, 170)}
WILT_OWN = ("wilt_1", "wilt_2", "wilt_3", "recover_perk")          # kendi solma/toparlanma çizimleri zaten solgun


def apply_wilt(pix: QPixmap, level: int) -> QPixmap:
    """Kareyi solgun görünüme çevirir (renk katmanı); level 0 ise aynen döner."""
    spec = WILT_TINT.get(level)
    if not spec or pix.isNull():
        return pix
    out = QPixmap(pix)
    painter = QPainter(out)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceAtop)
    painter.fillRect(out.rect(), QColor(*spec))
    painter.end()
    out.setDevicePixelRatio(pix.devicePixelRatio())
    return out


class LazyFrames:
    """Bir animasyonun kareleri: şerit bir kez çözülür, her kare ilk gösterildiğinde ölçeklenir (tembel)."""

    def __init__(self, bank: "SpriteBank", strip: QPixmap, count: int, fw: int, size: int, mirrored: bool, dpr: float,
                 wilt: int = 0) -> None:
        self.bank, self.strip, self.count, self.fw = bank, strip, count, fw
        self.size, self.mirrored, self.dpr, self.wilt = size, mirrored, dpr, wilt
        self._frames: list[QPixmap | None] = [None] * count
        self._scaled_bytes = 0

    def __len__(self) -> int:
        return self.count

    def __getitem__(self, i: int) -> QPixmap:
        frame = self._frames[i]
        if frame is None:
            frame = self.strip.copy(i * self.fw, 0, self.fw, FRAME)
            if self.mirrored:
                frame = frame.transformed(QTransform().scale(-1, 1))
            # Ölçek sprite yüksekliğine göre (size/96): 96 px'lik kareler size×size, 128 px'lik oyun sahneleri (seksek, ip) daha geniş olur.
            width = int(round(self.fw * self.size / FRAME))
            frame = frame.scaled(width, self.size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation)
            frame.setDevicePixelRatio(self.dpr)
            frame = apply_wilt(frame, self.wilt)
            self._frames[i] = frame
            self._scaled_bytes += frame.width() * frame.height() * 4
            self.bank.trim(keep=self)
        return frame

    @property
    def nbytes(self) -> int:
        return self._scaled_bytes + self.strip.width() * self.strip.height() * 4


class SpriteBank:
    """Şerit PNG'lerden kareleri yükler: tembel ölçekleme, bayt bütçeli LRU önbellek (animasyon sayısıyla değil bellekle sınırlı)."""

    def __init__(self, budget_bytes: int = CACHE_BUDGET_BYTES) -> None:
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
        self.budget = int(budget_bytes)
        self.cache: OrderedDict[tuple, LazyFrames] = OrderedDict()
        self._strips: OrderedDict[str, QPixmap] = OrderedDict()
        self.stats = {"hit": 0, "miss": 0, "evict": 0}
        self.wilt = 0                                   # 0–3: bağlamdaki solma seviyesi; her animasyona renk katmanı bindirir (4.28.0)

    def has(self, name: str) -> bool:
        return name in self.manifest

    def info(self, name: str) -> dict:
        return self.manifest[name]

    def _strip(self, name: str) -> QPixmap:
        if name in self._strips:
            self._strips.move_to_end(name)
            return self._strips[name]
        meta = self.manifest[name]
        path = self.base / f"{name}.png"
        strip = QPixmap(str(path))
        if strip.isNull():
            raise OSError(f"Pear animasyonu yüklenemedi: {path.name}")
        expected = int(meta["frames"]) * int(meta.get("frame_w", FRAME))      # oyun sahneleri 128 px genişliğinde kare kullanır
        if strip.width() < expected or strip.height() < FRAME:
            raise ValueError(f"Pear animasyonu bozuk: {path.name} ({strip.width()}x{strip.height()})")
        self._strips[name] = strip
        while len(self._strips) > 3:
            self._strips.popitem(last=False)
        return strip

    def frames(self, name: str, size: int, mirrored: bool, dpr: float) -> LazyFrames:
        wilt = 0 if name in WILT_OWN else self.wilt
        key = (name, size, mirrored, round(dpr, 2), wilt)
        if key in self.cache:
            self.stats["hit"] += 1
            self.cache.move_to_end(key)
            return self.cache[key]
        self.stats["miss"] += 1
        meta = self.manifest[name]
        lazy = LazyFrames(self, self._strip(name), int(meta["frames"]), int(meta.get("frame_w", FRAME)), size, mirrored, dpr, wilt)
        self.cache[key] = lazy
        self.trim(keep=lazy)
        return lazy

    def warm(self, name: str, size: int, dpr: float) -> None:
        """Boşta ısıtma: şeridi çöz ve önbelleğe koy (kare ölçeklemesi ilk gösterimde yapılır)."""
        if self.has(name):
            self.frames(name, size, False, dpr)

    def total_bytes(self) -> int:
        return sum(lazy.nbytes for lazy in self.cache.values())

    def trim(self, keep: LazyFrames | None = None) -> None:
        """Bayt bütçesi aşılırsa en eski kullanılan animasyonları at; kullanımdaki (`keep`) her zaman kalır."""
        while self.total_bytes() > self.budget and len(self.cache) > 1:
            oldest = next(iter(self.cache))
            if self.cache[oldest] is keep:
                self.cache.move_to_end(oldest)
                if len(self.cache) == 1:
                    break
                oldest = next(iter(self.cache))
            self.cache.pop(oldest)
            self.stats["evict"] += 1


class PropBank:
    """Masa sahnesi propları (`assets/pear/props`): tembel yükleme, ölçek başına önbellek. Çok kareli proplar (kitap, lamba) 128 px genişlikte karedir."""

    FRAME_W = 128

    def __init__(self) -> None:
        self.base = resource_path("assets/pear/props")
        self._src: dict[str, QPixmap] = {}
        self._scaled: dict[tuple, QPixmap] = {}
        self._missing: set[str] = set()

    def get(self, name: str, frame: int, scale: float, dpr: float) -> QPixmap | None:
        key = (name, frame, round(scale, 3), round(dpr, 2))
        pix = self._scaled.get(key)
        if pix is not None:
            return pix
        if name in self._missing:
            return None
        src = self._src.get(name)
        if src is None:
            src = QPixmap(str(self.base / f"{name}.png"))
            if src.isNull():
                self._missing.add(name)
                log.error("Pear prop dosyası yüklenemedi: %s", name)
                return None
            self._src[name] = src
        if ritual.MULTI_FRAME.get(name, 1) > 1:
            src = src.copy(min(frame, ritual.MULTI_FRAME[name] - 1) * self.FRAME_W, 0, self.FRAME_W, src.height())
        pix = src.scaled(max(1, int(round(src.width() * scale))), max(1, int(round(src.height() * scale))),
                         Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation)
        pix.setDevicePixelRatio(dpr)
        if len(self._scaled) > 400:                           # küçük proplar; yine de sınırsız büyümesin
            self._scaled.clear()
        self._scaled[key] = pix
        return pix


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
        self._gate = ReactionGate()                      # tepki bekleme süresi ve günlük bütçe (09 §6)
        self._taps = TapTracker()
        self._ctx: dict = {}
        self._warm = list(WARM_ANIMS)
        self._extra = 0                                   # oyun sahnelerinde pencere genişlemesi (fiziksel px)
        self._decision = fullscreen.Decision(True, False, "normal")     # tam ekran görünürlük kararı (Tur 12)
        self._obs = fullscreen.ObservationLog()                          # son tam ekran gözlemleri (yalnızca durum + pencere sınıf adı)
        self._fg_class: str | None = None
        self._peek_t0: float | None = None
        self._peek_areas: list[tuple[int, int, int, int]] = []
        self._top_t = 0.0
        self._pix: QPixmap | None = None
        self._phys = BASE_PX
        self._props = PropBank()
        self._stage = ritual.Director()                  # odakta masa kurma ritüeli (T11.6)
        self._corner_visit_done = False                  # bu odakta köşeye çıkma denendi mi (her odakta bir kez)
        self._anchor_fn = None                           # () -> ((sol, üst, sağ, alt) fiziksel, köşe) | None: Odak Köşesi konumu
        self._site: ritual.Site | None = None
        self._scene_target: int | None = None             # sahnenin hatırlanan yeri (yalnızca Odak Köşesi değerse değişir)
        self._scene_cur: float | None = None              # kayma sırasında çizilen yer
        self._scene_t = 0.0
        self._reach: float | None = None                  # giriş başlarken Pear'ın ekran x'i (sahne penceresi onu kapsar, sabit kalır)
        self._raise_t = -99.0
        self._stage_log: deque = deque(maxlen=10)         # son sahne geçişleri (Pear raporu için tanı)
        self._site_t = -99.0
        self._stage_draw: list[tuple[QPixmap, float, float, float]] = []
        self._stage_mirror = False
        self._stage_key: tuple | None = None
        self._mask_sig: tuple | None = None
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
            if self._stage.active and not self.settings.get("pet", "desk"):      # masa ayarı kapatıldı: sahne hemen kalkar
                self._stage.reset()
                self._end_stage()

    def _sync_corner_surface(self, reduce: bool) -> None:
        """Odak Köşesi'nin üst kenarı Pear'a yüzey olarak verilir (T11.5). Yalnızca odakta ve masa ritüeli kapalıyken: masa açıkken Pear
        masada çalışır (K-26). Odak başlayınca Pear yürüyüp zıplayarak çıkar; widget oynarsa birlikte taşınır; odak bitince doğal düşüş."""
        from ..core import corner as geo
        want = (self._ctx.get("focus") == "focus" and not self.settings.get("pet", "desk") and not reduce)
        anchor = self._anchor_fn() if (want and self._anchor_fn) else None
        if not anchor:
            if self.body.extra_rails:
                self.body.set_extra_rails([])
            if not want:
                self._corner_visit_done = False              # odak bitti/masa açıldı: sonraki odakta yine çıkabilir
            return
        rail = geo.pear_surface(anchor[0])
        self.body.set_extra_rails([rail])
        on_it = self.body.rail is not None and self.body.rail.source == "corner"
        if not on_it and self.body.goto is None and self.body.state in ("rest", "walk") and not self._dragging:
            if not self._corner_visit_done:
                self.body.goto_surface(rail, (rail.left + rail.right) // 2)
                self._corner_visit_done = True
        elif on_it:
            self._corner_visit_done = True

    def set_anchor_provider(self, fn) -> None:
        """Odak Köşesi konumunu veren işlev (masa widget'ın ekran ortasına bakan tarafında kurulur)."""
        self._anchor_fn = fn

    def cue(self, name: str) -> None:
        """Tepki sırasına ekler. Duygu ve oturum tepkileri kapıdan geçer (bekleme süresi, bütçe; odakta/uykuda/sessizde yok);
        gece uyarısı, bitiş gibi mevcut tepkiler (done, alert, wave, hello) kapıya takılmaz."""
        if self._stage.state in STAGE_CUE_BLOCKED and name != "done":     # K-26: odakta duygu/tepki yok
            return
        if name in GATED and not self._gate.allow(name, time.time(), self._ctx, time.strftime("%Y-%m-%d")):
            return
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
        self._extra = 0
        self.bank.budget = int(CACHE_BUDGET_BYTES * min(2.5, max(1.0, self._phys / BASE_PX)))   # büyük ölçekte kareler büyür: bütçe de büyür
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
        if now - self._ctx_t > CTX_REFRESH_S:
            self._ctx_t = now
            context = self.brain.mascot_context()
            context["reduce_motion"] = bool(self.settings.get("ui", "reduce_motion"))
            self._ctx = context
            self.bank.wilt = max(0, min(3, int(context.get("wilt_level", 0) or 0)))
            self._ambient = choose_ambient(context)
            self._evaluate_fullscreen(context, now)
            interval = step_interval_ms(not self._decision.visible, self._ambient.mode, self._dragging)
            if self.timer.interval() != interval:
                self.timer.setInterval(interval)
        cfg = self.settings.get("mascot")
        decision = self._decision
        if not decision.visible:                             # oyun/sunum (ya da seçilen seçenek): Pear gizli
            self._peek_t0 = None
            if self.isVisible():
                self.hide()
            return
        if decision.peek:                                    # tam ekran uygulama üstünde: kenardan bakar, fizik durur
            self._step_peek(now)
            return
        self._peek_t0 = None
        if not self.isVisible():
            self.show()
        self._maybe_reassert_topmost(now)
        reduce = self.settings.get("ui", "reduce_motion")
        if self._step_stage(now, bool(reduce)):              # masa ritüeli sürüyor: fizik ve dolaşma durur
            return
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
        self._sync_corner_surface(reduce)
        frame = self.body.update(dt, wander=wander, speed=speed, reduced_motion=reduce)
        if self.body.landed_hard:
            self.cue("scared")                                   # yüksekten düşürüldü/fırlatıldı: korkar, sonra toparlanır
        if self._warm and not self._dragging:
            self.bank.warm(self._warm.pop(0), self._phys, self.devicePixelRatioF())   # boşta ısıtma: tek adımda bir şerit
        place = (int(round(frame.x)) - self._extra // 2, int(round(frame.y)))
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
        draw_key = (self._anim, self._mirrored, min(index, len(frames) - 1), self._phys, self.bank.wilt)
        if draw_key != self._last_draw_key:
            self._pix = frames[min(index, len(frames) - 1)]
            wide = int(round(getattr(frames, "fw", FRAME) * self._phys / FRAME))
            extra = max(0, wide - self._phys)
            if extra != self._extra:                      # geniş sahne (frame_w=128): pencere geçici genişler, merkez sabit kalır
                self._extra = extra
                dpr = self.devicePixelRatioF()
                self.setFixedSize(int(round(wide / dpr)), int(round(self._phys / dpr)))
                self._place(int(round(frame.x)) - extra // 2, int(round(frame.y)))
                self._last_place = (int(round(frame.x)) - extra // 2, int(round(frame.y)))
            self._last_draw_key = draw_key
            self.update()

    # ---- masa sahnesi (T11.6) ------------------------------------------------------------------------------
    def _step_stage(self, now: float, reduce: bool) -> bool:
        """Masa ritüeli/sahnesi: odakta masada çalışır, hareket molasında masa kalır. True ise bu adımda fizik çalışmaz."""
        want = ritual.want_state(self._ctx, bool(self.settings.get("pet", "desk")))
        was = self._stage.active
        edge, start = ritual.CANVAS_W, None
        if want == "seated" and self._stage.state in ("none", "entering") and not reduce:
            if self._stage.state == "none":                  # giriş başlıyor: Pear'ın gerçek konumundan koşar (ışınlanma yok)
                self._reach = float(self.body.cx) if self.body is not None else None
                self._scene_target, self._scene_cur = None, None            # yeni oturum: sahne ilk yerleşimden başlar
                self._site, self._site_t = None, -99.0
            site = self._stage_site(now, True)               # giriş: tuval ekran kenarına kadar uzar (Pear dışarı çıkıp masayı getirir)
            if site is not None:
                edge = site.canvas_w - site.lead
                if self._stage.state == "none" and self._reach is not None:
                    start = ritual.screen_to_canvas_x(site, self._reach) - FRAME / 2.0
            if self._stage.state == "entering" and now - self._raise_t > 0.4:
                desktop.set_window_topmost(int(self.winId()))   # Odak Köşesi pencereden sonra açılır; koşu onun önünden görünsün
                self._raise_t = now
        prev_state = self._stage.state
        scene = self._stage.update(now, want, reduce, edge, start)
        if self._stage.state != prev_state:
            self._stage_log.append((int(now), prev_state, self._stage.state))
        if scene is None:
            if was:
                self._end_stage()
            return False
        if not was:
            self._dragging = False
            self._site, self._site_t = None, -99.0
            self._cue.clear()
            self._cue_name = None
        if not self._draw_stage(scene, now):
            self._stage.reset()
            self._end_stage()
            return False
        return True

    def _stage_site(self, now: float, bleed: bool | None = None) -> ritual.Site | None:
        if bleed is None:                                      # çizim: giriş sürüyorsa uzun tuval, değilse normal
            bleed = self._stage.state == "entering"
        if self._site is not None and self._site.bleed == bleed and now - self._site_t < STAGE_SITE_REFRESH_S:
            return self._site
        self._site_t = now
        if self.body is None:
            return None
        anchor = self._anchor_fn() if self._anchor_fn else None
        widget, corner = anchor if anchor else (None, None)
        self.areas = desktop.monitor_work_areas() or self.areas
        self.body.set_bounds(self._bounds())
        self._site = ritual.plan_site(self.areas, widget, corner, self._phys / FRAME, self.body.cx, bleed=bleed,
                                      reach_x=self._reach if bleed else None, prev_left=self._scene_target)
        self._scene_target = self._site.scene_left if self._site is not None else None
        return self._site

    def _slide_site(self, site: ritual.Site, now: float, reduce: bool) -> ritual.Site:
        """Odak Köşesi sahneye değdiğinde sahne hedef yerine yumuşakça kayar (hareketi azaltta anında); değmedikçe hiçbir şey olmaz."""
        if self._scene_cur is None or reduce:
            self._scene_cur = float(site.scene_left)
        else:
            step = STAGE_SLIDE_PX_S * max(0.0, now - self._scene_t)
            self._scene_cur += max(-step, min(step, site.scene_left - self._scene_cur))
        self._scene_t = now
        shift = int(round(self._scene_cur - site.scene_left))
        if shift == 0:
            return site
        return dataclasses.replace(site, left=site.left + shift, scene_left=site.scene_left + shift)

    def _draw_stage(self, scene: ritual.SceneFrame, now: float) -> bool:
        site = self._stage_site(now)
        if site is None or self.body is None:
            return False
        site = self._slide_site(site, now, bool(self.settings.get("ui", "reduce_motion")))
        dpr = self.devicePixelRatioF()
        scale = site.scale
        pose = scene.pear
        mirrored = pose.mirrored
        if pose.anim is None:                                  # hareket molası: egzersiz/dinlenme animasyonunu bağlam seçer
            name = self._rest_name()
        else:
            name = pose.anim
        if not self.bank.has(name):
            name = "idle"
        if name != self._anim or mirrored != self._mirrored:
            self._anim, self._mirrored, self._anim_started = name, mirrored, now
        meta = self.bank.info(name)
        n, fps = int(meta["frames"]), float(meta.get("fps", 12))
        if pose.anim is None:
            index = int((now - self._anim_started) * fps)
            if self._cue_name == name or not meta.get("loop", True):
                if (now - self._anim_started) * fps >= n and self._cue_name == name:
                    self._cue_name = None
                index = min(index, n - 1)
            else:
                index %= n
        else:
            index = int(pose.t * fps)
            index = min(index, n - 1) if (pose.once or not meta.get("loop", True)) else index % n
        frames = self.bank.frames(name, self._phys, mirrored, dpr)
        index = min(index, len(frames) - 1)
        fw = int(meta.get("frame_w", FRAME))
        pear_x = pose.x - (fw - FRAME) / 2.0                    # geniş oyun sahneleri (128 px) Pear'ın etrafında ortalanır
        head = float(ritual.HEAD)
        items: list[tuple[int, str, object]] = []
        for layer in scene.layers:
            items.append((layer.z, "prop", layer))
        items.append((0, "pear", None))
        items.sort(key=lambda it: (it[0], it[1] != "prop"))     # eşit z'de önce prop, sonra Pear
        draw: list[tuple[QPixmap, float, float, float]] = []
        lead = site.lead
        key: list = [name, index, mirrored, round(pear_x), round(pose.y), int(pose.alpha * 20), site.left, site.top, site.mirrored, site.width]
        for _z, kind, layer in items:
            if kind == "pear":
                draw.append((frames[index], (pear_x + lead) * scale / dpr, (head + pose.y) * scale / dpr, pose.alpha))
                continue
            if layer.alpha <= 0.01:
                continue
            pix = self._props.get(layer.name, layer.frame, scale, dpr)
            if pix is None:
                continue
            draw.append((pix, (layer.x + lead) * scale / dpr, (head + layer.y) * scale / dpr, layer.alpha))
            key.append((layer.name, layer.frame, round(layer.x), round(layer.y), int(layer.alpha * 20)))
        key_t = tuple(key)
        logical_w, logical_h = int(round(site.width / dpr)), int(round(site.height / dpr))
        if self.width() != logical_w or self.height() != logical_h:
            self.setFixedSize(logical_w, logical_h)
            self._last_draw_key = None
        self._extra = 0
        place = (site.left, site.top)
        if self._last_place != place:
            self._place(*place)
            self._last_place = place
        # Gövde sahnedeki Pear'la birlikte gider: ritüel bitince fizik kaldığı yerden sürer.
        self.body.cx = ritual.canvas_to_screen_x(site, pose.x + FRAME / 2.0)
        self.body.foot = float(site.floor_y)
        self.body.facing = -1 if mirrored != site.mirrored else 1
        if key_t != self._stage_key or self._last_draw_key is None:
            self._stage_key = key_t
            self._last_draw_key = ("stage",)
            self._stage_draw, self._stage_mirror = draw, site.mirrored
            self._pix = None
            self._apply_stage_mask(draw)
            self.update()
        return True

    def _apply_stage_mask(self, draw: list[tuple[QPixmap, float, float, float]]) -> None:
        """Tıklamalar şeffaf alanlardan alttaki pencerelere geçsin: yalnızca çizilen parçaların dikdörtgenleri tıklanabilir."""
        w = self.width()
        rects = []
        for pix, x, y, alpha in draw:
            if alpha <= 0.02:
                continue
            pw, ph = int(round(pix.width() / pix.devicePixelRatio())), int(round(pix.height() / pix.devicePixelRatio()))
            rx = w - int(round(x)) - pw if self._stage_mirror else int(round(x))
            rects.append((rx, int(round(y)), pw, ph))
        sig = (tuple(rects), w, self.height())
        if sig == self._mask_sig:
            return
        self._mask_sig = sig
        region = QRegion()
        for rx, ry, pw, ph in rects:
            region = region.united(QRegion(QRect(rx, ry, pw, ph)))
        self.setMask(region)

    def _end_stage(self) -> None:
        """Sahne bitti: pencere normal boyuta döner, gövde yer yüzeyine oturur, fizik sürer."""
        self._stage_draw, self._stage_key, self._mask_sig, self._site = [], None, None, None
        self._reach, self._scene_target, self._scene_cur = None, None, None
        self.clearMask()
        self._extra = 0
        self._last_place, self._last_draw_key = None, None
        self._anim, self._mirrored, self._anim_started = "idle", False, time.monotonic()
        self._resize_for_scale()
        if self.body is None:
            return
        rails = desktop.floor_rails(self.areas)
        floor = next((r for r in rails if r.left <= self.body.cx <= r.right and abs(r.y - self.body.foot) <= 12), None)
        if floor is not None:
            self.body.place_on(floor, self.body.cx)
        else:
            self.body.begin_fall()
        self._pix = None

    def _evaluate_fullscreen(self, context: dict, now: float) -> None:
        """Tam ekran durumuna göre görünürlük kararı. Okunanlar: Windows bildirim durumu ve ön plan pencerenin yalnızca SINIF adı."""
        notif = context.get("notification")
        if notif not in ("fullscreen", "busy", "presentation"):
            self._decision, self._fg_class = fullscreen.Decision(True, False, "normal"), None
            return
        mcfg, pcfg = self.settings.get("mascot"), self.settings.get("pet")
        fg = desktop.foreground_class()
        peek_on = bool(pcfg.get("enabled", True) and pcfg.get("peek", True))
        decision = fullscreen.decide(mcfg.get("fullscreen_mode", "hide"), notif, fg, peek_on)
        self._decision, self._fg_class = decision, fg
        self._obs.add(fullscreen.Observation(notif, fg or "", desktop.foreground_covers_monitor(), decision.visible, decision.peek,
                                              decision.reason, desktop.window_is_topmost(int(self.winId())), int(time.time())))

    def _maybe_reassert_topmost(self, now: float) -> None:
        """Gerektiğinde (Pear üstte değilse ya da tam ekran uygulama varken) en üstte kalmayı yeniden uygula; odak çalmaz."""
        cfg = self.settings.get("mascot")
        hwnd = int(self.winId())
        if fullscreen.should_reassert_topmost(bool(cfg.get("keep_on_top", True)), self.isVisible(), desktop.window_is_topmost(hwnd),
                                              self._ctx.get("notification"), self._top_t, now):
            desktop.set_window_topmost(hwnd)
            self._top_t = now

    def _step_peek(self, now: float) -> None:
        """Kenardan bakan Pear: dakikada 10 sn alt kenardan bakar (çizimler kenara yaslıdır); fizik ve dolaşma durur."""
        if self._peek_t0 is None:
            self._peek_t0 = now
            self._peek_areas = desktop.monitor_full_areas()
        if not fullscreen.peek_visible(now - self._peek_t0):
            if self.isVisible():
                self.hide()
            return
        name = "peek_bottom"
        if not self.bank.has(name):
            return
        meta = self.bank.info(name)
        n, fps = int(meta["frames"]), float(meta.get("fps", 12))
        frames = self.bank.frames(name, self._phys, False, self.devicePixelRatioF())
        self._stage_draw, self._mask_sig = [], None
        self.clearMask()
        self._pix = frames[int((now - self._peek_t0) * fps) % n]
        dpr = self.devicePixelRatioF()
        if self._extra:
            self._extra = 0
            self.setFixedSize(int(round(self._phys / dpr)), int(round(self._phys / dpr)))
        areas = self._peek_areas or self.areas
        cx = self.body.cx if self.body else 0
        monitor = next((a for a in areas if a[0] <= cx <= a[2]), areas[0]) if areas else (0, 0, 1920, 1080)
        x, y = fullscreen.peek_geometry("bottom", monitor, self._phys)
        if not self.isVisible():
            self.show()
        self._place(x, y)
        self._last_place = None                              # peek'ten çıkınca normal konuma yeniden yerleştir
        self._last_draw_key = None
        self._maybe_reassert_topmost(now)
        self.update()

    def visibility_report(self, app_version: str = "") -> str:
        """Pear görünürlük raporu (T12.1): kopyalanabilir, yalnızca durum kodları ve pencere SINIF adı."""
        mcfg, pcfg = self.settings.get("mascot"), self.settings.get("pet")
        current = {"notif": self._ctx.get("notification"), "fg_class": self._fg_class, "visible": self.isVisible(),
                   "reason": self._decision.reason, "peek": self._decision.peek, "topmost": desktop.window_is_topmost(int(self.winId()))}
        text = fullscreen.format_report(mcfg.get("fullscreen_mode", "hide"), bool(pcfg.get("peek", True)), bool(mcfg.get("keep_on_top", True)),
                                        current, self._obs.items(), app_version)
        return text + "\n" + self.stage_report()

    def stage_report(self) -> str:
        """Masa ritüeli tanısı (yalnızca durum kodları): neden başlamadığı bu satırlardan okunur."""
        want = ritual.want_state(self._ctx, bool(self.settings.get("pet", "desk")))
        site = self._site
        lines = [f"Masa sahnesi: istenen={want}, durum={self._stage.state}, pet.desk={bool(self.settings.get('pet', 'desk'))}, "
                 f"hareketi_azalt={bool(self.settings.get('ui', 'reduce_motion'))}, odak_bağlamı={self._ctx.get('focus')}, "
                 f"pencere={self.width()}x{self.height()}, tuval_uzatma={'evet' if site is not None and site.bleed else 'hayır'}"]
        if self._stage_log:
            lines.append("Son sahne geçişleri: " + "; ".join(f"{a}->{b}" for _t, a, b in self._stage_log))
        return "\n".join(lines)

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
            if change == "wake_up":
                self.cue("awe")                                  # uzun aradan dönüş (en az 15 dk boşta)
            return change
        local = now_local()
        if self._ambient.mode == "exercise":
            return rest_animation(self._ambient, 0, self._exercise_clock())
        return rest_animation(self._ambient, local.hour * 60 + local.minute)

    def _exercise_clock(self) -> float:
        """Hareket molasındaki egzersiz sırası için kronometre: mola kalan süresi azaldıkça ilerler (yeniden başlamaz)."""
        left = float(self._ctx.get("move_left_s", 999))
        if left <= EXERCISE_COOLDOWN_S:                              # son saniyeler: önce nefes nefese, sonra toparlanma (sıra sabit)
            return EXERCISE_COOLDOWN_S - left
        return float(self._ctx.get("move_elapsed_s", time.monotonic() % 1000))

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
        if self._stage_draw:                                  # masa sahnesi: arka katmanlar, Pear, ön katmanlar (z sırasıyla)
            p = QPainter(self)
            if self._stage_mirror:                            # widget solda: tuval aynalanır
                p.translate(self.width(), 0)
                p.scale(-1, 1)
            for pix, x, y, alpha in self._stage_draw:
                p.setOpacity(max(0.0, min(1.0, alpha)))
                p.drawPixmap(int(round(x)), int(round(y)), pix)
            return
        if self._pix is None:
            return
        p = QPainter(self)
        p.drawPixmap(0, 0, self._pix)

    def mousePressEvent(self, e) -> None:
        if self._stage.active:                                # masa sahnesinde sürükleme/dürtme yok; geçiş sürüyorsa tıklayınca atlanır
            if self._stage.transitional:
                self._stage.skip()
            else:                                             # masada otururken tıklama: "rahatsız etme" tepkisi (K-35)
                self._stage.bother(time.monotonic(), bool(self.settings.get("ui", "reduce_motion")))
            return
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
            for pet_cue in self.brain.pet_interact():       # Pear'a ilgi gösterildi: ilgi artar, küsmüşse barışır
                self.cue(pet_cue)
            if moved < 6 and time.monotonic() - t0 < 0.4:
                for anim in ("poke", "petted"):
                    if self.bank.has(anim):
                        self._cue.append(anim)
                        break
                extra = cue_for_taps(self._taps.tap(time.monotonic()))       # dakikadaki dokunuş sayısına göre duygu
                if extra:
                    self.cue(extra)
            self.settings.set("mascot", "x", int(self.body.cx))
