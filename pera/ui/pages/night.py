from __future__ import annotations

import datetime as dt

from PySide6.QtWidgets import QComboBox, QHBoxLayout, QPlainTextEdit, QPushButton, QSpinBox, QVBoxLayout
from PySide6.QtCore import Qt

from ...core import sleepplan
from ...core.navmap import PAGE_TABS
from ...core.clock import day_bounds, fmt_duration, fmt_hhmm, from_epoch, parse_hhmm
from ..inputs import TimeBox
from ..widgets import Section, TabHost, Toggle, button, hbox, label, setting_row, vbox, wrap
from .common import Page, page_header

_KIND = {"minutes": "Susturma", "today": "Bugünlük susturma", "postpone": "Kapanış ertelendi",
         "emergency": "Gece iptal edildi", "pass": "Haftalık hak kullanıldı", "grace": "Ek süre (gerekçeli)",
         "exit": "Pera'dan çıkış"}
_DAYS = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]
TABS = PAGE_TABS["night"]
_MODES = [("Demir (hak yok, çıkmak zor)", "iron"), ("Sıkı (gerekçe ister)", "strict"), ("Yumuşak (gerekçe istemez)", "gentle")]


def _kind_text(kind: str) -> str:
    if kind.startswith("setting:"):
        return "Ayar değiştirildi"
    return _KIND.get(kind, kind)


