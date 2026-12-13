from __future__ import annotations

import datetime as dt

from ...core import usage
from ...core.categories import display_name
from ...core.clock import day_bounds, fmt_duration, fmt_hhmm, from_epoch, to_epoch
from ..widgets import AppBars, BarChart, DayStrip, Legend, Section, Segmented, TabHost, button, label, vbox
from .common import Page, page_header
from .history_extras import HistoryExtras

TABS = ["Kullanım", "Gün dokusu ve raporlar"]

_AW_TEXT = {
    "disabled": "Kullanılmıyor", "ok": "Bağlı", "unreachable": "Ulaşılamıyor", "timeout": "Zaman aşımı",
    "missing_buckets": "Pencere/AFK izleyicisi eksik", "bad_response": "Beklenmeyen yanıt", "http": "Sunucu hatası",
    "config": "Adres geçersiz", "too_large": "Yanıt çok büyük",
}
_MODE_TEXT = {"off": "Takip kapalı", "aw": "ActivityWatch", "pera": "Pera takipçisi (yedek)",
              "none": "Veri toplanmıyor (yalnızca ActivityWatch seçili)"}


class UsagePage(HistoryExtras, Page):
    title = "Geçmiş"

    def __init__(self, ctx):
        super().__init__(ctx)
        self._target = None                      # sekme panellerine yönlendirme (`add`)
        self.add(page_header("Geçmiş", "Bilgisayarı ne kadar ve nasıl kullandığın; gün dokusu, etki raporu, oyun süreleri ve haftalık kart."))
        self.tabs = TabHost(TABS)
        self.add(self.tabs)
        self._target = self.tabs.panel(0)
        self.range = Segmented(["Bugün", "Dün", "Son 7 gün"], 0)
        self.range.changed.connect(lambda _i: self.refresh(True))
        self.add(self.range)
        self.disabled_note = label("Takip kapalı. Ayarlar sayfasından açabilirsin.", "muted", wrap=True)
        self.add(self.disabled_note)
        self.summary = label("", "muted", wrap=True)
        self.chart = BarChart(150)
        sec = Section("Etkinlik", "Aktif kullanım süresi. Çubuğun üstüne gelince değeri görürsün.")
        sec.add(self.chart)
        sec.add(self.summary)
        self.sec_chart = sec
        self.add(sec)
        self.strip = DayStrip()
        sec2 = Section("Günün akışı")
        sec2.add(self.strip)
        sec2.add(Legend([("active", "Aktif"), ("idle", "Boşta"), ("unknown", "Bilinmeyen")]))
        self.sec_strip = sec2
        self.add(sec2)
        self.apps = AppBars()
        sec3 = Section("Uygulamalar", "Yalnızca aktif süre sayılır. Uygulama adı dışında bir şey saklanmaz.")
        sec3.add(self.apps)
        self.sec_apps = sec3
        self.add(sec3)
        self.source = label("", "muted", wrap=True)
        self.gaps = label("", "muted", wrap=True)
        sec4 = Section("Veri kaynağı")
        sec4.add(self.source)
        sec4.add(self.gaps)
        sec4.add(button("Kaynak ayarlarını aç", "ghost", lambda: ctx.controller.go("settings")))
        self.add(sec4)
        self._target = self.tabs.panel(1)
        self._build_texture(ctx)
        self._build_effects(ctx)
        self._build_games(ctx)
        self._build_card(ctx)
        self._target = None
        self.tabs.changed.connect(lambda _i: self.refresh(True))
        self.finish()
        self._last = 0.0

    def add(self, item) -> None:
        if getattr(self, "_target", None) is not None:
            self._target.add(item)
        else:
            super().add(item)

    def open_tab(self, name: str) -> bool:
        return self.tabs.select_name(name)

    def refresh(self, force: bool = False) -> None:
        import time
        if not force and time.monotonic() - self._last < 15:
            return
        self._last = time.monotonic()
        if self.tabs.index() == 1:
            self._extras_refresh()
            return
        ctx = self.ctx
        enabled = ctx.settings.get("tracking", "enabled")
        for w in (self.sec_chart, self.sec_strip, self.sec_apps):
            w.setVisible(enabled)
        self.disabled_note.setVisible(not enabled)
        self._source_text()
        if not enabled:
            return
        now = ctx.now()
        now_ts = to_epoch(now)
        choice = self.range.index()
        if choice == 2:
            reports = usage.week_totals(ctx.store, now.date(), 7, now_ts)
            names = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]
            self.chart.set_data([r.active_s for r in reports], [names[r.day.weekday()] for r in reports], 6)
            total = sum(r.active_s for r in reports)
            self.summary.setText(f"Son 7 günde toplam {fmt_duration(total)} aktif kullanım; günlük ortalama "
                                 f"{fmt_duration(total / 7)}.")
            merged: dict[str, int] = {}
            for r in reports:
                for app, secs in r.apps:
                    merged[app] = merged.get(app, 0) + secs
            apps = sorted(merged.items(), key=lambda kv: -kv[1])
            self.sec_strip.setVisible(False)
        else:
            day = now.date() - dt.timedelta(days=choice)
            report = usage.day_report(ctx.store, day, now_ts if choice == 0 else None)
            self.chart.set_data(report.hourly_active, [f"{h:02d}" for h in range(24)],
                                now.hour if choice == 0 else -1, label_every=3)
            lo, hi = day_bounds(day)
            span = max(1, hi - lo)
            self.strip.set_data([((s - lo) / span, (e - lo) / span, k) for s, e, k in report.segments],
                                (now_ts - lo) / span if choice == 0 else None)
            self.summary.setText(f"PC açık {fmt_duration(report.uptime_s)}, aktif {fmt_duration(report.active_s)}, "
                                 f"boşta {fmt_duration(report.idle_s)}, bilinmeyen {fmt_duration(report.unknown_s)}. "
                                 f"Kaynak: {report.source_label}.")
            apps = report.apps
            self.sec_strip.setVisible(True)
            gaps = report.gaps[:6]
            lines = [f"{fmt_hhmm(from_epoch(s))} - {fmt_hhmm(from_epoch(e))} arası veri yok ({fmt_duration(e - s)})." for s, e in gaps]
            switches = [e for e in report.switches if e["kind"] == "switch"][:5]
            for e in switches:
                lines.append(f"{fmt_hhmm(from_epoch(e['ts']))} kaynak değişti: {_MODE_TEXT.get(e['from_source'], '-')} → "
                             f"{_MODE_TEXT.get(e['to_source'], '-')}.")
            self.gaps.setText("\n".join(lines))
        shown = [(display_name(a), s) for a, s in apps[:8]]
        self.apps.set_rows(shown)

    def _source_text(self) -> None:
        snap = self.ctx.activity.snapshot()
        cfg = self.ctx.settings.get("tracking")
        lines = [f"Şu an kullanılan: {_MODE_TEXT.get(snap.mode, '-')}.",
                 f"ActivityWatch: {_AW_TEXT.get(snap.aw_state, snap.aw_state)} ({cfg['aw_host']}:{cfg['aw_port']})."]
        if snap.aw_last_sync:
            lines.append(f"Son eşitleme {fmt_hhmm(from_epoch(snap.aw_last_sync))}.")
        self.source.setText(" ".join(lines))
