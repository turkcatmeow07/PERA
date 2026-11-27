"""Logo simgelerini üretir: assets/brand/*.png ve pera.ico.  Kullanım: python tools/make_icons.py"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PIL import Image, ImageDraw  # noqa: E402

from pera.brandshapes import PALETTES, polygons  # noqa: E402

OUT = ROOT / "assets" / "brand"
SS = 4  # süper örnekleme


def render(variant: str, size: int) -> Image.Image:
    bg, body_c, stem_c, leaf_c = PALETTES[variant]
    big = size * SS
    scale = big / 256.0
    canvas = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    layer = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    polys = polygons()
    for name, color in (("body", body_c), ("stem", stem_c), ("leaf", leaf_c)):
        draw.polygon([(x * scale, y * scale) for x, y in polys[name]], fill=color)
    if bg:
        tile = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(tile).rounded_rectangle((0, 0, big - 1, big - 1), radius=int(58 * scale), fill=bg)
        mask = tile.getchannel("A")
        canvas = tile
        clipped = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        clipped.paste(layer, (0, 0), layer)
        clipped.putalpha(Image.composite(clipped.getchannel("A"), Image.new("L", (big, big), 0), mask))
        canvas = Image.alpha_composite(canvas, clipped)
    else:
        # Şeffaf simge: gövdeyi tuvalin altında kes, küçük boyutta okunsun
        crop = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        crop.paste(layer.crop((0, 0, big, int(238 * scale))), (0, 0))
        canvas = crop
    return canvas.resize((size, size), Image.LANCZOS)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for variant in PALETTES:
        for size in (16, 24, 32, 48, 64, 128, 256):
            if variant.startswith("tray") and size > 64:
                continue
            render(variant, size).save(OUT / f"pera-{variant}-{size}.png")
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    render("app", 256).save(OUT / "pera.ico", format="ICO", sizes=sizes)
    # Önizleme levhası
    sheet = Image.new("RGBA", (5 * 140 + 20, 280), (127, 127, 127, 255))
    for i, variant in enumerate(PALETTES):
        sheet.alpha_composite(render(variant, 128), (10 + i * 140, 10))
        sheet.alpha_composite(render(variant, 32), (10 + i * 140, 160))
        sheet.alpha_composite(render(variant, 16), (60 + i * 140, 160))
    sheet.save(OUT / "preview.png")
    print("Simgeler üretildi:", OUT)


if __name__ == "__main__":
    main()