class NightPage(Page):
    title = "Gece"

    def __init__(self, ctx):
        super().__init__(ctx)
        s = ctx.settings
        sl, nt = s.get("sleep"), s.get("night")
        self._target = None                      # sekme panellerine yönlendirme (`add`)
        self.add(page_header("Gece", "Yatış ve uyanış planın, gece kapanışı ve kapanışın nasıl işleyeceği."))
        self.tabs = TabHost(TABS)
        self.add(self.tabs)

        plan = Section("Uyku planı", "Yatmadan önceki son yarım saatte ekranı ve parlak ışığı azaltmak, uykuya hazırlanmayı kolaylaştırabilir. "
                                      "Uyanıştan 6 saat önce zorunlu kapanış saatidir: ertelenebilecek son an budur ve o saatte Pera bilgisayarı kapatır.")
        self.bed = TimeBox(sl["bedtime"])
        self.wake = TimeBox(sl["wake"])
        self.bed.value_changed.connect(lambda v: self._save_times())
        self.wake.value_changed.connect(lambda v: self._save_times())
        plan.add(setting_row("Yatma saati", "", self.bed))
        plan.add(setting_row("Uyanma saati", "", self.wake))
        self.summary = label("", "dusk", wrap=True)
        self.warn = label("", "warn", wrap=True)
        plan.add(self.summary)
        plan.add(self.warn)
        days_row = QHBoxLayout()
        days_row.setSpacing(6)
        self.day_buttons: list[QPushButton] = []
        for i, name in enumerate(_DAYS):
            b = QPushButton(name)
            b.setCheckable(True)
            b.setChecked(i in sl["weekdays"])
            b.setProperty("variant", "chip")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.toggled.connect(lambda _on: self._save_days())
            self.day_buttons.append(b)
            days_row.addWidget(b)
        days_row.addStretch(1)
        plan.add(label("Hangi akşamlar", "muted"))
        plan.add(days_row)
        self._target = self.tabs.panel(1)
        self.add(plan)
        self._build_discipline(ctx)

        tonight = Section("Bu gece")
        self.tonight_text = label("", "muted", wrap=True)
        tonight.add(self.tonight_text)
        self.report_text = label("", "small", wrap=True)
        tonight.add(self.report_text)
        self.debt_text = label("", "small", wrap=True)
        tonight.add(self.debt_text)
        self.kill_text = label("", "small", wrap=True)
        tonight.add(self.kill_text)
        self.trial_text = label("", "small", wrap=True)
        tonight.add(self.trial_text)
        tonight.add(hbox(button("Kapanışı şimdi aç", "", lambda: ctx.controller.show_shutdown_prompt()),
                         button("Ertele", "", lambda: ctx.controller.open_postpone()),
                         button("Sustur", "", lambda: ctx.controller.open_snooze()), None, spacing=8))
        tonight.add(hbox(button("Haftalık özeti kopyala", "", lambda: ctx.controller.copy_weekly_summary()), None, spacing=8))
        self._target = self.tabs.panel(0)
        self.add(tonight)
        links = Section("Bağlantılar", "Sabah uyanma hissin ile gece alışkanlıkların arasındaki ilişkiler. Yalnızca kendi kayıtların; neden-sonuç kanıtlamaz.")
        self.insights_text = label("", "muted", wrap=True)
        links.add(self.insights_text)
        links.add(hbox(button("Raporu yenile", "", lambda: self._load_insights()), None, spacing=8))
        self._target = self.tabs.panel(2)
        self.add(links)

        beh = Section("Davranış", "Kapanış saatinde Pera önce sorar. Zorunlu kapanış saatinden (uyanıştan 6 saat önce) uyanışa kadar bilgisayar açık kalamaz: çalışıyorsa geri sayımla kapanır, bu saatlerde açarsan geri kapatılır.")
        self.t_shutdown = Toggle(nt["shutdown_enabled"])
        self.t_repeat = Toggle(nt["repeat_enabled"])
        self.t_late = Toggle(nt["late_nudge"])
        self.sp_repeat = QSpinBox(); self.sp_repeat.setRange(2, 120); self.sp_repeat.setValue(nt["repeat_min"]); self.sp_repeat.setSuffix(" dk"); self.sp_repeat.setFixedWidth(96)
        self.t_guard = Toggle(ctx.settings.get("guard", "enabled"))
        self._guard(self.t_guard, "enabled", "Gözcü", section="guard")
        self.t_wake = Toggle(ctx.settings.get("wake", "enabled"))
        self.t_wake.toggled.connect(lambda on: ctx.controller.set_setting("wake", "enabled", on))
        self.sp_target = QSpinBox(); self.sp_target.setRange(5, 10); self.sp_target.setValue(ctx.settings.get("sleep", "target_h")); self.sp_target.setSuffix(" sa"); self.sp_target.setFixedWidth(96)
        self.sp_target.valueChanged.connect(lambda v: ctx.controller.set_setting("sleep", "target_h", v))
        self.sp_count = QSpinBox(); self.sp_count.setRange(3, 60); self.sp_count.setValue(nt["countdown_s"]); self.sp_count.setSuffix(" sn"); self.sp_count.setFixedWidth(96)
        self._guard(self.t_shutdown, "shutdown_enabled", "Kapanış önerisi")
        self._guard(self.t_repeat, "repeat_enabled", "Tekrarlayan yoklama")
        self.t_late.toggled.connect(lambda on: ctx.controller.set_setting("night", "late_nudge", on))
        self.sp_repeat.valueChanged.connect(lambda v: ctx.controller.set_setting("night", "repeat_min", v))
        self.sp_count.valueChanged.connect(lambda v: ctx.controller.set_setting("night", "countdown_s", v))
        beh.add(setting_row("Kapanış ve zorunlu kapanış", "Kapalıysa Pera hiçbir şekilde bilgisayarı kapatmaz. Uyku saatinde kapatmak gerekçe ister.", self.t_shutdown))
        beh.add(setting_row("Gözcü", "Pera Görev Yöneticisi'nden kapatılırsa Windows görev zamanlayıcısı 1 dk içinde yeniden açar. Kapatmak gerekçe ister; gerekçeyle çıkışta aynı oturumda açmaz.", self.t_guard))
        beh.add(setting_row("Uyanış görevi", "Sabah bilgisayarı ilk açtığında tek net hedefini yazdırır; 10 dk sonra \"gerçekten kalktın mı\" diye sorar.", self.t_wake))
        beh.add(setting_row("Hedef uyku süresi", "Tahmini uyku borcu bu hedefe göre hesaplanır.", self.sp_target))
        beh.add(setting_row("Geri sayım süresi", "Yalnızca Şimdi kapat düğmesine bastığında (gönüllü kapanış) başlayan iptal süresi.", self.sp_count))
        beh.add(setting_row("Tekrarlayan yoklama", "Kapanıştan sonra hâlâ açıksan aralıklarla sorar; yok sayarsan seyrekleşir.", self.t_repeat))
        beh.add(setting_row("Yoklama aralığı", "", self.sp_repeat))
        beh.add(setting_row("Geç açılışta nazik hatırlatma", "Bilgisayar kapanış saatinden sonra açılırsa bir kez söyler.", self.t_late))
        self._target = self.tabs.panel(1)
        self.add(beh)

        chk = Section("Hazırlık listesi", "Kapanış penceresinde görünür. Her satır bir madde.")
        self.checklist = QPlainTextEdit("\n".join(nt["checklist"]))
        self.checklist.setFixedHeight(120)
        chk.add(self.checklist)
        chk.add(hbox(button("Listeyi kaydet", "", self._save_list), None))
        self.add(chk)

        hist = Section("Susturma ve erteleme geçmişi", "Yalnızca bu bilgisayarda durur. İstediğin zaman silebilirsin.")
        self.hist_rows = QVBoxLayout()
        self.hist_rows.setSpacing(8)
        hist.add(self.hist_rows)
        hist.add(hbox(button("Geçmişi temizle", "danger", self._clear_history), None))
        self._target = self.tabs.panel(2)
        self.add(hist)
        self._target = None
        self._load_insights()
        self.finish()
        self._plan_text()
        self._hist_sig = None

    def add(self, item) -> None:
        if getattr(self, "_target", None) is not None:
            self._target.add(item)
        else:
            super().add(item)

    def open_tab(self, name: str) -> bool:
        return self.tabs.select_name(name)

    # -- disiplin kipi (eskiden Ayarlar'daydı; gece kilidine ait olduğu için burada) ------------
    def _build_discipline(self, ctx) -> None:
        disc = Section("Disiplin kipi", "Sıkı kipte susturma, erteleme ve çıkış gerekçe ister. Demir kipte haftalık iptal hakkı da yoktur. "
                                        "Uyku saatinde (zorunlu kapanış bölgesi) kip değiştirilemez; Görev Yöneticisi'nden sonlandırmayı Pera engellemez.")
        self.mode = QComboBox()
        for text, value in _MODES:
            self.mode.addItem(text, value)
        self.mode.setCurrentIndex(max(0, self.mode.findData(ctx.settings.get("discipline", "mode"))))
        self.mode.setFixedWidth(220)
        self.mode.currentIndexChanged.connect(self._mode_changed)
        disc.add(setting_row("Kip", "Gece kapanışının ne kadar sıkı işleyeceğini belirler.", self.mode))
        self.add(disc)

    def _mode_changed(self, _i: int) -> None:
        mode = self.mode.currentData()
        current = self.ctx.settings.get("discipline", "mode")
        if mode == current:
            return
        rank = {"gentle": 0, "strict": 1, "iron": 2}
        if rank[mode] < rank[current]:
            if not self.ctx.controller.guarded_toggle("discipline", "mode", mode, "Disiplin kipi"):
                self._restore_mode(current)
                return
        elif mode == "iron":
            if not self.ctx.controller.confirm("Demir kip", "Haftalık iptal hakkı ve ek süre olmaz; ilk 24 saat kipten çıkılamaz. Emin misin?",
                                               "Demir kipe geç", True):
                self._restore_mode(current)
                return
        self.ctx.controller.set_setting("discipline", "mode", mode)

    def _restore_mode(self, mode: str) -> None:
        self.mode.blockSignals(True)
        self.mode.setCurrentIndex(max(0, self.mode.findData(mode)))
        self.mode.blockSignals(False)

    # -- ayar bağlama ---------------------------------------------------------------------
    def _guard(self, toggle: Toggle, key: str, title: str, section: str = "night") -> None:
        def changed(on: bool) -> None:
            if not self.ctx.controller.guarded_toggle(section, key, on, title):
                toggle.blockSignals(True)
                toggle.setChecked(not on)
                toggle.blockSignals(False)
        toggle.toggled.connect(changed)

    def _load_insights(self) -> None:
        from ...core.insights import build_insights
        self.insights_text.setText("\n\n".join(build_insights(self.ctx.brain, self.ctx.now())))

    def _revert_locked(self) -> bool:
        if not self.ctx.brain.plan_locked():
            return False
        sl = self.ctx.settings.get("sleep")
        self.bed.set_hhmm(sl["bedtime"])
        self.wake.set_hhmm(sl["wake"])
        self.warn.setText("Gece rutini başladı; uyku saatleri bu gece değişmez.")
        return True

    def _save_times(self) -> None:
        if self._revert_locked():
            return
        bed, wake = parse_hhmm(self.bed.hhmm()), parse_hhmm(self.wake.hhmm())
        if bed == wake:
            self._plan_text()
            return
        self.ctx.controller.set_setting("sleep", "bedtime", self.bed.hhmm(), save_only=True)
        self.ctx.controller.set_setting("sleep", "wake", self.wake.hhmm())
        self._plan_text()

    def _save_days(self) -> None:
        if self.ctx.brain.plan_locked():
            current = self.ctx.settings.get("sleep", "weekdays")
            for i, b in enumerate(self.day_buttons):
                b.blockSignals(True)
                b.setChecked(i in current)
                b.blockSignals(False)
            self.warn.setText("Gece rutini başladı; akşam seçimi bu gece değişmez.")
            return
        days = [i for i, b in enumerate(self.day_buttons) if b.isChecked()]
        if not days:
            self.day_buttons[0].blockSignals(True)
            self.day_buttons[0].setChecked(True)
            self.day_buttons[0].blockSignals(False)
            days = [0]
        self.ctx.controller.set_setting("sleep", "weekdays", days)

    def _save_list(self) -> None:
        items = [line.strip() for line in self.checklist.toPlainText().splitlines() if line.strip()]
        self.ctx.controller.set_setting("night", "checklist", items)

    def _clear_history(self) -> None:
        if self.ctx.controller.confirm("Geçmişi temizle", "Susturma, erteleme ve iptal kayıtları silinecek.", "Temizle", True):
            self.ctx.store.snooze_clear()
            self.refresh(True)

    def _plan_text(self) -> None:
        bed, wake = parse_hhmm(self.bed.hhmm()), parse_hhmm(self.wake.hhmm())
        notes = sleepplan.sleep_warnings(bed, wake)
        if bed == wake:
            self.summary.setText("")
            self.warn.setText(notes[0])
            return
        night = sleepplan.build_night(dt.date(2026, 1, 5), bed, wake)
        hours, minutes = divmod(night.sleep_minutes, 60)
        self.summary.setText(f"Kapanış önerisi {fmt_hhmm(night.shutdown)}. En geç {fmt_hhmm(night.latest_shutdown)}. "
                             f"Uyku süresi yaklaşık {hours} sa {minutes:02d} dk.")
        self.warn.setText(" ".join(notes))

    # -- yenileme -----------------------------------------------------------------------------
    def refresh(self, force: bool = False) -> None:
        ctx = self.ctx
        now = ctx.now()
        info = ctx.brain.night_info(now)
        state = "Bu gece" if info.status == "active" else "Sıradaki gece"
        text = f"{state}: kapanış {fmt_hhmm(info.shutdown)}"
        if info.postponed:
            text += " (ertelendi)"
        text += f", en geç {fmt_hhmm(info.latest)}, uyanış {fmt_hhmm(info.night.wake)}."
        if info.snooze_until:
            text += f" Hatırlatmalar {fmt_hhmm(info.snooze_until)} saatine kadar susturuldu."
        text += (" Haftalık iptal hakkın: var." if ctx.brain.pass_available(now)
                 else " Haftalık iptal hakkın: bu hafta kullanıldı.")
        self.tonight_text.setText(text)
        report = ctx.brain.last_report(now)
        if report is None:
            self.report_text.setText("")
        elif report["open_s"] < 60:
            self.report_text.setText("Dün gece: yatma saatinden sonra bilgisayar açık kalmadı.")
        else:
            last = from_epoch(report["last_ts"]) if report["last_ts"] else None
            tail = f" En son {fmt_hhmm(last)} civarındaydı." if last else ""
            self.report_text.setText(f"Dün gece: yatma saatinden sonra {fmt_duration(report['open_s'])} açık kaldı "
                                     f"({fmt_duration(report['active_s'])} aktif).{tail}")
        lo, _ = day_bounds(now.date() - dt.timedelta(days=6))
        killed = ctx.brain.kill_count(lo, int(now.timestamp()) + 1)
        down_min = ctx.brain.kill_downtime_s(lo, int(now.timestamp()) + 1) // 60
        self.kill_text.setText((f"Son 7 günde Pera {killed} kez izinsiz kapatıldı; toplam yaklaşık {max(1, down_min)} dk kapalı kaldı.")
                               if killed else "")
        trial = ctx.brain.trial_status(now)
        self.trial_text.setText(f"Deneme haftası: {trial['nights_left']} gece kaldı. Bu sürede zorunlu kapanış yalnızca uyarır, kapatmaz."
                                if trial["active"] else "")
        debt = ctx.brain.sleep_debt(now)
        if debt["nights"]:
            self.debt_text.setText(f"Tahmini uyku borcu (son {len(debt['nights'])} gece, hedef {debt['target_s'] // 3600} sa): "
                                   f"{fmt_duration(debt['debt_s']) if debt['debt_s'] else 'yok'}. Bilgisayar kullanımına dayalı bir tahmindir.")
        else:
            self.debt_text.setText("")
        rows = [r for r in ctx.store.snooze_list(15)]
        sig = [(r["id"], r["ended_ts"]) for r in rows]
        if sig == self._hist_sig and not force:
            return
        self._hist_sig = sig
        while self.hist_rows.count():
            item = self.hist_rows.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        if not rows:
            self.hist_rows.addWidget(label("Henüz kayıt yok.", "small"))
        for r in rows:
            when = from_epoch(r["start_ts"]).strftime("%d.%m %H:%M")
            line = vbox(label(f"{when}   {_kind_text(r['kind'])}"), label(r["reason"], "small", wrap=True), spacing=1)
            self.hist_rows.addWidget(wrap(line))
