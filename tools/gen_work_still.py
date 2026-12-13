"""Çalışma animasyonlarından yüzen elleri siler ve masa için 'daktilo eli' propu üretir (4.28.0, K-46).

Eski `working`/`working_glasses` karelerinde iki el gövdeden ayrı yüzüp dönüşümlü inip çıkıyordu; masada
"havada el sallama" gibi görünüyordu. Kaynak şeritler `assets/pear/sprites_src/` altında saklanır (orijinaller);
bu betik `assets/pear/sprites/` altındaki iki şeridi elsiz sürümle yeniden yazar ve `props/hands_type.png`'yi üretir.
Yalnızca derleme/araç bağımlılığıdır (Pillow). Çalıştır: python3 tools/gen_work_still.py
"""
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SRC, DST, PROPS = ROOT / "assets/pear/sprites_src", ROOT / "assets/pear/sprites", ROOT / "assets/pear/props"
FRAME = 96
# Gövdenin sol kenarı (kare içinde x) satıra göre; sağ kenar 95 - sol (gövde merkezi 47,5). Bunun dışındaki pikseller el sayılır.
LEFT_EDGE = {62: 28, 64: 26, 66: 25, 68: 24, 70: 23, 72: 22, 74: 22}
Y0, Y1 = 62, 74


def left_edge(y: int) -> int:
    ys = sorted(LEFT_EDGE)
    if y <= ys[0]:
        return LEFT_EDGE[ys[0]]
    for a, b in zip(ys, ys[1:]):
        if a <= y <= b:
            return round(LEFT_EDGE[a] + (LEFT_EDGE[b] - LEFT_EDGE[a]) * (y - a) / (b - a))
    return LEFT_EDGE[ys[-1]]


def erase_arms(name: str) -> None:
    strip = Image.open(SRC / f"{name}.png").convert("RGBA")
    out = strip.copy()
    px = out.load()
    for f in range(strip.width // FRAME):
        for y in range(Y0, Y1 + 1):
            le = left_edge(y)
            for x in list(range(0, le)) + list(range(95 - le + 1, FRAME)):
                px[f * FRAME + x, y] = (0, 0, 0, 0)
    out.save(DST / f"{name}.png")


def hands_prop() -> None:
    """İki kareli (128 px) daktilo elleri: kareler arasında eller 2 px yer değiştirir. Masa üstünde, kitabın iki yanında."""
    G, D = (76, 175, 80, 255), (46, 125, 50, 255)
    sheet = Image.new("RGBA", (256, 96), (0, 0, 0, 0))
    px = sheet.load()

    def hand(ox: int, oy: int, frame: int) -> None:
        shape = [".DDDDDD.", "DGGGGGGD", "DGGGGGGD", ".DDDDDD."]
        for dy, row in enumerate(shape):
            for dx, ch in enumerate(row):
                if ch != ".":
                    px[frame * 128 + ox + dx, oy + dy] = G if ch == "G" else D

    for frame in (0, 1):
        hand(36, 69 + (0 if frame == 0 else 2), frame)       # sol el
        hand(84, 69 + (2 if frame == 0 else 0), frame)       # sağ el
    sheet.save(PROPS / "hands_type.png")


if __name__ == "__main__":
    for n in ("working", "working_glasses"):
        erase_arms(n)
    hands_prop()
    print("tamam")
