"""Odakta Pear masa kurma ritüeli (T11.6; K-26, K-27, K-34). Saf mantık, Qt yok; zaman (`now`, monotonic sn) dışarıdan verilir.

Sahne tuvali sprite pikselidir (Pear karesi 96x96, alt hizalı). Yerleşim "widget sağda" yönündedir: masa widget'a bakan
(sağ) uçtadır, Pear'ın egzersiz yeri masanın solundadır. Widget solda ise (bl/tl köşe) tuval çizimde aynalanır.

Durumlar: none -> entering -> seated -> (leaving_short -> away -> returning_short) -> seated ... -> leaving -> none.
Hareket molasında masa kalır; ritüelin tersi (`leaving`) yalnızca oturum tamamen bitince oynar.
Giriş (K-35): Pear ekran kenarının dışına koşar, masayı iterek getirir, sandalye düşer, sıçrayıp oturur (sandalyede `SEAT_LIFT` yüksekte).
Odakta Pear yalnızca `run`, `walk`, `push_walk`, `idle`, `jump_air`, `working`, `working_glasses` oynar (K-26: odakta duygu/tepki yok);
tek istisna (K-35): kullanıcı oturan Pear'a tıklarsa kısa "rahatsız etme" tepkisi (`impatient` -> `grumpy` -> `sulk_back`).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

FRAME = 96
CANVAS_W, CANVAS_H = 262, 128
HEAD = CANVAS_H - FRAME                  # üst boşluk: sıçrama payı
GROUND = 89                              # kare içinde ayak çizgisi (manifest `ground`)
DESK_W = 128                             # masa/sandalye/kitap prop tuvali
DX_START, DX_FINAL = 50.0, 84.0          # masa tuvalinin sol kenarı: itmeye başlarken / yerine oturunca
PUSH_IN_DX, PUSH_OUT_DX = 62.0, 103.0    # itme: Pear karesi sol kenarı = masa x - 62 (sağa) / masa x + 103 (sola); eller masaya değer
SEAT_X = DX_FINAL + 16.0                 # oturan Pear karesi (masa arkası; çalışma sahnesiyle aynı hizalama)
LEFT_SPOT = 14.0                         # hareket molasında Pear'ın masa yanındaki yeri
RIGHT_SPOT = DX_FINAL + PUSH_OUT_DX      # çıkışta masayı iterken Pear'ın yeri
BODY_LO, BODY_HI = 19.0, 73.0            # kare içinde gövde yatay aralığı (taşma denetimi için)
HOP_ARC = 26.0

# Prop konumu: tuvalin altına hizalı 128x96 prop tuvali; PropLayer.y bu konuma göre kayma (negatif: yukarı).
# Süreler (sn)
PUSH, STAND, CHAIR_DROP, PAUSE, HOP, GLASSES = 3.4, 0.4, 0.7, 0.2, 0.7, 0.5
FADE_IN, WALK_OUT, FETCH_WAIT = 0.3, 2.4, 0.8                                 # giriş: belirir, ekran dışına koşar, masayı alır (görünmez)
ENTER_DUR = FADE_IN + WALK_OUT + FETCH_WAIT + PUSH + STAND + CHAIR_DROP + PAUSE + HOP + 1.0 + GLASSES   # 10,4 sn (üst sınır 14 sn)
RUN_SPEED = 120.0                        # ekran dışına koşu hızı (sprite px/sn); Pear bulunduğu yerden gittiğinde süre mesafeye göre
WALK_OUT_RANGE = (1.2, 5.0)
SCENE_BAND_UP = FRAME + 24          # sahnenin ekranda kapladığı yükseklik bandı (sprite px, taban çizgisinden yukarı): köşe penceresi bu banda girerse engeller
SEAT_LIFT = 10.0                         # oturan Pear sandalyede bu kadar yüksekte (sprite px; taslak önizlemesi -10)
REACT_DUR, REACT_WINDOW = 2.0, 60.0      # rahatsız etme tepkisi süresi; tıklama sayacı penceresi
REACT_ANIMS = ("impatient", "grumpy", "sulk_back")
LEAVE_SHORT_DUR = GLASSES + HOP                                              # 1,2
RETURN_SHORT_DUR = HOP + 0.1 + GLASSES                                       # 1,3
CHAIR_LIFT, BOOK_CLOSE, PUSH_OUT = 0.6, 0.6, 2.0
LEAVE_DUR = GLASSES + BOOK_CLOSE + HOP + CHAIR_LIFT + PUSH_OUT               # 4,4
LEAVE_AWAY_HOP = 0.9
LEAVE_AWAY_DUR = 0.5 + LEAVE_AWAY_HOP + CHAIR_LIFT + PUSH_OUT                # 4,0
MAX_RITUAL_S = 14.0

TRANSITIONAL = ("entering", "leaving_short", "returning_short", "leaving")
MULTI_FRAME = {"book": 3, "lamp": 2, "hands_type": 2}     # prop adı -> kare sayısı (her biri 128 px genişlikte)


@dataclass(frozen=True)
class PearPose:
    anim: str | None             # None: çağıran (pencere) dinlenme/egzersiz animasyonunu seçer
    t: float                     # animasyonun başından beri sn
    x: float                     # kare sol kenarı (tuval px)
    y: float = 0.0               # dikey kayma (negatif: yukarı)
    mirrored: bool = False
    alpha: float = 1.0
    once: bool = False           # kare sayısına kadar oynar, son karede kalır (jump_air)


@dataclass(frozen=True)
class PropLayer:
    name: str
    x: float
    y: float = 0.0
    frame: int = 0
    alpha: float = 1.0
    z: int = 0                   # < 0: Pear'ın arkası, > 0: önü


@dataclass(frozen=True)
class SceneFrame:
    state: str
    pear: PearPose
    layers: tuple[PropLayer, ...]


@dataclass(frozen=True)
class Site:
    left: int                    # pencere sol üst (fiziksel px)
    top: int
    width: int
    height: int
    floor_y: int
    mirrored: bool
    scale: float                 # sprite px -> fiziksel px
    area: tuple[int, int, int, int]
    canvas_w: float = CANVAS_W   # tuval toplam genişliği (sprite px, lead dahil); giriş sırasında ekran kenarına kadar uzar
    bleed: bool = False
    lead: float = 0.0            # tuvalin sahne başlangıcının (x=0) uzak tarafında kalan uzatma (sprite px): Pear uzaktan koşup gelsin
    scene_left: int = 0          # sahne tuvalinin sol kenarı (fiziksel px; uzatmasız): yerleşim bu değeri hatırlar, yalnızca engellenirse değişir


def lerp(a: float, b: float, u: float) -> float:
    return a + (b - a) * u


def _clamp01(u: float) -> float:
    return 0.0 if u < 0 else 1.0 if u > 1 else u


def ease_out(u: float) -> float:
    u = _clamp01(u)
    return 1 - (1 - u) ** 2


def ease_io(u: float) -> float:
    u = _clamp01(u)
    return u * u * (3 - 2 * u)


def hop(u: float, x0: float, x1: float, arc: float = HOP_ARC, y0: float = 0.0, y1: float = 0.0) -> tuple[float, float]:
    """Yay çizen sıçrama: (x, y_kayma). `y0`/`y1`: kalkış ve varış yüksekliği (sandalye için -SEAT_LIFT)."""
    u = _clamp01(u)
    return lerp(x0, x1, ease_io(u)), lerp(y0, y1, ease_io(u)) - 4 * u * (1 - u) * arc


def want_state(ctx: dict, enabled: bool) -> str:
    """Bağlamdan istenen sahne durumu: odakta masada ('seated'), hareket molasında masa kalır ('away'), diğer her durumda yok."""
    if not enabled:
        return "none"
    kind = ctx.get("focus", "idle")
    if kind == "focus":
        return "seated"
    if kind == "break" and ctx.get("move"):
        return "away"
    return "none"


# ---- sabit parçalar ------------------------------------------------------------------------------------------------
def _desk(front: bool, dx: float = DX_FINAL, alpha: float = 1.0) -> PropLayer:
    return PropLayer("desk_front", dx, alpha=alpha, z=2 if front else -2)


def _book(frame: int, front: bool, dx: float = DX_FINAL, alpha: float = 1.0) -> PropLayer:
    return PropLayer("book", dx, frame=frame, alpha=alpha, z=1 if front else -1)


TYPE_STEP = 0.3                                   # sn: daktilo elleri her adımda yer değiştirir
TYPE_PATTERN = (0, 1, 0, 1, 1, 0, 1, 0, 0, 1, 0, 1)   # düzensiz tuş vuruşu hissi (metronom değil); 12 adım ≈ 3,6 sn


def _hands(t: float, dx: float = DX_FINAL) -> PropLayer:
    """Masada çalışırken iki el masa üstünde dönüşümlü tıkırdar (eski 'havada el sallama' yerine, 4.28.0)."""
    return PropLayer("hands_type", dx, frame=TYPE_PATTERN[int(max(0.0, t) / TYPE_STEP) % len(TYPE_PATTERN)], z=3)


def _chair(y: float = 0.0, alpha: float = 1.0) -> PropLayer:
    return PropLayer("chair_back", DX_FINAL, y=y, alpha=alpha, z=-3)


def _mat(alpha: float) -> PropLayer:
    return PropLayer("mat", LEFT_SPOT - 16.0, alpha=alpha, z=-4)


def _sparkle(fx: float, t: float, dur: float) -> PropLayer:
    """Gözlük takarken/çıkarırken kısa parıltı (`dur` sn boyunca)."""
    u = _clamp01(t / dur)
    return PropLayer("sparkle", fx + 24.0, 56.0 - 6.0 * u, alpha=math.sin(math.pi * u), z=3)


def _book_open_frame(t: float) -> int:
    return 0 if t < 0 else 1 if t < 0.3 else 2


def _book_close_frame(t: float) -> int:
    return 2 if t < 0.2 else 1 if t < 0.4 else 0


def _seated_layers(book_frame: int = 2) -> list[PropLayer]:
    return [_chair(), _book(book_frame, True), _desk(True)]


# ---- zaman çizelgeleri ---------------------------------------------------------------------------------------------
def _entering(t: float, edge: float = CANVAS_W, start: float | None = None, walk_out: float = WALK_OUT) -> SceneFrame:
    """Pear ekran kenarının dışına koşar (`edge`: tuval sağ ucu = ekran kenarı), masayı iterek getirir, kurar ve oturur."""
    off_x = edge + 8.0                                   # Pear karesi tuvalin tamamen dışında
    stand_x = min(start, edge) if start is not None else DX_FINAL - PUSH_IN_DX          # gerçek konumundan başlar (ışınlanma yok)
    fade = 0.0 if start is not None else FADE_IN         # konum bilinmiyorsa (nadir) saydamlıkla belirir
    narrow = edge - CANVAS_W < 40.0                      # kenara yer yoksa (nadir) geçiş saydamlıkla yumuşatılır
    if t < fade:
        return SceneFrame("entering", PearPose("idle", t, stand_x, alpha=_clamp01(t / fade)), ())
    t0 = t - fade
    if t0 < walk_out:                                    # ekran dışına koşar
        u = ease_io(t0 / walk_out)
        anim = "run" if off_x - stand_x > 180.0 else "walk"
        alpha = _clamp01((1 - u) / 0.25) if narrow else 1.0
        return SceneFrame("entering", PearPose(anim, t0, lerp(stand_x, off_x, u), alpha=alpha), ())
    t1 = t0 - walk_out
    if t1 < FETCH_WAIT:                                  # masayı alır: görünmez
        return SceneFrame("entering", PearPose("idle", t1, off_x, alpha=0.0 if narrow else 1.0), ())
    t2 = t1 - FETCH_WAIT
    if t2 < PUSH:                                        # masayı sola iterek getirir (Pear masanın sağında)
        dx = lerp(edge + 10.0, DX_FINAL, ease_io(t2 / PUSH))
        alpha = _clamp01(t2 / 0.4) if narrow else 1.0
        pear = PearPose("push_walk_l", t2, dx + PUSH_OUT_DX, alpha=alpha)
        return SceneFrame("entering", pear, (_desk(False, dx, alpha), _book(0, False, dx, alpha)))
    t3 = t2 - PUSH
    layers: list[PropLayer] = [_desk(True), _book(0, True)]
    if t3 < STAND:                                       # soluk verir
        return SceneFrame("entering", PearPose("idle", t3, RIGHT_SPOT), tuple(layers))
    t4 = t3 - STAND
    if t4 < CHAIR_DROP:                                  # sandalye yukarıdan düşer
        u = t4 / CHAIR_DROP
        layers.append(_chair(-24.0 * (1 - u * u), _clamp01(u / 0.3)))
        return SceneFrame("entering", PearPose("idle", t3, RIGHT_SPOT), tuple(layers))
    layers.append(_chair())
    t5 = t4 - CHAIR_DROP
    if t5 < PAUSE:
        return SceneFrame("entering", PearPose("idle", t3, RIGHT_SPOT), tuple(layers))
    t6 = t5 - PAUSE
    if t6 < HOP:                                         # sandalyeye sıçrar (soldan geçip yukarı oturur)
        x, y = hop(t6 / HOP, RIGHT_SPOT, SEAT_X, y1=-SEAT_LIFT)
        return SceneFrame("entering", PearPose("jump_air", t6, x, y, mirrored=True, once=True), tuple(layers))
    t7 = t6 - HOP                                        # oturur, kitap açılır, çalışmaya başlar (gözlüksüz)
    layers[0] = _desk(True)
    layers[1] = _book(_book_open_frame(t7), True)
    if t7 < 1.0:
        return SceneFrame("entering", PearPose("working", t7, SEAT_X, -SEAT_LIFT), tuple(layers))
    t8 = t7 - 1.0                                        # gözlüğü takar
    layers.append(_hands(t8))
    layers.append(_sparkle(SEAT_X, t8, GLASSES))
    return SceneFrame("entering", PearPose("working_glasses", t8, SEAT_X, -SEAT_LIFT), tuple(layers))


def _seated(t: float) -> SceneFrame:
    return SceneFrame("seated", PearPose("working_glasses", t, SEAT_X, -SEAT_LIFT), tuple(_seated_layers() + [_hands(t)]))


def _seated_react(anim: str, t: float) -> SceneFrame:
    """Rahatsız etme tepkisi: gözlüksüz, sandalyede, kısa (K-35)."""
    return SceneFrame("seated", PearPose(anim, t, SEAT_X, -SEAT_LIFT), tuple(_seated_layers()))


def _seated_regain(t: float) -> SceneFrame:
    """Tepkiden sonra gözlüğü yeniden takar (parıltı)."""
    layers = _seated_layers()
    layers.append(_hands(t))
    layers.append(_sparkle(SEAT_X, t, GLASSES))
    return SceneFrame("seated", PearPose("working", t, SEAT_X, -SEAT_LIFT), tuple(layers))


def _leaving_short(t: float) -> SceneFrame:
    layers = _seated_layers()
    if t < GLASSES:                                      # gözlüğü çıkarır
        layers.append(_sparkle(SEAT_X, t, GLASSES))
        return SceneFrame("leaving_short", PearPose("working", t, SEAT_X, -SEAT_LIFT), tuple(layers))
    u = (t - GLASSES) / HOP                              # masadan iner (sola), mat serilir
    x, y = hop(u, SEAT_X, LEFT_SPOT, y0=-SEAT_LIFT)
    layers.append(_mat(_clamp01((u - 0.7) / 0.3)))
    return SceneFrame("leaving_short", PearPose("jump_air", t - GLASSES, x, y, mirrored=True, once=True), tuple(layers))


def _away(t: float) -> SceneFrame:
    return SceneFrame("away", PearPose(None, t, LEFT_SPOT), tuple(_seated_layers() + [_mat(1.0)]))


def _returning_short(t: float) -> SceneFrame:
    layers = _seated_layers()
    if t < HOP:                                          # masaya geri sıçrar, mat kalkar
        u = t / HOP
        x, y = hop(u, LEFT_SPOT, SEAT_X, y1=-SEAT_LIFT)
        layers.append(_mat(1 - _clamp01(u / 0.4)))
        return SceneFrame("returning_short", PearPose("jump_air", t, x, y, once=True), tuple(layers))
    t1 = t - HOP
    if t1 < 0.1:
        return SceneFrame("returning_short", PearPose("working", t1, SEAT_X, -SEAT_LIFT), tuple(layers))
    t2 = t1 - 0.1                                        # gözlüğü takar
    layers.append(_sparkle(SEAT_X, t2, GLASSES))
    return SceneFrame("returning_short", PearPose("working_glasses", t2, SEAT_X, -SEAT_LIFT), tuple(layers))


def _push_out(t: float) -> SceneFrame:
    """Pear masayı sola iterek götürür; masa son anda soluklaşır."""
    u = t / PUSH_OUT
    dx = lerp(DX_FINAL, DX_START, ease_io(u))
    alpha = 1.0 if u < 0.8 else _clamp01((1 - u) / 0.2)
    pear = PearPose("push_walk_l", t, dx + PUSH_OUT_DX)
    return SceneFrame("leaving", pear, (_desk(False, dx, alpha), _book(0, False, dx, alpha)))


def _leaving(t: float, from_away: bool) -> SceneFrame:
    if not from_away:
        if t < GLASSES:                                  # gözlüğü çıkarır
            layers = _seated_layers()
            layers.append(_sparkle(SEAT_X, t, GLASSES))
            return SceneFrame("leaving", PearPose("working", t, SEAT_X, -SEAT_LIFT), tuple(layers))
        t1 = t - GLASSES
        if t1 < BOOK_CLOSE:                              # kitabı kapatır
            layers = _seated_layers(_book_close_frame(t1))
            return SceneFrame("leaving", PearPose("working", t1, SEAT_X, -SEAT_LIFT), tuple(layers))
        t2 = t1 - BOOK_CLOSE
        hop_t, hop_from = HOP, SEAT_X
    else:
        if t < 0.5:                                      # kitap kapanır, mat kalkar
            layers = _seated_layers(_book_close_frame(t * 0.8)) + [_mat(1 - _clamp01(t / 0.3))]
            return SceneFrame("leaving", PearPose("idle", t, LEFT_SPOT), tuple(layers))
        t2 = t - 0.5
        hop_t, hop_from = LEAVE_AWAY_HOP, LEFT_SPOT
    base = [_book(0, True), _desk(True)]
    if t2 < hop_t:                                       # masayı aşıp sağ tarafa iner
        x, y = hop(t2 / hop_t, hop_from, RIGHT_SPOT, HOP_ARC + (4.0 if from_away else 0.0), y0=0.0 if from_away else -SEAT_LIFT)
        return SceneFrame("leaving", PearPose("jump_air", t2, x, y, once=True), tuple([_chair()] + base))
    t3 = t2 - hop_t
    if t3 < CHAIR_LIFT:                                  # sandalye yukarı kalkar
        u = t3 / CHAIR_LIFT
        return SceneFrame("leaving", PearPose("idle", t3, RIGHT_SPOT), tuple([_chair(-30.0 * u, 1 - u)] + base))
    return _push_out(t3 - CHAIR_LIFT)


def _static_frame(state: str, now: float) -> SceneFrame:
    """Hareketi azalt: geçiş animasyonu yok, hazır sahne sabit görünür."""
    return _seated(now) if state == "seated" else _away(now)


class Director:
    """Sahne durum makinesi. `update(now, want, reduce_motion)` -> SceneFrame ya da None (ritüel yok)."""

    def __init__(self) -> None:
        self.state = "none"
        self._t0 = 0.0
        self._from_away = False
        self._skip = False
        self.last_pose: PearPose | None = None
        self._edge = CANVAS_W
        self._start: float | None = None
        self._walk_out = WALK_OUT
        self._clicks: list[float] = []
        self._react: tuple[str, float] | None = None

    @property
    def active(self) -> bool:
        return self.state != "none"

    @property
    def transitional(self) -> bool:
        return self.state in TRANSITIONAL

    def reset(self) -> None:
        self.state, self._skip, self.last_pose = "none", False, None
        self._react, self._clicks = None, []

    def skip(self) -> None:
        """Geçiş sürüyorsa hemen bitir (tıklayınca atla)."""
        if self.transitional:
            self._skip = True

    def bother(self, now: float, reduce_motion: bool = False) -> str | None:
        """Kullanıcı oturan Pear'a tıkladı (K-35): 60 sn içindeki sıraya göre `impatient` -> `grumpy` -> `sulk_back`.
        Yalnızca masada otururken ve hareketi azalt kapalıyken; tepki sürerken yeni tıklama yok sayılır. Tepki animasyon adını döndürür."""
        if self.state != "seated" or reduce_motion:
            return None
        if self._react is not None and now - self._react[1] < REACT_DUR + GLASSES:
            return None
        self._clicks = [c for c in self._clicks if now - c < REACT_WINDOW] + [now]
        anim = REACT_ANIMS[min(len(self._clicks), len(REACT_ANIMS)) - 1]
        self._react = (anim, now)
        return anim

    def _begin(self, state: str, now: float, from_away: bool = False) -> None:
        self.state, self._t0, self._from_away, self._skip = state, now, from_away, False
        if state != "seated":
            self._react = None
        if state == "entering":                           # giriş süresi: Pear uzaktaysa koşu mesafeye göre uzar
            if self._start is None:
                self._walk_out = WALK_OUT
            else:
                dist = max(0.0, self._edge + 8.0 - self._start)
                self._walk_out = min(WALK_OUT_RANGE[1], max(WALK_OUT_RANGE[0], dist / RUN_SPEED))

    def _seated_frame(self, now: float) -> SceneFrame:
        if self._react is not None:
            anim, t0 = self._react
            el = now - t0
            if el < REACT_DUR:
                return _seated_react(anim, el)
            if el < REACT_DUR + GLASSES:
                return _seated_regain(el - REACT_DUR)
            self._react = None
        return _seated(now)

    def enter_duration(self) -> float:
        fade = 0.0 if self._start is not None else FADE_IN
        return ENTER_DUR - FADE_IN - WALK_OUT + fade + self._walk_out

    def _duration(self) -> float:
        return {"entering": self.enter_duration(), "leaving_short": LEAVE_SHORT_DUR, "returning_short": RETURN_SHORT_DUR,
                "leaving": LEAVE_AWAY_DUR if self._from_away else LEAVE_DUR}[self.state]

    def _next(self, want: str, now: float, reduce_motion: bool) -> None:
        """Kararlı durumdan (ya da geçiş bitince) istenen duruma doğru ilerle."""
        if self.state == "none":
            if want == "seated":
                self._begin("seated", now) if reduce_motion else self._begin("entering", now)
        elif self.state == "seated":
            if want == "away":
                self._begin("away", now) if reduce_motion else self._begin("leaving_short", now)
            elif want == "none":
                self.reset() if reduce_motion else self._begin("leaving", now)
        elif self.state == "away":
            if want == "seated":
                self._begin("seated", now) if reduce_motion else self._begin("returning_short", now)
            elif want == "none":
                self.reset() if reduce_motion else self._begin("leaving", now, from_away=True)

    def update(self, now: float, want: str, reduce_motion: bool, edge: float = CANVAS_W, start: float | None = None) -> SceneFrame | None:
        self._edge = edge                                 # tuval sağ ucu (ekran kenarına kadar uzayabilir)
        if self.state == "none":
            self._start = start                           # giriş başlarsa Pear'ın gerçek konumu (sahne koordinatı); yoksa None
        for _ in range(4):                                # geçişler zincirleme biterse (uzun gizlilik, atla) hızlı ilerle
            if self.state in TRANSITIONAL:
                if reduce_motion or self._skip or now - self._t0 >= self._duration():
                    done = {"entering": "seated", "leaving_short": "away", "returning_short": "seated", "leaving": "none"}[self.state]
                    if done == "none":
                        self.reset()
                    else:
                        self._begin(done, now)
                    self._next(want, now, reduce_motion)
                    continue
                break
            before = self.state
            self._next(want, now, reduce_motion)
            if self.state == before or self.state in TRANSITIONAL or self.state == "none":
                break
        if self.state == "none":
            return None
        t = max(0.0, now - self._t0)
        if reduce_motion and self.state in ("seated", "away"):
            frame = _static_frame(self.state, now)
        elif self.state == "entering":
            frame = _entering(t, self._edge, self._start, self._walk_out)
        elif self.state == "leaving_short":
            frame = _leaving_short(t)
        elif self.state == "returning_short":
            frame = _returning_short(t)
        elif self.state == "leaving":
            frame = _leaving(t, self._from_away)
        elif self.state == "seated":
            frame = self._seated_frame(now)
        else:
            frame = _away(now)
        self.last_pose = frame.pear
        return frame


# ---- yerleşim (fiziksel piksel) --------------------------------------------------------------------------------------
def _pick_area(areas: list[tuple[int, int, int, int]], x: float) -> tuple[int, int, int, int]:
    for area in areas:
        if area[0] <= x <= area[2]:
            return area
    return min(areas, key=lambda a: min(abs(x - a[0]), abs(x - a[2])))


def place_scene(area: tuple[int, int, int, int], widget: tuple[int, int, int, int] | None, scale: float, width: int,
                prev_left: float | None, margin: int = 16, gap: int = 8) -> int:
    """Sahnenin sol kenarı (fiziksel px). Sahne bir kez yerleşir ve **yalnızca Odak Köşesi pencereye değerse** kayar (K-39):
    köşe üstte ya da altta, ekranın neresinde olursa olsun, sahne taban çizgisindeki bandına girmedikçe yerinde durur.
    İlk yerleşim: köşe aynı bandda ise onun ekran ortasına bakan yanı; değilse köşe sütununun dibi. Engellenince bulunduğu tarafa
    kayar (sol/sağ); orada yer yoksa pencerenin öbür yanına geçer (köşe ekranın yarısını aşınca sağa da kayabilir)."""
    lo, hi = area[0], max(area[0], area[2] - width)
    mid = (area[0] + area[2]) / 2
    band_top = area[3] - SCENE_BAND_UP * scale

    def clamp(x: float) -> int:
        return int(round(max(lo, min(hi, x))))

    def in_band() -> bool:
        return bool(widget) and widget[3] > band_top and widget[1] < area[3]

    def obstructs(left: float) -> bool:
        return in_band() and widget[2] + gap > left and widget[0] - gap < left + width

    if prev_left is None:
        if not widget:
            return clamp(area[2] - margin - width)
        right_half = (widget[0] + widget[2]) / 2 >= mid
        if in_band():
            return clamp(widget[0] - gap - width if right_half else widget[2] + gap)
        return clamp(area[2] - margin - width if right_half else area[0] + margin)
    left = clamp(prev_left)
    if not obstructs(left):
        return left
    to_left, to_right = widget[0] - gap - width, widget[2] + gap
    order = (to_left, to_right) if left + width / 2 <= (widget[0] + widget[2]) / 2 else (to_right, to_left)
    for cand in order:
        if lo <= cand <= hi:
            return int(round(cand))
    return clamp(order[0])


def plan_site(areas: list[tuple[int, int, int, int]], widget: tuple[int, int, int, int] | None, corner: str | None,
              scale: float, pear_cx: float, margin: int = 16, gap: int = 8, bleed: bool = False,
              reach_x: float | None = None, prev_left: float | None = None) -> Site | None:
    """Sahnenin ekrandaki yeri (yerleşim kuralı `place_scene`). `prev_left`: önceki yerleşim (verilirse sahne yalnızca engellenirse kayar).
    Tuval, sahne ekranın sol yarısındaysa aynalanır (Pear en yakın ekran kenarından çıkar). Her zaman çalışma alanının içinde ve
    monitörün taban çizgisinde (görev çubuğu üstü). `corner` yalnızca uyumluluk için alınır; yerleşim köşe adına değil konuma bağlıdır."""
    if not areas:
        return None
    anchor_x = (widget[0] + widget[2]) / 2 if widget else pear_cx
    area = _pick_area(areas, anchor_x)
    width, height = int(round(CANVAS_W * scale)), int(round(CANVAS_H * scale))
    left = place_scene(area, widget, scale, width, prev_left, margin, gap)
    scene_x = left
    mirrored = left + width / 2 < (area[0] + area[2]) / 2
    floor_y = area[3]
    bottom = floor_y + int(round((FRAME - GROUND) * scale))
    canvas_w, lead = float(CANVAS_W), 0.0
    if bleed:                                            # tuval, masa tarafının karşısındaki ekran kenarına kadar uzar (Pear dışarı çıkar)
        scene_left, scene_right = left, left + width
        win_left, win_right = (area[0], scene_right) if mirrored else (scene_left, area[2])
        if reach_x is not None:                          # Pear sahneye göre uzak tarafta ise pencere onu da kapsar (bulunduğu yerden koşsun)
            pad = 56 * scale
            if not mirrored and reach_x - pad < win_left:
                new_left = max(area[0], int(reach_x - pad))
                lead, win_left = (win_left - new_left) / scale, new_left
            elif mirrored and reach_x + pad > win_right:
                new_right = min(area[2], int(reach_x + pad))
                lead, win_right = (new_right - win_right) / scale, new_right
        if win_right - win_left > width:
            left, width, canvas_w = win_left, int(win_right - win_left), (win_right - win_left) / scale
    return Site(int(left), int(bottom - height), width, height, int(floor_y), mirrored, float(scale), area, canvas_w, bleed, lead, int(scene_x))


def canvas_to_screen_x(site: Site, canvas_x: float) -> float:
    """Tuval x'i (kare merkezi için pose.x + 48) -> ekran x (aynalamayı hesaba katar)."""
    wx = canvas_x + site.lead
    cx = (site.canvas_w - wx) if site.mirrored else wx
    return site.left + cx * site.scale


def screen_to_canvas_x(site: Site, screen_x: float) -> float:
    """`canvas_to_screen_x`'in tersi: ekran x'i -> tuval x'i (sahne koordinatı; lead'den dolayı negatif olabilir)."""
    wx = (screen_x - site.left) / site.scale
    cx = (site.canvas_w - wx) if site.mirrored else wx
    return cx - site.lead
