"""Ekranın köşesinde beliren küçük bildirim. Odağı çalmaz, tıklanabilir."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from .theme import tokens
from .widgets import button, label


class ToastWindow(QWidget):
    finished = Signal(str, str)      # (tür, eylem) ; eylem 'timeout' olabilir

    def __init__(self, data: dict):
        flags = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                 | Qt.WindowType.WindowDoesNotAcceptFocus)
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.kind = data["kind"]
        self._done = False
        self.setFixedWidth(372)
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(6)
        root.addWidget(label(data["title"], "h2"))
        root.addWidget(label(data["body"], "muted", wrap=True))
        self._pause_label = None
        self._pause_remaining = int(data.get("pause_s", 5)) if self.kind == "awareness" else 0
        self._pause_buttons = []
        if self.kind == "awareness":
            self._pause_label = label(f"Bir an dur. {self._pause_remaining} saniye sonra devam edebilirsin.", "small")
            root.addWidget(self._pause_label)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.setContentsMargins(0, 8, 0, 0)
        row.addStretch(1)
        actions = data.get("actions") or [("dismiss", "Tamam")]
        for i, (action_id, text) in enumerate(actions):
            variant = "primary" if i == 0 and len(actions) > 1 and action_id not in ("dismiss", "later", "snooze") else (
                "ghost" if action_id in ("dismiss", "later", "snooze") else "")
            b = button(text, variant)
            b.clicked.connect(lambda _c=False, a=action_id: self.close_with(a))
            if self.kind == "awareness" and action_id == "dismiss":
                b.setEnabled(False)
                self._pause_buttons.append(b)
            row.addWidget(b)
        root.addLayout(row)
        self._pause_timer = QTimer(self)
        self._pause_timer.setInterval(1000)
        self._pause_timer.timeout.connect(self._pause_tick)
        timeout = data.get("timeout_s")
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        if timeout:
            self._timer.setInterval(int(timeout) * 1000)
            self._timer.timeout.connect(lambda: self.close_with("timeout"))
        self._has_timeout = bool(timeout)

    def _pause_tick(self) -> None:
        self._pause_remaining = max(0, self._pause_remaining - 1)
        if self._pause_label:
            self._pause_label.setText("Devam etmekte serbestsin." if not self._pause_remaining else
                                       f"Bir an dur. {self._pause_remaining} saniye sonra devam edebilirsin.")
        if not self._pause_remaining:
            self._pause_timer.stop()
            for b in self._pause_buttons:
                b.setEnabled(True)

    def present(self, pos: tuple[int, int] | None = None) -> None:
        """`pos`: Odak Köşesi'ne göre hesaplanmış sol-üst konum (T11.1); verilmezse eski sağ alt köşe."""
        self.adjustSize()
        if pos is not None:
            self.move(int(pos[0]), int(pos[1]))
        else:
            screen = QGuiApplication.primaryScreen()
            area = screen.availableGeometry()
            self.move(area.right() - self.width() - 16, area.bottom() - self.height() - 16)
        self.show()
        if self._pause_remaining:
            self._pause_timer.start()
        if self._has_timeout:
            self._timer.start()

    def enterEvent(self, e) -> None:
        self._timer.stop()

    def leaveEvent(self, e) -> None:
        if self._has_timeout and not self._done:
            self._timer.start()

    def close_with(self, action: str) -> None:
        if self._done:
            return
        self._done = True
        self._timer.stop()
        self._pause_timer.stop()
        self.hide()
        self.finished.emit(self.kind, action)
        self.deleteLater()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = tokens()
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)
        p.fillPath(path, QColor(t["raised"]))
        p.setPen(QPen(QColor(t["line_strong"]), 1))
        p.drawPath(path)
