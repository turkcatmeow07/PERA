"""Sayfa iskeleti ve ortak parçalar."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QInputDialog, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from ...core import tasklist
from ...core.clock import to_epoch
from ..widgets import button, label, vbox, wrap

MAX_WIDTH = 1080


class Page(QScrollArea):
    """Kaydırılabilir, içeriği ortalanmış ve en çok 1080 px genişliğinde sayfa."""
    title = ""

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        holder.setAutoFillBackground(False)
        self.setWidget(holder)
        self.viewport().setAutoFillBackground(False)
        outer = QHBoxLayout(holder)
        outer.setContentsMargins(30, 24, 30, 30)
        outer.addStretch(1)
        self.column = QWidget()
        self.column.setMaximumWidth(MAX_WIDTH)
        self.column.setMinimumWidth(420)
        outer.addWidget(self.column, 100)
        outer.addStretch(1)
        self.body = QVBoxLayout(self.column)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(26)

    def add(self, item) -> None:
        if isinstance(item, QWidget):
            self.body.addWidget(item)
        else:
            self.body.addLayout(item)

    def finish(self) -> None:
        self.body.addStretch(1)

    def refresh(self, force: bool = False) -> None:  # alt sınıflar doldurur
        pass


def page_header(title: str, purpose: str = "") -> QWidget:
    """Sayfa başlığı + tek cümlelik amaç satırı (\"bu sayfa ne işe yarar?\")."""
    box = wrap(vbox(label(title, "h1"), label(purpose, "muted", wrap=True) if purpose else None, spacing=4))
    box.setProperty("role", "page-header")
    return box


def clear_layout(lay) -> None:
    """Düzendeki tüm öğeleri hemen görünmez yapıp kaldırır (deleteLater tek başına eski satırı bir süre görünür bırakır)."""
    while lay.count():
        item = lay.takeAt(0)
        if item.layout():
            clear_layout(item.layout())
        w = item.widget()
        if w is not None:
            w.hide()
            w.setParent(None)
            w.deleteLater()


class TaskPanel(QWidget):
    """Görevler: ekle, tamamla, sil. `mode="today"` bugünün işleri (3, zor günde 1 küçük hedef); `mode="backlog"` sırada bekleyen
    açık işler. İkisi aynı tabloyu okur; ayrım yalnızca sıralamadandır (`core/tasklist.py`)."""

    def __init__(self, ctx, mode: str = "today", on_change=None):
        super().__init__()
        self.ctx, self.mode, self.on_change = ctx, mode, on_change
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(6)
        self.rows = QVBoxLayout()
        self.rows.setSpacing(4)
        self.lay.addLayout(self.rows)
        self.entry = QLineEdit()
        self.entry.setPlaceholderText("Yeni görev yaz, Enter'a bas" if mode == "today" else "Sonraya kalacak bir iş yaz, Enter'a bas")
        self.entry.setMaxLength(140)
        self.entry.returnPressed.connect(self._add)
        self.lay.addWidget(self.entry)
        self.notice = label("", "small", wrap=True)
        self.notice.hide()
        self.lay.addWidget(self.notice)
        self._sig = None

    def _since(self) -> int:
        return to_epoch(self.ctx.now().replace(hour=0, minute=0, second=0, microsecond=0))

    def _hard_day(self) -> bool:
        return bool(self.ctx.brain.hard_day(self.ctx.now()))

    def _plan(self):
        tasks = self.ctx.store.task_list(self._since(), self.ctx.now().date().isoformat())
        return tasks, tasklist.plan_day(tasks, tasklist.today_limit(self._hard_day()))

    def _add(self) -> None:
        text = self.entry.text().strip()
        if not text:
            return
        tasks, _plan = self._plan()
        if not tasklist.can_add(tasks):
            self.notice.setText(f"Açık iş sayısı {tasklist.OPEN_MAX}'e ulaştı. Önce birkaçını tamamla ya da kaldır.")
            self.notice.show()
            return
        try:
            new_id = self.ctx.store.task_add(text, to_epoch(self.ctx.now()))
        except ValueError:
            return
        _tasks, plan = self._plan()
        if tasklist.lands_in_backlog(plan, new_id):
            self.notice.setText("Bugünün yerleri dolu; iş \"Açık işler\" listesine eklendi, sırası gelince bugüne geçer.")
            self.notice.show()
        elif self.mode == "backlog":
            self.notice.setText("Bugünün yeri boştu; iş bugünün işlerine geçti.")
            self.notice.show()
        else:
            self.notice.hide()
        self.entry.clear()
        self._changed()

    def _changed(self) -> None:
        self.refresh(True)
        if self.on_change:
            self.on_change()

    def refresh(self, force: bool = False) -> None:
        _tasks, plan = self._plan()
        shown = list(plan.today_open) + list(plan.today_done) if self.mode == "today" else list(plan.backlog)
        sig = [(t["id"], t["done_ts"] is not None, t.get("floor_text")) for t in shown] + [self._hard_day()]
        if sig == self._sig and not force:
            return
        self._sig = sig
        clear_layout(self.rows)
        for t in shown:
            row = QHBoxLayout()
            row.setSpacing(8)
            hard = self._hard_day()
            floor = str(t.get("floor_text") or "")
            cb = QCheckBox(tasklist.shown_text(t, hard) + (f"   ·   taban: {floor}" if floor and not hard and self.mode == "today" else ""))
            cb.setChecked(t["done_ts"] is not None)
            cb.toggled.connect(lambda on, tid=t["id"]: self._toggle(tid, on))
            row.addWidget(cb, 1)
            if self.mode == "today":
                fb = button("Taban" if not floor else "Tabanı değiştir", "ghost")
                fb.setToolTip("En kötü günde yapılacak minimum. Zor gün işaretliyken iş bu küçük hâliyle gösterilir.")
                fb.clicked.connect(lambda _c=False, tid=t["id"], cur=floor: self._edit_floor(tid, cur))
                row.addWidget(fb)
            rm = button("Sil", "ghost")
            rm.clicked.connect(lambda _c=False, tid=t["id"]: self._delete(tid))
            row.addWidget(rm)
            self.rows.addLayout(row)
        if not shown:
            if self.mode == "backlog":
                text = "Bekleyen iş yok."
            elif self._hard_day():
                text = "Bugün tek küçük hedef yeter."
            else:
                text = "Bugün için görev yok. Küçük tut: üç tane yeter."
            self.rows.addWidget(label(text, "small"))

    def _edit_floor(self, task_id: int, current: str) -> None:
        text, ok = QInputDialog.getText(self, "Taban hedef", "En kötü günde yapılacak minimum (boş bırakırsan kaldırılır):",
                                        QLineEdit.Normal, current)
        if ok:
            self.ctx.store.task_set_floor(task_id, text)
            self._changed()

    def _toggle(self, task_id: int, on: bool) -> None:
        self.ctx.store.task_set_done(task_id, on, to_epoch(self.ctx.now()))
        self._changed()

    def _delete(self, task_id: int) -> None:
        self.ctx.store.task_delete(task_id)
        self._changed()
