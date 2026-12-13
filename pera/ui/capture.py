"""Yakala kutusu (T11.3): küçük, odak alan pencere. Enter kaydeder, Esc iptal eder.

Odak çalmayan pencerede metin girişi Windows'ta kırılgan olduğundan (K-04 spec §8) Odak Köşesi içine yazdırılmaz; bu ayrı pencere kullanılır.
Kapanınca önceki ön plan pencereye odak dönmesi `Controller` tarafında yapılır (`winapi.restore_foreground`); başlık/içerik okunmaz.
"""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QWidget

from ..core import capture
from .theme import tokens
from .widgets import label


class CaptureBox(QWidget):
    submitted = Signal(str, str)         # (tür, metin)
    closed = Signal()

    def __init__(self):
        flags = Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedWidth(420)
        self.mode = "park"
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 14, 18, 14)
        root.setSpacing(8)
        self.title = label("", "h2")
        root.addWidget(self.title)
        chips = QHBoxLayout()
        chips.setSpacing(6)
        self.chips: dict[str, QPushButton] = {}
        for m in capture.MODES:
            b = QPushButton(capture.MODE_NAMES[m])
            b.setCheckable(True)
            b.setProperty("variant", "chip")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _c=False, mm=m: self.set_mode(mm))
            self.chips[m] = b
            chips.addWidget(b)
        chips.addStretch(1)
        root.addLayout(chips)
        self.edit = QLineEdit()
        self.edit.setMaxLength(capture.PARK_MAX)
        self.edit.returnPressed.connect(self._submit)
        root.addWidget(self.edit)
        self.note = label("Enter kaydeder · Esc vazgeçer", "small")
        root.addWidget(self.note)
        self._done = False

    def set_mode(self, mode: str) -> None:
        self.mode = mode if mode in capture.MODES else "park"
        for m, b in self.chips.items():
            b.setChecked(m == self.mode)
        self.edit.setMaxLength(capture.PURPOSE_MAX if self.mode == "purpose" else capture.PARK_MAX)
        self.title.setText("Aklıma takılan" if self.mode == "park" else "Tek odak")
        self.edit.setPlaceholderText("Şimdi aklına takılan ne? (≤ 90 karakter)" if self.mode == "park" else "Bu oturumda tek hedefin ne? (≤ 80 karakter)")

    def open_at_center(self, mode: str = "park", can_purpose: bool = True) -> None:
        self._done = False
        self.chips["purpose"].setEnabled(can_purpose)
        self.set_mode(mode if can_purpose or mode != "purpose" else "park")
        self.edit.clear()
        self.note.setText("Enter kaydeder · Esc vazgeçer")
        self.adjustSize()
        area = QGuiApplication.primaryScreen().availableGeometry()
        self.move(area.center().x() - self.width() // 2, area.bottom() - self.height() - 120)
        self.show()
        self.raise_()
        self.activateWindow()
        self.edit.setFocus()

    def show_note(self, text: str) -> None:
        self.note.setText(text)

    def _submit(self) -> None:
        text = capture.clean(self.edit.text(), self.mode)
        if text:
            self.submitted.emit(self.mode, text)

    def finish(self) -> None:
        """Kaydedildi ya da vazgeçildi: pencere kapanır, odak iadesi için `closed` yayılır."""
        if self._done:
            return
        self._done = True
        self.hide()
        self.closed.emit()

    def keyPressEvent(self, e) -> None:
        if e.key() == Qt.Key.Key_Escape:
            self.finish()
            return
        super().keyPressEvent(e)

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = tokens()
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)
        p.fillPath(path, QColor(t["raised"]))
        p.setPen(QPen(QColor(t["line_strong"]), 1))
        p.drawPath(path)
