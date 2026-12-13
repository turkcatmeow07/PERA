from __future__ import annotations

import datetime as dt

from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ...core import usage
from ...core.clock import day_bounds, fmt_duration, fmt_hhmm, to_epoch
from ..widgets import DayStrip, Legend, Section, button, divider, hbox, label, vbox, wrap
from .common import Page, page_header


class Figure(QWidget):
    """Büyük sayı + ad + kaynak notu."""

    def __init__(self, title: str):
        super().__init__()
        self.value = label("—", "figure")
        self.title = label(title, "muted")
        self.note = label("", "small", wrap=True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        lay.addWidget(self.title)
        lay.addWidget(self.value)
        lay.addWidget(self.note)

    def set(self, value: str, note: str = "") -> None:
        self.value.setText(value)
        self.note.setText(note)


class OverviewPage(Page):
    title = "Bugün"

    def __init__(self, ctx):
        super().__init__(ctx)
        self.add(page_header("Bugün", "Şu anki durumun: kapanışa kalan süre, bugünün kullanımı ve bu haftanın özeti."))
        # --- Üst: kapanışa kalan ---
        self.lead = label("Kapanışa kalan", "muted")
        self.big = label("—", "display")
        self.plan_line = label("", "muted")
        self.status = label("", "dusk", wrap=True)
        self.btn_snooze_end = button("Susturmayı bitir", "ghost", lambda: ctx.controller.end_snooze())
        self.btn_snooze_end.hide()
        self.btn_shutdown = button("Kapanışı şimdi aç", "", lambda: ctx.controller.show_shutdown_prompt())
        self.btn_postpone = button("Ertele", "ghost", lambda: ctx.controller.open_postpone())
        self.btn_snooze = button("Sustur", "ghost", lambda: ctx.controller.open_snooze())
        self.add(vbox(self.lead, self.big, self.plan_line, self.status,
                      hbox(self.btn_shutdown, self.btn_postpone, self.btn_snooze, self.btn_snooze_end, None, spacing=8),
                      spacing=4))
        # --- Gün şeridi ---
        self.strip = DayStrip()
        self.strip_note = label("", "small", wrap=True)
        sec = Section("Bugün")
        sec.add(self.strip)
        sec.add(Legend([("active", "Aktif"), ("idle", "Boşta"), ("unknown", "Bilinmeyen")]))
        sec.add(self.strip_note)
        self.add(sec)
        # --- Üç ayrı ölçüm ---
        self.f_up = Figure("PC açık")
        self.f_active = Figure("Aktif kullanım")
        self.f_idle = Figure("Boşta")
        self.f_unknown = Figure("Bilinmeyen")
        figures = hbox(self.f_up, divider(True), self.f_active, divider(True), self.f_idle, divider(True), self.f_unknown,
                       spacing=22)
        self.figures_box = wrap(figures)
        self.tracking_notice = vbox(label("Kullanım takibi kapalı. Açarsan süreler burada ayrı ayrı görünür; "
                                          "başlık, adres ve içerik kaydedilmez.", "muted", wrap=True),
                                    button("Takibi aç", "", lambda: ctx.controller.enable_tracking()), spacing=8)
        self.tracking_notice_box = wrap(self.tracking_notice)
        self.add(self.figures_box)
        self.add(self.tracking_notice_box)
        # --- Sıradaki hatırlatmalar ---
        self.upcoming = Section("Sıradaki hatırlatmalar")
        self.up_rows = QVBoxLayout()
        self.up_rows.setSpacing(6)
        self.upcoming.add(self.up_rows)
        self.add(self.upcoming)
        week = Section("Bu hafta", "Kıyas bilgi vermek için; puan, seri veya hedef baskısı yok.")
        self.week_text = label("Haftalık özet hazırlanıyor.", "muted", wrap=True)
        week.add(self.week_text)
        self.add(week)
        self.finish()
        self._last_week = 0.0
        self._last_heavy = 0.0
        self._up_sig = None

    def refresh(self, force: bool = False) -> None:
        ctx = self.ctx
        now = ctx.now()
        info = ctx.brain.night_info(now)
        rem = info.remaining_s
        if rem > 0:
            self.lead.setText("Kapanışa kalan")
            self.big.setText(fmt_duration(rem))
        else:
            self.lead.setText("Kapanış vakti geçti")
            self.big.setText(fmt_duration(-rem) + " önce")
        wake = fmt_hhmm(info.night.wake)
        self.plan_line.setText(f"Kapanış {fmt_hhmm(info.shutdown)}, en geç {fmt_hhmm(info.latest)}. Uyanış {wake}.")
        focus = ctx.brain.focus
        if focus.running:
            ts = to_epoch(now)
            clock = focus.clock(ts)
            mins = max(1, int(focus.remaining(ts) // 60))
            if clock is None:
                kind = "Odaktasın" if focus.state.kind == "focus" else "Moladasın"
                self.status.setText(f"{kind}, {mins} dk kaldı.")
            elif clock.in_move:                                         # hareket molası: odak süresi donuk bekliyor
                self.status.setText(f"Hareket molasındasın, {mins} dk. Odak {max(1, clock.net_remaining_s // 60)} dk'da bekliyor.")
            else:
                nxt = f" Hareket molasına {max(1, clock.next_move_in_s // 60)} dk." if clock.next_move_in_s is not None else " Son blok."
                self.status.setText(f"Odaktasın, {max(1, clock.net_remaining_s // 60)} dk çalışma kaldı.{nxt}")
        elif info.snooze_until:
            self.status.setText(f"Hatırlatmalar {fmt_hhmm(info.snooze_until)} saatine kadar susturuldu.")
        elif info.status == "active":
            self.status.setText("Gece rutini başladı.")
        else:
            self.status.setText("Plan yolunda.")
        self.btn_snooze_end.setVisible(info.snooze_until is not None)
        self.btn_snooze.setVisible(info.snooze_until is None)
        self.btn_postpone.setVisible(info.status == "active" and info.latest > now)
        self.btn_shutdown.setVisible(ctx.settings.get("night", "shutdown_enabled"))

        import time
        if force or time.monotonic() - self._last_heavy > 10:
            self._last_heavy = time.monotonic()
            self._heavy(now)
        if force or time.monotonic() - self._last_week > 300:
            self._last_week = time.monotonic()
            self._refresh_week(now)

        events = ctx.brain.upcoming_events(now)[:4]
        sig = [(e[0].isoformat(), e[1]) for e in events]
        if sig != self._up_sig:
            self._up_sig = sig
            while self.up_rows.count():
                item = self.up_rows.takeAt(0)
                if item.layout():
                    while item.layout().count():
                        w = item.layout().takeAt(0).widget()
                        if w:
                            w.deleteLater()
            if not events:
                self.up_rows.addWidget(label("Bu gece için bekleyen hatırlatma yok.", "small"))
            for when, text in events:
                row = QHBoxLayout()
                time_label = label(fmt_hhmm(when))
                time_label.setFixedWidth(52)
                row.addWidget(time_label)
                row.addWidget(label(text, "muted", wrap=True), 1)
                self.up_rows.addLayout(row)

    def _refresh_week(self, now: dt.datetime) -> None:
        ctx = self.ctx
        start = now.date() - dt.timedelta(days=6)
        prev_start = start - dt.timedelta(days=7)
        this_focus = ctx.store.focus_rows(to_epoch(dt.datetime.combine(start, dt.time()).astimezone()),
                                          to_epoch(dt.datetime.combine(now.date() + dt.timedelta(days=1), dt.time()).astimezone()))
        prev_focus = ctx.store.focus_rows(to_epoch(dt.datetime.combine(prev_start, dt.time()).astimezone()),
                                          to_epoch(dt.datetime.combine(start, dt.time()).astimezone()))
        focus_now = sum(max(0, int(r.get("actual_s") or 0)) for r in this_focus if r.get("kind") in ("focus", "focus_part"))
        focus_prev = sum(max(0, int(r.get("actual_s") or 0)) for r in prev_focus if r.get("kind") in ("focus", "focus_part"))
        focus_line = f"Odak: {fmt_duration(focus_now)}"
        if focus_prev:
            delta = focus_now - focus_prev
            focus_line += f" · önceki haftaya göre {fmt_duration(abs(delta))} {'fazla' if delta >= 0 else 'az'}"
        if ctx.settings.get("tracking", "enabled"):
            reports = usage.week_totals(ctx.store, now.date(), 7, to_epoch(now))
            active_now = sum(r.active_s for r in reports)
            previous = usage.week_totals(ctx.store, start - dt.timedelta(days=1), 7)
            active_prev = sum(r.active_s for r in previous)
            active_line = f"Aktif bilgisayar kullanımı: {fmt_duration(active_now)}"
            if active_prev:
                delta = active_now - active_prev
                active_line += f" · önceki haftaya göre {fmt_duration(abs(delta))} {'fazla' if delta >= 0 else 'az'}"
            self.week_text.setText(active_line + "\n" + focus_line)
        else:
            self.week_text.setText(f"Kullanım takibi kapalı.\n{focus_line}")

    def _heavy(self, now: dt.datetime) -> None:
        ctx = self.ctx
        tracking = ctx.settings.get("tracking", "enabled")
        self.figures_box.setVisible(tracking)
        self.tracking_notice_box.setVisible(not tracking)
        self.strip.setVisible(tracking)
        if not tracking:
            self.strip_note.setText("")
            return
        now_ts = to_epoch(now)
        report = usage.day_report(ctx.store, now.date(), now_ts)
        lo, hi = day_bounds(now.date())
        span = max(1, hi - lo)
        self.strip.set_data([((s - lo) / span, (e - lo) / span, k) for s, e, k in report.segments], (now_ts - lo) / span)
        snap = ctx.activity.snapshot()
        source = report.source_label
        if report.has_data:
            self.f_up.set(fmt_duration(report.uptime_s), "Bugün açık olduğu bilinen süre")
            self.f_active.set(fmt_duration(report.active_s), f"Kaynak: {source}")
            self.f_idle.set(fmt_duration(report.idle_s), f"Kaynak: {source}")
            self.f_unknown.set(fmt_duration(report.unknown_s), "Kimse bilgi vermedi; tahmin edilmez")
        else:
            for f in (self.f_up, self.f_active, self.f_idle, self.f_unknown):
                f.set("—", "Henüz veri yok")
        if snap.pc_on_since:
            since = max(0, now_ts - snap.pc_on_since)
            self.f_up.note.setText(self.f_up.note.text() + f". Bu oturum {fmt_duration(since)}")
        notes = []
        if snap.mode == "none":
            notes.append("ActivityWatch kapalı olduğu için bu aralıkta veri toplanmıyor.")
        if report.gaps:
            notes.append(f"{len(report.gaps)} veri boşluğu var; Kullanım sayfasında görebilirsin.")
        self.strip_note.setText(" ".join(notes))
