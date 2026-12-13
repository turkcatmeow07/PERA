"""Plan sayfasının Tur 10 bölümleri (karışım sınıfı): gün tipi, önümüzdeki 7 gün, sabit saatler, günün enerjisi.

Tüm mantık `core/daytype.py`, `core/anchors.py`, `core/tiles.py` içindedir; burası yalnızca çizer ve olay iletir.
"""
from __future__ import annotations

import datetime as dt

from PySide6.QtCore import QDate
from PySide6.QtWidgets import QButtonGroup, QComboBox, QDateEdit, QHBoxLayout, QLineEdit, QPushButton, QSpinBox, QVBoxLayout

from ...core import anchors, daytype, tiles
from ...core.clock import to_epoch
from ..inputs import TimeBox
from ..widgets import Section, Toggle, button, hbox, label, setting_row
from .common import clear_layout

_FIELD_ROWS = (("plan_min", "Odak planı", " dk", 0, 1440, 30), ("focus_min", "Odak süresi", " dk", 0, 180, 5),
               ("break_min", "Mola süresi", " dk", 0, 60, 1), ("screen_min", "Ekran bütçesi", " dk", 0, 1440, 30))
_DAY_CHIPS = ("Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz")


class PlanExtras:
    # -- Gün tipi (T10.1) -------------------------------------------------------------------------
    def _build_daytype(self, ctx) -> None:
        cfg = ctx.settings.get("daytype")
        sec = Section("Gün tipine göre plan", "Hafta içi, hafta sonu ve bugüne özel için ayrı odak planı, odak süresi, mola ve ekran bütçesi. "
                                              "0 yazdığın alanda Pera Ayarlar'daki değeri kullanır. Gece kilidi ve uyku saatleri etkilenmez.")
        self.dt_enabled = Toggle(bool(cfg["enabled"]))
        self.dt_enabled.toggled.connect(lambda on: self._dt_set("enabled", bool(on)))
        sec.add(setting_row("Gün tipini kullan", "Kapalıyken hiçbir değer değişmez.", self.dt_enabled, info="daytype"))
        self.dt_spins: dict[str, QSpinBox] = {}
        for kind in daytype.KINDS:
            sec.add(label(daytype.KIND_NAMES[kind], "muted"))
            row = QHBoxLayout()
            row.setSpacing(10)
            for field, title, suffix, lo, hi, step in _FIELD_ROWS:
                box = QSpinBox()
                box.setRange(lo, hi)
                box.setSingleStep(step)
                box.setSuffix(suffix)
                box.setSpecialValueText("ayar")
                box.setValue(int(cfg[f"{kind}_{field}"]))
                box.setToolTip(title)
                box.setFixedWidth(100)
                box.valueChanged.connect(lambda v, k=f"{kind}_{field}": self._dt_set(k, int(v)))
                self.dt_spins[f"{kind}_{field}"] = box
                row.addWidget(label(title, "small"))
                row.addWidget(box)
            row.addStretch(1)
            sec.add(row)
        self.special = Toggle(bool(ctx.brain.special_day(ctx.now())))
        self.special.toggled.connect(self._special_changed)
        sec.add(setting_row("Bugün özel bir gün", "Yalnızca bugün için \"Bugün özel\" değerleri geçerli olur; yarın kendiliğinden kapanır.", self.special))
        self.dt_line = label("", "small", wrap=True)
        sec.add(self.dt_line)
        self.add(sec)

    def _dt_set(self, key: str, value) -> None:
        self.ctx.controller.set_setting("daytype", key, value)
        self._dt_text()
        if hasattr(self, "_plan_sync"):
            self._plan_sync()

    def _special_changed(self, on: bool) -> None:
        self.ctx.brain.set_special_day(bool(on), self.ctx.now())
        self._dt_text()
        if hasattr(self, "_plan_sync"):
            self._plan_sync()

    def _dt_text(self) -> None:
        self.dt_line.setText("Bugün için geçerli: " + daytype.summary_line(self.ctx.brain.day_profile(self.ctx.now())))

    # -- Önümüzdeki 7 gün (T10.2) -------------------------------------------------------------------
    def _build_ahead(self, ctx) -> None:
        sec = Section("Önümüzdeki 7 gün", "İşi bir güne ata; günü gelene kadar bugünün yerlerini doldurmaz. Sabah \"Bugünün üç işi\"ne kendiliğinden geçer.")
        self.ahead_rows = QVBoxLayout()
        self.ahead_rows.setSpacing(4)
        sec.add(self.ahead_rows)
        self.ahead_text = QLineEdit()
        self.ahead_text.setMaxLength(140)
        self.ahead_text.setPlaceholderText("Yapılacak iş")
        self.ahead_day = QComboBox()
        for i in range(1, 8):
            self.ahead_day.addItem("", i)
        add = button("Ata", "", self._ahead_add)
        self.ahead_text.returnPressed.connect(self._ahead_add)
        sec.add(hbox(self.ahead_text, self.ahead_day, add, spacing=8))
        self.ahead_note = label("", "small", wrap=True)
        self.ahead_note.hide()
        sec.add(self.ahead_note)
        self.add(sec)
        self._ahead_days_labels()

    def _ahead_days_labels(self) -> None:
        today = self.ctx.now().date()
        names = ("Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz")
        for i in range(self.ahead_day.count()):
            d = today + dt.timedelta(days=i + 1)
            self.ahead_day.setItemText(i, "Yarın" if i == 0 else f"{names[d.weekday()]} {d:%d.%m}")

    def _ahead_add(self) -> None:
        text = self.ahead_text.text().strip()
        if not text:
            return
        day = self.ctx.now().date() + dt.timedelta(days=int(self.ahead_day.currentData()))
        try:
            self.ctx.store.task_add(text, to_epoch(self.ctx.now()), plan_day=day.isoformat())
        except ValueError as exc:
            self.ahead_note.setText(str(exc)); self.ahead_note.show()
            return
        self.ahead_note.hide()
        self.ahead_text.clear()
        self._ahead_render()

    def _ahead_render(self) -> None:
        self._ahead_days_labels()
        clear_layout(self.ahead_rows)
        today = self.ctx.now().date()
        rows = self.ctx.store.task_upcoming(today.isoformat(), 7)
        if not rows:
            self.ahead_rows.addWidget(label("Önümüzdeki günler için atanmış iş yok.", "small"))
            return
        names = ("Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz")
        for t in rows:
            d = dt.date.fromisoformat(t["plan_day"])
            row = QHBoxLayout()
            row.setSpacing(8)
            row.addWidget(label(f"{names[d.weekday()]} {d:%d.%m}", "muted"))
            row.addWidget(label(t["text"], wrap=True), 1)
            today_b = button("Bugüne al", "ghost")
            today_b.clicked.connect(lambda _c=False, tid=t["id"]: self._ahead_pull(tid))
            row.addWidget(today_b)
            rm = button("Sil", "ghost")
            rm.clicked.connect(lambda _c=False, tid=t["id"]: self._ahead_delete(tid))
            row.addWidget(rm)
            self.ahead_rows.addLayout(row)

    def _ahead_pull(self, task_id: int) -> None:
        self.ctx.store.task_set_plan_day(task_id, None)
        self._ahead_render()
        self.tasks.refresh(True); self.backlog.refresh(True)

    def _ahead_delete(self, task_id: int) -> None:
        self.ctx.store.task_delete(task_id)
        self._ahead_render()

    # -- Kendi sabit saatlerin (T10.7) ----------------------------------------------------------------
    def _build_anchors(self, ctx) -> None:
        sec = Section("Kendi sabit saatlerin", "Ders, vardiya, namaz gibi kendi yazdığın saatler. Pera hiçbir vakti kendisi çekmez; günü bu saatlerin arasındaki bloklara böler "
                                               "ve Odak sayfasında seçtiğin süre boşluğa sığmıyorsa söyler.")
        self.an_rows = QVBoxLayout()
        self.an_rows.setSpacing(4)
        sec.add(self.an_rows)
        self.an_label = QLineEdit()
        self.an_label.setMaxLength(anchors.LABEL_MAX)
        self.an_label.setPlaceholderText("Ad (örn. Ders)")
        self.an_start = TimeBox("09:00")
        self.an_end = TimeBox("10:00")
        sec.add(hbox(self.an_label, label("Başlangıç", "small"), self.an_start, label("Bitiş", "small"), self.an_end, spacing=8))
        chips = QHBoxLayout()
        chips.setSpacing(6)
        self.an_days: list[QPushButton] = []
        for i, name in enumerate(_DAY_CHIPS):
            b = QPushButton(name); b.setCheckable(True); b.setChecked(i < 5); b.setProperty("variant", "chip")
            self.an_days.append(b); chips.addWidget(b)
        chips.addStretch(1)
        chips.addWidget(button("Ekle", "", self._anchor_add))
        sec.add(chips)
        self.an_note = label("", "small", wrap=True)
        self.an_note.hide()
        sec.add(self.an_note)
        self.an_now = label("", "dusk", wrap=True)
        sec.add(self.an_now)
        self.add(sec)

    def _anchor_add(self) -> None:
        days = "".join("1" if b.isChecked() else "0" for b in self.an_days)
        try:
            self.ctx.store.anchor_add(self.an_label.text(), self.an_start.hhmm(), self.an_end.hhmm(), days, to_epoch(self.ctx.now()))
        except ValueError as exc:
            self.an_note.setText(str(exc)); self.an_note.show()
            return
        self.an_note.hide()
        self.an_label.clear()
        self._anchor_render()

    def _anchor_render(self) -> None:
        clear_layout(self.an_rows)
        items = self.ctx.store.anchor_list()
        if not items:
            self.an_rows.addWidget(label("Sabit saat yok. Eklersen gün bloklara bölünür.", "small"))
        for a in items:
            row = QHBoxLayout()
            row.setSpacing(8)
            row.addWidget(label(f"{a['start']}–{a['end']}", "muted"))
            row.addWidget(label(f"{a['label']} · {anchors.days_text(a['days'])}"), 1)
            rm = button("Sil", "ghost")
            rm.clicked.connect(lambda _c=False, i=a["id"]: self._anchor_delete(i))
            row.addWidget(rm)
            self.an_rows.addLayout(row)
        self.an_now.setText(self.ctx.brain.anchor_line(self.ctx.now()))

    def _anchor_delete(self, anchor_id: int) -> None:
        self.ctx.store.anchor_delete(anchor_id)
        self._anchor_render()

    # -- Günün enerjisi (T10.6) ----------------------------------------------------------------------
    def _build_energy(self, ctx) -> None:
        sec = Section("Bugünün enerjisi", "Tek dokunuş, 1 (çok düşük) – 5 (çok iyi). Yalnızca \"Geçmiş › Gün dokusu\" takvimini renklendirir; puan ya da seri yoktur.")
        self.energy_group = QButtonGroup(self)
        self.energy_group.setExclusive(True)
        row = QHBoxLayout(); row.setSpacing(8)
        self.energy_buttons: list[QPushButton] = []
        for i in range(1, 6):
            b = QPushButton(f"{i}"); b.setCheckable(True); b.setProperty("variant", "chip"); b.setToolTip(tiles.ENERGY_NAMES[i])
            self.energy_group.addButton(b, i); row.addWidget(b); self.energy_buttons.append(b)
            b.clicked.connect(lambda _c=False, v=i: self._energy_clicked(v))
        self.energy_clear = button("İşareti kaldır", "ghost", lambda: self._energy_clicked(0))
        row.addWidget(self.energy_clear)
        row.addStretch(1)
        sec.add(row)
        self.add(sec)

    def _energy_clicked(self, value: int) -> None:
        self._save(energy=int(value))
        self._energy_sync(value)

    def _energy_sync(self, value: int | None) -> None:
        self.energy_group.setExclusive(False)
        for b in self.energy_buttons:
            b.blockSignals(True); b.setChecked(False)
        self.energy_group.setExclusive(True)
        if value:
            self.energy_buttons[int(value) - 1].setChecked(True)
        for b in self.energy_buttons:
            b.blockSignals(False)
