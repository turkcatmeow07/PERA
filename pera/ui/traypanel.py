"""Küçük, bağımsız tepsi paneli. Günlük işler için ana pencereyi açmayı gerektirmez."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..core.clock import day_bounds, fmt_duration, fmt_hhmm, to_epoch
from ..core import tasklist, usage
from .theme import tokens


class TrayPanel(QWidget):
    def __init__(self, controller):
        super().__init__(None, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.controller = controller
        self.setObjectName("PeraTrayPanel")
        self.setFixedWidth(340)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(18, 16, 18, 16)
        self.root.setSpacing(10)
        head = QHBoxLayout()
        self.title = QLabel("Pera")
        self.title.setStyleSheet("font-size:18px;font-weight:600;background:transparent")
        head.addWidget(self.title)
        head.addStretch(1)
        self.close_btn = QPushButton("×")
        self.close_btn.setFixedSize(28, 28)
        self.close_btn.clicked.connect(self.hide)
        head.addWidget(self.close_btn)
        self.root.addLayout(head)
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        self.summary.setStyleSheet("background:transparent;color:" + tokens()["muted"])
        self.root.addWidget(self.summary)
        self.root.addWidget(QLabel("Bugünün üç işi"))
        self.tasks_layout = QVBoxLayout()
        self.tasks_layout.setSpacing(5)
        self.root.addLayout(self.tasks_layout)
        self.empty = QLabel("Henüz görev eklemedin.")
        self.empty.setStyleSheet("background:transparent;color:" + tokens()["muted"])
        self.root.addWidget(self.empty)
        self.root.addSpacing(4)
        actions = QHBoxLayout()
        self.focus_btn = QPushButton("Odak başlat")
        self.focus_btn.setProperty("variant", "primary")
        self.focus_btn.clicked.connect(self._focus)
        self.snooze_btn = QPushButton("Sustur")
        self.snooze_btn.clicked.connect(self._snooze)
        actions.addWidget(self.focus_btn)
        actions.addWidget(self.snooze_btn)
        self.root.addLayout(actions)
        self.open_btn = QPushButton("Pera'yı aç")
        self.open_btn.clicked.connect(self._open)
        self.root.addWidget(self.open_btn)
        self.setStyleSheet("""#PeraTrayPanel { background:%s; border:1px solid %s; border-radius:14px; }
            QLabel { background:transparent; }""" % (tokens()["raised"], tokens()["line_strong"]))

    def refresh(self) -> None:
        self.setStyleSheet("""#PeraTrayPanel { background:%s; border:1px solid %s; border-radius:14px; }
            QLabel { background:transparent; }""" % (tokens()["raised"], tokens()["line_strong"]))
        self.summary.setStyleSheet("background:transparent;color:" + tokens()["muted"])
        self.empty.setStyleSheet("background:transparent;color:" + tokens()["muted"])
        c = self.controller
        now = c.brain.clock()
        info = c.brain.night_info(now)
        left = fmt_duration(max(0, info.remaining_s)) if info.remaining_s > 0 else "kapanış vakti geçti"
        pieces = [f"Yatış planına {left} var. Uyanış {fmt_hhmm(info.night.wake)}."]
        if c.settings.get("tracking", "enabled"):
            try:
                report = usage.day_report(c.store, now.date(), to_epoch(now))
                pieces.append(f"Bugün aktif kullanım: {fmt_duration(report.active_s)}.")
            except Exception:
                pieces.append("Günlük kullanım özeti şu an alınamadı.")
        else:
            pieces.append("Kullanım takibi kapalı.")
        self.summary.setText(" ".join(pieces))
        while self.tasks_layout.count():
            item = self.tasks_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        day_start, _ = day_bounds(now.date())
        brain = getattr(c, "brain", None)
        limit = brain.daily_task_limit(now) if brain is not None else tasklist.TODAY_LIMIT     # zor günde tek küçük hedef
        tasks = tasklist.plan_day(c.store.task_list(day_start, now.date().isoformat()), limit).today_open
        self.empty.setVisible(not tasks)
        for task in tasks:
            cb = QCheckBox(task["text"])
            cb.setToolTip(task["text"])
            cb.toggled.connect(lambda on, task_id=task["id"]: self._task_done(task_id, on))
            self.tasks_layout.addWidget(cb)
        snooze = c.store.snooze_active(to_epoch(now))
        self.snooze_btn.setText("Susturmayı bitir" if snooze else "Sustur")
        self.snooze_btn.setEnabled(True)

    def show_near_tray(self, tray) -> None:
        self.refresh()
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        if tray and tray.geometry().isValid():
            rect = tray.geometry()
            x = rect.center().x() - self.width() // 2
            y = rect.top() - self.sizeHint().height() - 10
        else:
            area = screen.availableGeometry()
            x = area.right() - self.width() - 12
            y = area.bottom() - self.sizeHint().height() - 12
        area = screen.availableGeometry()
        x = max(area.left() + 8, min(x, area.right() - self.width() - 8))
        y = max(area.top() + 8, min(y, area.bottom() - self.sizeHint().height() - 8))
        self.adjustSize()
        self.move(x, y)
        self.show()
        self.raise_()

    def _task_done(self, task_id: int, done: bool) -> None:
        self.controller.store.task_set_done(task_id, done, to_epoch(self.controller.brain.clock()))
        self.refresh()
        if self.controller.window:
            self.controller.window.refresh_current(True)

    def _focus(self) -> None:
        self.hide()
        self.controller.start_focus(None)

    def _snooze(self) -> None:
        self.hide()
        if self.controller.store.snooze_active(to_epoch(self.controller.brain.clock())):
            self.controller.end_snooze()
        else:
            self.controller.open_snooze()

    def _open(self) -> None:
        self.hide()
        self.controller.show_window()
