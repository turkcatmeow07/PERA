"""Pear ölçümü (T9.3): kare yükleme süresi, önbellek isabeti/bellek ve fizik adımı CPU süresi. Linux, ekransız:

    QT_QPA_PLATFORM=offscreen python3 tools/bench_pear.py

Önce ölç, sonra hedef sayı koy (`context/09_PEAR_DUZENLEME.md` §3). Windows'ta farklı çıkar.
"""
from __future__ import annotations

import os
import resource
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtGui import QGuiApplication  # noqa: E402

from pera.mascot.body import PetBody  # noqa: E402
from pera.mascot.rails import Rail  # noqa: E402
from pera.ui.pet import CACHE_BUDGET_BYTES, SpriteBank, WARM_ANIMS  # noqa: E402

MB = 1024 * 1024
# Tipik bir tutma/düşme/mola geçiş dizisi (her biri birkaç kare gösterilir)
SEQUENCE = ["idle", "walk", "idle_hum", "grab", "dragged", "dragged_l", "dragged_r", "held_body", "held_body_l", "held_body_r",
            "thrown", "fall", "land_hard", "scared", "calm_breath", "idle", "walk", "ex_jack", "ex_arms", "ex_squat", "ex_bend",
            "ex_neck", "ex_curl", "ex_tuck", "drink_water", "tired_pant", "calm_breath", "wave", "idle"] * 3


def rss_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


def timeit(fn, repeat: int = 1) -> float:
    t0 = time.perf_counter()
    for _ in range(repeat):
        fn()
    return (time.perf_counter() - t0) * 1000 / repeat


def main() -> None:
    app = QGuiApplication([])
    print("== Kare yükleme (şerit çözme + tüm kareleri ölçekleme, ms) ==")
    for size in (132, 264):
        bank = SpriteBank()
        rows = []
        for name in ("idle", "walk", "dragged", "held_body", "ex_jack", "calm_breath"):
            def full(n=name):
                b = SpriteBank()
                lazy = b.frames(n, size, False, 1.0)
                for i in range(len(lazy)):
                    lazy[i]
            def first(n=name):
                b = SpriteBank()
                b.frames(n, size, False, 1.0)[0]
            rows.append((name, bank.info(name)["frames"], timeit(full), timeit(first)))
        print(f"ölçek {size / 132:.0f} ({size}px)")
        for name, frames, t_full, t_first in rows:
            print(f"  {name:12s} {frames:4d} kare  hepsi {t_full:7.1f} ms   ilk kare (tembel) {t_first:6.1f} ms")
    print("\n== Önbellek: geçiş dizisi (tüm kareler gösterilirse en kötü durum), bütçeye göre ==")
    for size in (132, 264):
        for budget_mb in (24, 48, 96):
            bank = SpriteBank(budget_bytes=budget_mb * MB)
            t0 = time.perf_counter()
            for name in SEQUENCE:
                if not bank.has(name):
                    continue
                lazy = bank.frames(name, size, False, 1.0)
                for i in range(0, len(lazy), 6):                 # her animasyondan örnek kareler
                    lazy[i]
            ms = (time.perf_counter() - t0) * 1000
            st = bank.stats
            hit = st["hit"] / max(1, st["hit"] + st["miss"])
            print(f"ölçek {size / 132:.0f}  bütçe {budget_mb:3d} MB  isabet %{hit * 100:4.0f}  atılan {st['evict']:3d}  bellek {bank.total_bytes() / MB:5.1f} MB  süre {ms:7.0f} ms")
    print("\n== Isıtma (ölçek 1): şerit çözme, ms ==")
    bank = SpriteBank()
    t = timeit(lambda: [bank.warm(n, 132, 1.0) for n in WARM_ANIMS])
    print(f"  {len(WARM_ANIMS)} şerit toplam {t:.0f} ms, bellek {bank.total_bytes() / MB:.1f} MB (varsayılan bütçe {CACHE_BUDGET_BYTES // MB} MB)")
    print("\n== Fizik adımı (saf mantık, 10.000 adım) ==")
    body = PetBody(132, (0, 0, 1920, 1080))
    body.set_rails([Rail(0, 1920, 1000, "floor")])
    body.place_on(body.rails[0], 900)
    ms = timeit(lambda: [body.update(0.08, wander=True, speed=1.0) for _ in range(10_000)])
    print(f"  toplam {ms:.0f} ms, adım başına {ms * 1000 / 10_000:.1f} µs (80 ms adımda yük: %{ms / 10_000 / 80 * 100:.4f})")
    print(f"\nEn yüksek bellek (RSS): {rss_mb():.0f} MB")
    del app


if __name__ == "__main__":
    main()
