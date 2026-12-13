"""Oyun süreleri (T10.3). Saf mantık: yalnızca zaten toplanan ön plan uygulama exe adı kullanılır; başlık/URL okunmaz.

Oyun listesini kullanıcı kendisi seçer (`games.apps`). Pera hangi uygulamanın oyun olduğuna kendisi karar vermez.
"""
from __future__ import annotations

from .categories import display_name

MAX_GAMES = 30


def clean_list(names) -> list[str]:
    """Küçük harfe çevirir, yinelenenleri atar, `.exe` yoksa ekler; en çok `MAX_GAMES`."""
    out: list[str] = []
    for raw in names or []:
        name = " ".join(str(raw).split()).casefold()
        if not name or len(name) > 80:
            continue
        if "." not in name:
            name += ".exe"
        if name not in out:
            out.append(name)
        if len(out) >= MAX_GAMES:
            break
    return out


def totals(apps: list[tuple[str, int]], games: list[str]) -> list[tuple[str, int]]:
    """`apps`: (uygulama, saniye). Yalnızca listedeki oyunlar, çoktan aza; okunur ad ile döner."""
    wanted = set(clean_list(games))
    merged: dict[str, int] = {}
    for app, secs in apps:
        if app and app.casefold() in wanted and secs > 0:
            merged[app.casefold()] = merged.get(app.casefold(), 0) + int(secs)
    return [(display_name(a), s) for a, s in sorted(merged.items(), key=lambda kv: (-kv[1], kv[0]))]


def total_seconds(rows: list[tuple[str, int]]) -> int:
    return sum(s for _n, s in rows)


def line(rows: list[tuple[str, int]], days: int, fmt) -> str:
    """Nötr tek satır; yargı yok. `fmt`: saniyeyi okunur süreye çeviren işlev."""
    if not rows:
        return "Seçtiğin oyunlardan kayıt yok."
    total = total_seconds(rows)
    return f"{days} günde toplam {fmt(total)}; günlük ortalama {fmt(total // max(1, days))}."
