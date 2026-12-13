"""Geçmiş sayfasının Tur 10 verileri: etki raporu satırları, haftalık kart, gün dokusu haritaları, oyun süreleri.

`Brain`/`Store` okur, saf modüllere (`effects`, `cardstats`, `tiles`, `gamestats`) besler; Qt yok. Uygulama adı yalnızca kullanıcının seçtiği oyunlar için okunur.
"""
from __future__ import annotations

import datetime as dt

from . import cardstats, effects, gamestats, garden, usage
from .clock import to_epoch


def energy_maps(store, year: int, month: int) -> tuple[dict[str, int], set[str]]:
    """O ay için (gün → enerji, zor gün kümesi)."""
    first = dt.date(year, month, 1)
    last = dt.date(year + (month == 12), month % 12 + 1, 1) - dt.timedelta(days=1)
    energy = {c["day"]: int(c["energy"]) for c in store.daily_checkins(first.isoformat(), last.isoformat()) if c.get("energy")}
    hard = {(first + dt.timedelta(days=i)).isoformat() for i in range((last - first).days + 1)
            if store.get_meta(f"hard_day:{(first + dt.timedelta(days=i)).isoformat()}") == "1"}
    return energy, hard


def effect_rows(brain, now: dt.datetime, days: int = 45) -> list[effects.DayRow]:
    store = brain.store
    today = now.date()
    start = today - dt.timedelta(days=days)
    checks = {c["day"]: c for c in store.daily_checkins(start.isoformat(), today.isoformat())}
    rows = []
    for i in range(days + 1):
        d = start + dt.timedelta(days=i)
        c = checks.get(d.isoformat(), {})
        night = store.night_get(d.isoformat())
        open_s = int(night.get("open_s", 0) or 0) if night else None
        rows.append(effects.DayRow(d.isoformat(), garden.focus_minutes_for_day(store, d), c.get("phone_min"), open_s, c.get("energy")))
    return rows


def effect_lines(brain, now: dt.datetime) -> list[str]:
    return effects.build(effect_rows(brain, now))


def game_totals(brain, now: dt.datetime, days: int) -> list[tuple[str, int]]:
    """Son `days` günde kullanıcının seçtiği oyunların toplam aktif süresi. Takip kapalıysa boş."""
    games = brain.settings.get("games", "apps")
    if not games or not brain.settings.get("tracking", "enabled"):
        return []
    merged: dict[str, int] = {}
    for r in usage.week_totals(brain.store, now.date(), days, to_epoch(now)):
        for app, secs in r.apps:
            merged[app] = merged.get(app, 0) + secs
    return gamestats.totals(list(merged.items()), games)


def week_card(brain, now: dt.datetime) -> cardstats.Card:
    store, today = brain.store, now.date()
    start = today - dt.timedelta(days=6)
    days = [start + dt.timedelta(days=i) for i in range(7)]
    focus = [garden.focus_minutes_for_day(store, d) for d in days]
    pears = sum(n for _d, n in garden.week_pears(store, today))
    nights = clean = 0
    for back in range(7, 0, -1):
        st = store.night_get((today - dt.timedelta(days=back)).isoformat())
        if st:
            nights += 1
            clean += int(int(st.get("open_s", 0) or 0) < 60)
    checks = {c["day"]: c for c in store.daily_checkins(start.isoformat(), today.isoformat())}
    phone = [c["phone_min"] for c in checks.values() if c.get("phone_min")]
    screen = []
    if brain.settings.get("budget", "enabled"):
        screen = [u for u in (brain.screen_today(now - dt.timedelta(days=i))["used_s"] for i in range(7)) if u]
    verified = unverified = 0
    for d in days:
        b = brain.break_stats(d)
        verified += b["verified"]; unverified += b["unverified"]
    games_s = gamestats.total_seconds(game_totals(brain, now, 7)) or None
    return cardstats.build(start, today, focus_by_day=focus, pears=pears, clean_nights=clean if nights else None, nights=nights,
                           phone_avg_min=(sum(phone) // len(phone)) if phone else None,
                           screen_avg_s=(sum(screen) // len(screen)) if screen else None,
                           energy_by_day=[int((checks.get(d.isoformat()) or {}).get("energy") or 0) for d in days],
                           verified_breaks=verified, unverified_breaks=unverified, games_s=games_s)
