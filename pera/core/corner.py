"""Odak Köşesi geometrisi (Qt'siz, Windows'tan bağımsız). Konum modeli: köşe + mesafe.

Rect = (sol, üst, sağ, alt). Birim tutarlıdır: arayüz mantıksal piksel, Pear yüzeyi fiziksel piksel verir; dönüşüm
`to_logical` / `to_physical` ile yapılır (Win32 koordinatı fiziksel, Qt yerleşimi mantıksaldır; kendi dönüşümünü uydurma).
Pencere hiçbir koşulda çalışma alanının dışında kalmaz (`clamp_to_area`).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

from ..mascot.rails import Rail

Rect = tuple[int, int, int, int]

CORNERS = ("br", "bl", "tr", "tl")
DEFAULT_CORNER = "br"
DEFAULT_MARGIN = 16
MARGIN_MAX = 200
MIN_CARD_HEIGHT = 48                       # sıkışan en eski bildirim kartının en küçük yüksekliği
FALLBACK_AREA: Rect = (0, 0, 1280, 720)    # hiç ekran bilgisi yoksa


@dataclass(frozen=True)
class Area:
    """Bir monitörün çalışma alanı (görev çubuğu hariç)."""
    key: str
    rect: Rect
    primary: bool = False


def width(r: Rect) -> int:
    return r[2] - r[0]


def height(r: Rect) -> int:
    return r[3] - r[1]


def _center(r: Rect) -> tuple[float, float]:
    return (r[0] + r[2]) / 2.0, (r[1] + r[3]) / 2.0


def _clamp_margin(value: int) -> int:
    return max(0, min(MARGIN_MAX, int(value)))


def anchor_rect(work_area: Rect, size: tuple[int, int], corner: str, margin: tuple[int, int]) -> Rect:
    """Pencereyi seçilen köşeye, verilen kenar boşluğuyla yerleştirir."""
    w, h = max(1, int(size[0])), max(1, int(size[1]))
    mx, my = _clamp_margin(margin[0]), _clamp_margin(margin[1])
    corner = corner if corner in CORNERS else DEFAULT_CORNER
    left = work_area[0] + mx if corner in ("bl", "tl") else work_area[2] - mx - w
    top = work_area[1] + my if corner in ("tl", "tr") else work_area[3] - my - h
    return (left, top, left + w, top + h)


def nearest_corner(work_area: Rect, rect: Rect) -> str:
    """Bırakılan dikdörtgenin merkezine göre en yakın köşe."""
    cx, cy = _center(rect)
    ax, ay = _center(work_area)
    vertical = "t" if cy < ay else "b"
    horizontal = "l" if cx < ax else "r"
    return vertical + horizontal


def margin_from_rect(work_area: Rect, rect: Rect, corner: str) -> tuple[int, int]:
    """Dikdörtgenin seçilen köşeye uzaklığı (negatifse 0, en çok 200)."""
    corner = corner if corner in CORNERS else DEFAULT_CORNER
    mx = rect[0] - work_area[0] if corner in ("bl", "tl") else work_area[2] - rect[2]
    my = rect[1] - work_area[1] if corner in ("tl", "tr") else work_area[3] - rect[3]
    return _clamp_margin(mx), _clamp_margin(my)


def _contains(r: Rect, x: float, y: float) -> bool:
    return r[0] <= x < r[2] and r[1] <= y < r[3]


def _distance_sq(r: Rect, x: float, y: float) -> float:
    dx = max(r[0] - x, 0, x - r[2])
    dy = max(r[1] - y, 0, y - r[3])
    return dx * dx + dy * dy


def choose_area(areas: Sequence[Area], hint_point: tuple[float, float] | None = None,
                hint_monitor: str | None = None) -> Area:
    """Kayıtlı monitör varsa o; yoksa ipucu noktasını içeren ya da ona en yakın; yoksa birincil; yoksa ilk. Liste boşsa yedek alan."""
    areas = list(areas)
    if not areas:
        return Area("fallback", FALLBACK_AREA, True)
    if hint_monitor:
        for a in areas:
            if a.key == hint_monitor:
                return a
    if hint_point is not None:
        x, y = hint_point
        for a in areas:
            if _contains(a.rect, x, y):
                return a
        return min(areas, key=lambda a: _distance_sq(a.rect, x, y))
    for a in areas:
        if a.primary:
            return a
    return areas[0]


def clamp_to_area(rect: Rect, area: Rect) -> Rect:
    """Dikdörtgeni çalışma alanının içine sokar; alandan büyükse küçültür. Asla dışarı taşmaz."""
    w = min(width(rect), width(area))
    h = min(height(rect), height(area))
    left = min(max(rect[0], area[0]), area[2] - w)
    top = min(max(rect[1], area[1]), area[3] - h)
    return (left, top, left + w, top + h)


def resolve_rect(cfg: dict, areas: Sequence[Area], size: tuple[int, int]) -> Rect:
    """Kayıtlı `köşe + mesafe`den pencere konumunu üretir. Çözünürlük, monitör düzeni, ölçek ya da görev çubuğu değişince
    yeniden çağrılır. Kayıtlı monitör yoksa birincil monitöre düşer."""
    area = choose_area(areas, hint_monitor=cfg.get("monitor"))
    rect = anchor_rect(area.rect, size, cfg.get("corner", DEFAULT_CORNER),
                       (cfg.get("margin_x", DEFAULT_MARGIN), cfg.get("margin_y", DEFAULT_MARGIN)))
    return clamp_to_area(rect, area.rect)


def snap_drop(areas: Sequence[Area], rect: Rect) -> dict:
    """Sürükleyip bırakınca: bırakılan konumdaki monitör, en yakın köşe ve yeni mesafe. Ayarlara yazılacak sözlük."""
    area = choose_area(areas, hint_point=_center(rect))
    corner = nearest_corner(area.rect, rect)
    mx, my = margin_from_rect(area.rect, rect, corner)
    return {"corner": corner, "margin_x": mx, "margin_y": my, "monitor": area.key}


def to_logical(rect: Rect, scale: float) -> Rect:
    """Fiziksel pikselden mantıksal piksele (ekran ölçeği `scale`, örn. 1,25)."""
    s = scale if scale > 0 else 1.0
    return tuple(int(round(v / s)) for v in rect)            # type: ignore[return-value]


def to_physical(rect: Rect, scale: float) -> Rect:
    s = scale if scale > 0 else 1.0
    return tuple(int(round(v * s)) for v in rect)            # type: ignore[return-value]


def toast_stack(widget_rect: Rect, toast_sizes: Sequence[tuple[int, int]], area: Rect, corner: str,
                gap: int = 8, reserve: Rect | None = None) -> list[Rect | None]:
    """Bildirim kartlarını pencerenin ekran ortasına bakan tarafına dizer (alt köşelerde yukarı, üst köşelerde aşağı).

    `toast_sizes` eskiden yeniye sıralıdır; en yeni kart pencereye en yakın durur. Kartlar üst üste binmez; Pear dikdörtgeni
    (`reserve`) boş bırakılır. Sığmayan en eski kart önce sıkışır (en az `MIN_CARD_HEIGHT`), o da sığmazsa `None` döner (kapatılır).
    Dönen liste `toast_sizes` ile aynı sıradadır.
    """
    corner = corner if corner in CORNERS else DEFAULT_CORNER
    down = corner in ("tl", "tr")                           # üst köşelerde kartlar aşağı dizilir
    right = corner in ("br", "tr")
    out: list[Rect | None] = [None] * len(toast_sizes)
    cursor = widget_rect[3] + gap if down else widget_rect[1] - gap
    for index in range(len(toast_sizes) - 1, -1, -1):       # en yeniden en eskiye
        w, h = max(1, int(toast_sizes[index][0])), max(1, int(toast_sizes[index][1]))
        w = min(w, width(area))
        left = widget_rect[2] - w if right else widget_rect[0]
        left = min(max(left, area[0]), area[2] - w)
        if reserve is not None and left < reserve[2] and left + w > reserve[0]:
            cursor = max(cursor, reserve[3] + gap) if down else min(cursor, reserve[1] - gap)
        room = (area[3] - cursor) if down else (cursor - area[1])
        if room < MIN_CARD_HEIGHT:
            break                                           # daha eski kartlara da yer yok
        use_h = min(h, room)
        top = cursor if down else cursor - use_h
        rect = (left, top, left + w, top + use_h)
        out[index] = rect
        cursor = rect[3] + gap if down else rect[1] - gap
    return out


def pear_surface(widget_rect: Rect) -> Rail:
    """Pear'ın üstünde durabileceği yüzey: pencerenin üst kenarı (fiziksel piksel verilirse fiziksel döner)."""
    return Rail(int(widget_rect[0]), int(widget_rect[2]), int(widget_rect[1]), "corner")


def surface_follow(prev_rail: Rail | None, new_rail: Rail | None, tolerance: int = 12,
                   bounds: Rect | None = None) -> str:
    """Widget boyut/konum değişince Pear ne yapsın? `stay` (≤12 px oynadı), `slide` (Pear birlikte taşınır), `drop` (yüzey kayboldu
    ya da makul olmayan bir yere gitti: doğal düşüş). Mevcut `find_contact_rail` toleransına dokunmaz; widget için ayrı kural."""
    if new_rail is None:
        return "drop"
    if prev_rail is None:
        return "stay"
    shift = max(abs(new_rail.left - prev_rail.left), abs(new_rail.right - prev_rail.right), abs(new_rail.y - prev_rail.y))
    if shift <= tolerance:
        return "stay"
    if bounds is not None:
        inside = new_rail.left < bounds[2] and new_rail.right > bounds[0] and bounds[1] <= new_rail.y <= bounds[3]
        if not inside or shift > max(width(bounds), height(bounds)):
            return "drop"
    return "slide"
