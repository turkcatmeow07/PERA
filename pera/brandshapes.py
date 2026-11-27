"""Pera logosunun geometrisi (256x256 tuval). Hem Qt çizimi hem simge üretimi bunu kullanır.

Armudun yalnızca tepesi görünür; sap bir direk, yaprak ise zirveye dikilmiş bayrak gibi durur.
"""
from __future__ import annotations

Point = tuple[float, float]

# Komutlar: ("M", x, y) | ("L", x, y) | ("C", x1, y1, x2, y2, x, y) | ("Z",)
BODY = [("M", 94, 152), ("C", 94, 134, 112, 126, 128, 126), ("C", 144, 126, 162, 134, 162, 152),
        ("C", 162, 184, 200, 204, 200, 249), ("L", 200, 300), ("L", 56, 300), ("L", 56, 249),
        ("C", 56, 204, 94, 184, 94, 152), ("Z",)]
STEM = [("M", 124, 138), ("C", 121, 100, 125, 70, 131, 38), ("L", 141, 40),
        ("C", 137, 70, 134, 102, 134, 138), ("Z",)]
LEAF = [("M", 137, 46), ("C", 160, 28, 198, 30, 224, 52), ("C", 198, 72, 162, 70, 137, 58), ("Z",)]
SHAPES = {"body": BODY, "stem": STEM, "leaf": LEAF}


def flatten(commands: list[tuple], steps: int = 28) -> list[Point]:
    points: list[Point] = []
    cx = cy = 0.0
    for cmd in commands:
        op = cmd[0]
        if op in ("M", "L"):
            cx, cy = float(cmd[1]), float(cmd[2])
            points.append((cx, cy))
        elif op == "C":
            x1, y1, x2, y2, x3, y3 = (float(v) for v in cmd[1:])
            for i in range(1, steps + 1):
                t = i / steps
                u = 1 - t
                points.append((u**3 * cx + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t**3 * x3,
                               u**3 * cy + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t**3 * y3))
            cx, cy = x3, y3
    return points


def polygons() -> dict[str, list[Point]]:
    return {name: flatten(cmds) for name, cmds in SHAPES.items()}


# Renk paletleri: (zemin, armut, sap, yaprak). Zemin None ise şeffaf (tray).
PALETTES = {
    "app":        ("#25513A", "#E9E7A6", "#E9E7A6", "#B7DD7B"),   # her iki temada okunur
    "day":        ("#F2F4E8", "#C5D24A", "#6B5A36", "#2F6B46"),
    "night":      ("#14262A", "#E3DE9B", "#E3DE9B", "#8CCB92"),
    "tray_light": (None, "#27553A", "#27553A", "#27553A"),        # açık görev çubuğu için koyu
    "tray_dark":  (None, "#EDEBB0", "#EDEBB0", "#EDEBB0"),        # koyu görev çubuğu için açık
}
