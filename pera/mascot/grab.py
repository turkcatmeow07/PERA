"""Pear'ı fareyle tutma: sap/gövde bölgesi ve sürükleme animasyonu seçimi (saf mantık, Qt yok; `09_PEAR_DUZENLEME.md` §2).

Koordinatlar 96×96 sprite karesindedir; pencere boyutuna göre ölçeklenir.
"""
from __future__ import annotations

FRAME = 96
# Dinlenme pozunda yaprak+sap (idle karesinden ölçüldü: yaprak x 47–58 / y 27–42, sap x 45–47 / y 43–48); kenar payı eklenmiş.
SAP_RECT = (38, 20, 66, 50)          # (sol, üst, sağ, alt)
HOLD_SAP = (46, 36)                  # dragged* karelerinin tutma noktası (manifest `hold`)
HOLD_BODY = (48, 60)                 # held_body* karelerinin tutma noktası (manifest `hold`)
LEAN_SPEED = 150.0                   # px/s (ölçek 1,0): bundan hızlı yatay sürüklemede sola/sağa eğik kare


def grab_kind(sx: float, sy: float) -> str:
    """Basış noktası (96'lık sprite koordinatında) yaprak+sap bölgesindeyse 'sap', değilse 'body'."""
    left, top, right, bottom = SAP_RECT
    return "sap" if left <= sx <= right and top <= sy <= bottom else "body"


def drag_hint(kind: str, vx: float, size: int) -> str:
    """Sürüklenirken oynayacak animasyon: sapta `dragged`, gövdede `held_body`; yatay hıza göre `_l` / `_r`."""
    base = "dragged" if kind == "sap" else "held_body"
    limit = LEAN_SPEED * (max(1, size) / 132.0)
    if vx <= -limit:
        return base + "_l"
    if vx >= limit:
        return base + "_r"
    return base
