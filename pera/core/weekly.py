"""Haftalık özet metni (panoya kopyalanır; istenirse bir arkadaşa yapıştırılır).

Yalnızca sayılar ve süreler içerir: uygulama adı, pencere başlığı, gerekçe metni yoktur.
"""
from __future__ import annotations

import datetime as dt

from . import dayplan, focusstats, garden
from .clock import day_bounds, fmt_duration

_DAYS = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]


def build_weekly_summary(brain, now: dt.datetime) -> str:
    store = brain.store
    today = now.date()
    start = today - dt.timedelta(days=6)
    lo, _ = day_bounds(start)
    _, hi = day_bounds(today)
    lines = [f"Pera haftalık özet ({start:%d.%m} – {today:%d.%m})", ""]

    nights = []
    wake_done = 0
    for back in range(7, 0, -1):
        anchor = today - dt.timedelta(days=back)
        state = store.night_get(anchor.isoformat())
        if not state:
            continue
        nights.append((anchor, int(state.get("open_s", 0) or 0), bool(state.get("fired"))))
        if state.get("wake_done"):
            wake_done += 1
    if nights:
        lines.append("Geceler (yatma saatinden sonra açık kalma):")
        for anchor, open_s, ran in nights:
            if open_s >= 60:
                lines.append(f"- {_DAYS[anchor.weekday()]}: {fmt_duration(open_s)} açık kaldı")
            elif ran or open_s == 0:
                lines.append(f"- {_DAYS[anchor.weekday()]}: zamanında kapandı")
        clean = sum(1 for _a, s, _r in nights if s < 60)
        total = sum(s for _a, s, _r in nights)
        lines.append(f"Temiz gece: {clean}/{len(nights)}; toplam geç kalma: {fmt_duration(total)}")
        lines.append("")

    if nights:
        lines.append(f"Uyanış görevi: {wake_done}/{len(nights)} sabah tamamlandı")
        lines.append("")
    forced = sum(1 for r in store.reminder_rows(lo, hi) if r["kind"] == "forced_shutdown")
    kinds: dict[str, int] = {}
    for row in store.snooze_list(300):
        if lo <= row["start_ts"] < hi:
            kinds[row["kind"]] = kinds.get(row["kind"], 0) + 1
    killed = brain.kill_count(lo, hi)
    lines.append(f"Zorunlu kapanış: {forced} kez" + (f"; Pera izinsiz kapatıldı: {killed} kez (toplam yaklaşık {max(1, brain.kill_downtime_s(lo, hi) // 60)} dk kapalı kaldı)" if killed else ""))
    lines.append(f"Haftalık hak: {'kullanıldı' if kinds.get('pass') else 'kullanılmadı'}; ek süre: {kinds.get('grace', 0)}; "
                 f"Pera'dan çıkış: {kinds.get('exit', 0)}")
    aware = [r for r in store.reminder_rows(lo, hi) if r["kind"] == "awareness" and r["action"] in ("dismiss", "later")]
    if aware:
        lines.append(f"Farkındalık anı: {len(aware)} kez; {sum(1 for r in aware if r['action'] == 'later')} kez vazgeçtin")
    soft = kinds.get("minutes", 0) + kinds.get("today", 0) + kinds.get("postpone", 0)
    lines.append(f"Susturma/erteleme: {soft}")

    debt = brain.sleep_debt(now)
    if debt["nights"]:
        lines.append(f"Tahmini uyku borcu (hedef {debt['target_s'] // 3600} sa): {fmt_duration(debt['debt_s'])}")
    if brain.settings.get("budget", "enabled"):
        days = [brain.screen_today(now - dt.timedelta(days=i)) for i in range(7)]
        used = [d["used_s"] for d in days if d["used_s"]]
        if used:
            lines.append(f"Ekran: günde ortalama {fmt_duration(sum(used) // len(used))} aktif kullanım")
    phone = [c["phone_min"] for c in store.daily_checkins(start.isoformat(), today.isoformat()) if c.get("phone_min")]
    if phone:
        lines.append(f"Telefon: günde ortalama {fmt_duration(sum(phone) // len(phone) * 60)} ({len(phone)} gün kayıtlı)")
    pears = sum(n for _d, n in garden.week_pears(store, today))
    focus_min = sum(garden.focus_minutes_for_day(store, start + dt.timedelta(days=i)) for i in range(7))
    lines.append("")
    lines.append(f"Odak: {pears} oturum, toplam {fmt_duration(focus_min * 60)}")
    week_rows = store.focus_rows(lo, hi)
    plan_line = focusstats.planning_line(focusstats.planning_avg_s(week_rows))
    run_line = focusstats.uninterrupted_line(focusstats.uninterrupted_summary(week_rows))
    lines.extend(x for x in (plan_line, run_line) if x)             # yalnızca sayılar; amaç/not metni yok
    plan_pairs = [(int(c["plan_focus_min"]), garden.focus_minutes_for_day(store, dt.date.fromisoformat(c["day"])))
                  for c in store.daily_checkins(start.isoformat(), today.isoformat()) if c.get("plan_focus_min")]
    if (pl := dayplan.weekly_line(plan_pairs)):
        lines.append(pl)                                            # nötr dil; sınav/teslim adı özete girmez (T8.3, T8.4)
    verified = unverified = 0
    for i in range(7):
        stats = brain.break_stats(start + dt.timedelta(days=i))
        verified += stats["verified"]
        unverified += stats["unverified"]
    lines.append(f"Mola: {verified} gerçekten alındı, {unverified} ekran başında geçti")
    return "\n".join(lines)
