from __future__ import annotations

import datetime as dt

from PySide6.QtCore import QDate
from PySide6.QtWidgets import (QCheckBox, QButtonGroup, QComboBox, QDateEdit, QHBoxLayout, QLineEdit, QPushButton, QSpinBox,
                               QVBoxLayout)

from ...core import bedcount, dayplan, deadlines, garden, ifthen
from ...core.clock import fmt_duration, to_epoch
from ...core.store import DEADLINE_NAME_MAX
from ..inputs import TimeBox
from ..widgets import Section, Toggle, button, hbox, label, setting_row, wrap
from .common import Page, TaskPanel, clear_layout, page_header
from .plan_extras import PlanExtras


class DailyPage(PlanExtras, Page):
    title = "Plan"

    def __init__(self, ctx):
        super().__init__(ctx)
        self.add(page_header("Plan", "Bugünün üç küçük işi, günün odak planı ve yaklaşan sınav ve teslimler. Sabah ve akşam tek dokunuşluk yoklamalar."))

        today = Section("Bugün", "Zor bir gündeysen işaretle; Pera o gün daha yumuşak davranır.")
        self.hard = Toggle(bool(ctx.brain.hard_day(ctx.now())))
        self.hard.toggled.connect(self._hard_changed)
        today.add(setting_row("Bugün zor bir gün", "Mesaj tonu yumuşar, hatırlatma bütçesi yarıya iner, bugünün işi tek küçük hedefe iner. "
                                                   "Gece kapanış kuralları ve saatleri değişmez. Yarın kendiliğinden kapanır.", self.hard))
        self.add(today)

        self.tasks_section = Section("Bugünün üç işi", "Büyük bir yapılacaklar listesi değil; bugün gerçekten önemli olan üç şey.")
        self.tasks = TaskPanel(ctx, "today", on_change=self._tasks_changed)
        self.tasks_section.add(self.tasks)
        self.add(self.tasks_section)

        self.backlog_section = Section("Açık işler", "Bugünün yerlerine sığmayan, bitmemiş işler. Sırası gelince bugüne geçerler; kaybolmazlar.")
        self.backlog = TaskPanel(ctx, "backlog", on_change=self._tasks_changed)
        self.backlog_section.add(self.backlog)
        self.add(self.backlog_section)

        self._build_daytype(ctx)
        self._build_ahead(ctx)
        self._build_anchors(ctx)
        self._build_plan(ctx)
        self._build_deadlines(ctx)
        self._build_countdown(ctx)
        self._build_ifthen(ctx)

        morning = Section("Sabah", "Nasıl uyandığını tek dokunuşla kaydet. Serbest metin veya özel sağlık bilgisi tutulmaz.")
        self.wake_quality = QButtonGroup(self)
        self.wake_quality.setExclusive(True)
        row = QHBoxLayout(); row.setSpacing(8)
        self.quality_buttons = []
        for i, text in ((1, "Zor"), (2, "Orta"), (3, "İyi")):
            b = QPushButton(text); b.setCheckable(True); b.setProperty("variant", "chip")
            self.wake_quality.addButton(b, i); row.addWidget(b); self.quality_buttons.append(b)
        row.addStretch(1)
        morning.add(row)
        self.morning_done = QCheckBox("Güne başladım")
        morning.add(self.morning_done)
        self.add(morning)
        self._build_energy(ctx)

        evening = Section("Akşam kapanışı", "Bugünlük yeter. Yarın için kalan işler kaybolmaz.")
        self.evening_done = QCheckBox("Bugünü kapattım")
        evening.add(self.evening_done)
        self.phone = QSpinBox()
        self.phone.setRange(0, 1440)
        self.phone.setSingleStep(15)
        self.phone.setSuffix(" dk")
        self.phone.setSpecialValueText("girilmedi")
        self.phone.setFixedWidth(130)
        evening.add(hbox(label("Bugün telefonda yaklaşık", "muted"), self.phone, None, spacing=10))
        self.add(evening)
        self.phone.valueChanged.connect(lambda v: self._save(phone_min=v))
        self._day = None
        self.wake_quality.idClicked.connect(self._quality_changed)
        self.morning_done.toggled.connect(lambda on: self._save(morning_done=on))
        self.evening_done.toggled.connect(lambda on: self._save(evening_done=on))
        self.finish()
        self.refresh(True)

    # -- Zor gün / görevler -------------------------------------------------------------------------
    def _hard_changed(self, on: bool) -> None:
        self.ctx.brain.set_hard_day(on, self.ctx.now())
        self._titles()
        self.tasks.refresh(True)
        self.backlog.refresh(True)

    def _tasks_changed(self) -> None:
        self.tasks.refresh(True)
        self.backlog.refresh(True)

    def _titles(self) -> None:
        if self.ctx.brain.hard_day(self.ctx.now()):
            self.tasks_section.set_texts("Bugünün küçük hedefi", "Bugün tek bir küçük iş yeter. Gerisi \"Açık işler\"de bekler.")
        else:
            self.tasks_section.set_texts("Bugünün üç işi", "Büyük bir yapılacaklar listesi değil; bugün gerçekten önemli olan üç şey.")

    # -- Günün odak planı (T8.3) ------------------------------------------------------------------------
    def _build_plan(self, ctx) -> None:
        sec = Section("Bugünün odak planı", "Sabah \"bugün şu kadar odak\" yaz, akşam gerçekle yan yana gör. Bir not ya da puan değil; yalnızca bir karşılaştırma.")
        self.plan = QSpinBox()
        self.plan.setRange(0, 1440)
        self.plan.setSingleStep(15)
        self.plan.setSuffix(" dk")
        self.plan.setSpecialValueText("plan yok")
        self.plan.setFixedWidth(130)
        self.plan.valueChanged.connect(self._plan_changed)
        sec.add(hbox(label("Bugün planım", "muted"), self.plan, None, spacing=10))
        self.plan_line = label("", "small", wrap=True)
        sec.add(self.plan_line)
        self.add(sec)

    def _plan_sync(self) -> None:
        """Plan kutusu: kullanıcının yazdığı değer, yoksa gün tipinin planı (kaydedilmez; yalnızca gösterilir)."""
        now = self.ctx.now()
        self.plan.blockSignals(True)
        self.plan.setValue(self.ctx.brain.plan_for_day(now.date(), now))
        self.plan.blockSignals(False)
        self._plan_text()

    def _plan_changed(self, value: int) -> None:
        self._save(plan_focus_min=int(value))
        self._plan_text()

    def _plan_text(self) -> None:
        now = self.ctx.now()
        actual = garden.focus_minutes_for_day(self.ctx.store, now.date())
        self.plan_line.setText(dayplan.today_line(int(self.plan.value()) or None, actual))

    # -- Sınav ve teslim geri sayımı (T8.4) --------------------------------------------------------------
    def _build_deadlines(self, ctx) -> None:
        sec = Section("Sınav ve teslimler", "Tarihi ve toplam çalışma hedefini yaz; Pera kalan günü ve günlük payı gösterir. Adlar yalnızca bu bilgisayarda kalır; "
                                            "dışa aktarmaya ve haftalık özete girmez.")
        self.dl_rows = QVBoxLayout()
        self.dl_rows.setSpacing(4)
        sec.add(self.dl_rows)
        self.dl_name = QLineEdit()
        self.dl_name.setMaxLength(DEADLINE_NAME_MAX)
        self.dl_name.setPlaceholderText("Ad (örn. Elektrik makineleri sınavı)")
        self.dl_date = QDateEdit(QDate.currentDate().addDays(7))
        self.dl_date.setCalendarPopup(True)
        self.dl_date.setDisplayFormat("dd.MM.yyyy")
        self.dl_date.setMinimumDate(QDate.currentDate())
        self.dl_hours = QSpinBox()
        self.dl_hours.setRange(0, 999)
        self.dl_hours.setSuffix(" sa")
        self.dl_hours.setSpecialValueText("hedef yok")
        self.dl_hours.setFixedWidth(110)
        self.dl_add = button("Ekle", "primary", self._dl_add)
        self.dl_name.returnPressed.connect(self._dl_add)
        sec.add(hbox(self.dl_name, self.dl_date, self.dl_hours, self.dl_add, spacing=8))
        self.dl_notice = label("", "small", wrap=True)
        self.dl_notice.hide()
        sec.add(self.dl_notice)
        self.dl_total = label("", "small", wrap=True)
        sec.add(self.dl_total)
        self.add(sec)

    def _dl_render(self) -> None:
        now = self.ctx.now()
        clear_layout(self.dl_rows)
        rows, share = self.ctx.brain.deadlines_today(now)
        active, _past = deadlines.split_active(rows, now.date())
        for d in active:
            row = QHBoxLayout()
            row.setSpacing(8)
            row.addWidget(label(deadlines.line(d, now.date()), "", wrap=True), 1)
            rm = button("Sil", "ghost")
            rm.clicked.connect(lambda _c=False, did=d["id"]: self._dl_remove(did))
            row.addWidget(rm)
            self.dl_rows.addLayout(row)
        if not active:
            self.dl_rows.addWidget(label("Henüz sınav ya da teslim yok.", "small"))
        self.dl_total.setText(f"Bugünün toplam payı: yaklaşık {fmt_duration(share * 60)}" if share else "")

    def _dl_add(self) -> None:
        name = self.dl_name.text().strip()
        if not name:
            return
        try:
            self.ctx.store.deadline_add(name, self.dl_date.date().toString("yyyy-MM-dd"), int(self.dl_hours.value()) * 60,
                                        to_epoch(self.ctx.now()))
        except ValueError as exc:
            self.dl_notice.setText(str(exc))
            self.dl_notice.show()
            return
        self.dl_notice.hide()
        self.dl_name.clear()
        self._dl_render()

    def _dl_remove(self, deadline_id: int) -> None:
        self.ctx.store.deadline_delete(deadline_id)
        self._dl_render()

    # -- Yatış öncesi geri sayım (T8.5) ------------------------------------------------------------------
    def _build_countdown(self, ctx) -> None:
        sec = Section("Yatış öncesi geri sayım", "Kendi koyduğun süre ya da saatlerde küçük bir hatırlatma. Pera ne içtiğini ya da yediğini göremez; "
                                                 "yalnızca saate bakar. Varsayılan kapalı. Odakta ve gece kapanış döneminde susar.")
        cfg = ctx.settings.get("countdown")
        self.cd = {}
        for item in bedcount.ITEMS:
            on = Toggle(cfg[f"{item}_on"])
            on.toggled.connect(lambda v, n=item: ctx.controller.set_setting("countdown", f"{n}_on", v))
            mode = QComboBox()
            mode.addItem("yatıştan önce", "before")
            mode.addItem("sabit saatte", "clock")
            mode.setCurrentIndex(0 if cfg[f"{item}_mode"] == "before" else 1)
            mins = QSpinBox()
            mins.setRange(*bedcount.MIN_RANGE)
            mins.setSingleStep(15)
            mins.setSuffix(" dk önce")
            mins.setValue(int(cfg[f"{item}_min"]))
            mins.valueChanged.connect(lambda v, n=item: ctx.controller.set_setting("countdown", f"{n}_min", int(v)))
            at = TimeBox(cfg[f"{item}_at"])
            at.value_changed.connect(lambda v, n=item: ctx.controller.set_setting("countdown", f"{n}_at", v))
            mode.currentIndexChanged.connect(lambda _i, n=item, m=mode, a=at, s=mins: self._cd_mode(n, m, a, s))
            sec.add(hbox(on, label(bedcount.LABELS[item], ""), None, mode, mins, at, spacing=8))
            self.cd[item] = (mode, mins, at)
            self._cd_vis(mode, at, mins)
        self.add(sec)

    def _cd_vis(self, mode, at, mins) -> None:
        clock = mode.currentData() == "clock"
        at.setVisible(clock)
        mins.setVisible(not clock)

    def _cd_mode(self, item: str, mode, at, mins) -> None:
        self.ctx.controller.set_setting("countdown", f"{item}_mode", mode.currentData())
        self._cd_vis(mode, at, mins)

    # -- Eğer X ise Y ---------------------------------------------------------------------------------
    def _build_ifthen(self, ctx) -> None:
        cfg = ctx.settings.get("ifthen")
        sec = Section("Niyetlerim: Eğer … ise …", "Kendi cümlenle küçük bir niyet yaz; o an gelince Pera kartta hatırlatır. "
                                                  "Yalnızca bu bilgisayarda kalır; dışa aktarmaya ve özete girmez.")
        self.if_on = Toggle(cfg["enabled"])
        self.if_on.toggled.connect(lambda on: ctx.controller.set_setting("ifthen", "enabled", on))
        sec.add(setting_row("Niyet kartları açık", "Kapalıyken kurallar saklanır ama kart gelmez.", self.if_on))
        self.if_rows = QVBoxLayout()
        self.if_rows.setSpacing(4)
        sec.add(self.if_rows)
        self.if_when = QComboBox()
        for key in ifthen.TRIGGERS:
            self.if_when.addItem(ifthen.FORM_LABELS[key], key)
        self.if_at = TimeBox("21:00")
        self.if_text = QLineEdit()
        self.if_text.setMaxLength(ifthen.MAX_TEXT)
        self.if_text.setPlaceholderText("… şunu yapacağım (kendi cümlen)")
        self.if_text.returnPressed.connect(self._if_add)
        self.if_add = button("Ekle", "primary", self._if_add)
        self.if_when.currentIndexChanged.connect(self._if_form)
        sec.add(hbox(label("Eğer", "muted"), self.if_when, self.if_at, label("ise", "muted"), self.if_text, self.if_add, spacing=8))
        self.if_notice = label("", "small", wrap=True)
        self.if_notice.hide()
        sec.add(self.if_notice)
        self.add(sec)
        self._if_form()
        self._if_render()

    def _if_form(self) -> None:
        self.if_at.setVisible(self.if_when.currentData() == ifthen.TIME)

    def _if_rules(self) -> list[dict]:
        return list(self.ctx.settings.get("ifthen", "rules"))

    def _if_render(self) -> None:
        clear_layout(self.if_rows)
        rules = self._if_rules()
        for i, r in enumerate(rules):
            when = ifthen.FORM_LABELS[r["when"]] + (f" {r['at']}" if r["when"] == ifthen.TIME else "")
            row = QHBoxLayout()
            row.setSpacing(8)
            text = label(f"Eğer {when} ise: {r['text']}", "", wrap=True)
            row.addWidget(text, 1)
            rm = button("Sil", "ghost")
            rm.clicked.connect(lambda _c=False, idx=i: self._if_remove(idx))
            row.addWidget(rm)
            self.if_rows.addLayout(row)
        if not rules:
            self.if_rows.addWidget(label("Henüz niyet yok. Örnek: Eğer odak bitince ise: pencereden dışarı bakacağım.", "small", wrap=True))

    def _if_add(self) -> None:
        rules = self._if_rules()
        if len(rules) >= ifthen.MAX_RULES:
            self.if_notice.setText(f"En çok {ifthen.MAX_RULES} niyet tutulur. Önce birini sil.")
            self.if_notice.show()
            return
        rule = ifthen.clean_rule({"when": self.if_when.currentData(), "at": self.if_at.hhmm(), "text": self.if_text.text()})
        if rule is None:
            return
        if ifthen.rule_key(rule) in {ifthen.rule_key(r) for r in rules}:
            self.if_notice.setText("Bu niyet zaten var.")
            self.if_notice.show()
            return
        self.ctx.controller.set_setting("ifthen", "rules", rules + [rule])
        self.if_notice.hide()
        self.if_text.clear()
        self._if_render()

    def _if_remove(self, index: int) -> None:
        rules = self._if_rules()
        if 0 <= index < len(rules):
            del rules[index]
            self.ctx.controller.set_setting("ifthen", "rules", rules)
        self._if_render()

    def _save(self, **values) -> None:
        if self._day is None:
            return
        self.ctx.store.daily_checkin_update(self._day, to_epoch(self.ctx.now()), **values)

    def _quality_changed(self, value: int) -> None:
        self._save(wake_quality=value)

    def refresh(self, force: bool = False) -> None:
        now = self.ctx.now()
        day = now.date().isoformat()
        self.tasks.refresh(force)
        self.backlog.refresh(force)
        hard = bool(self.ctx.brain.hard_day(now))
        if self.hard.isChecked() != hard:
            self.hard.blockSignals(True); self.hard.setChecked(hard); self.hard.blockSignals(False)
        self._titles()
        self._plan_text()
        if day == self._day and not force:
            return
        self._day = day
        state = self.ctx.store.daily_checkin(day)
        for b in self.quality_buttons:
            b.blockSignals(True)
        self.wake_quality.setExclusive(False)
        for b in self.quality_buttons:
            b.setChecked(False)
        self.wake_quality.setExclusive(True)
        if state["wake_quality"]:
            b = self.wake_quality.button(int(state["wake_quality"]))
            if b: b.setChecked(True)
        for b in self.quality_buttons:
            b.blockSignals(False)
        self.morning_done.blockSignals(True); self.morning_done.setChecked(bool(state["morning_done"])); self.morning_done.blockSignals(False)
        self.evening_done.blockSignals(True); self.evening_done.setChecked(bool(state["evening_done"])); self.evening_done.blockSignals(False)
        self.phone.blockSignals(True); self.phone.setValue(int(state.get("phone_min") or 0)); self.phone.blockSignals(False)
        self._energy_sync(state.get("energy"))
        self._plan_sync()
        self._ahead_render()
        self._anchor_render()
        self._dt_text()
        self._dl_render()
