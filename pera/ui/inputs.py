"""Ortak girdi bileşenleri: saat kutusu, gerekçe kutusu, seçenek çipleri."""
from __future__ import annotations

from PySide6.QtCore import QTime, Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QPlainTextEdit, QPushButton, QTimeEdit, QVBoxLayout, QWidget

from ..core.clock import parse_hhmm
from ..core.snooze import normalize_reason, validate_reason
from .widgets import label


class TimeBox(QTimeEdit):
    value_changed = Signal(str)

    def __init__(self, hhmm: str = "23:00"):
        t = parse_hhmm(hhmm)
        super().__init__(QTime(t.hour, t.minute) if t else QTime(23, 0))
        self.setDisplayFormat("HH:mm")
        self.setFixedWidth(96)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.timeChanged.connect(lambda _t: self.value_changed.emit(self.hhmm()))

    def hhmm(self) -> str:
        return self.time().toString("HH:mm")

    def set_hhmm(self, value: str) -> None:
        t = parse_hhmm(value)
        if t:
            self.blockSignals(True)
            self.setTime(QTime(t.hour, t.minute))
            self.blockSignals(False)


class ReasonBox(QWidget):
    """Gerekçe alanı: alt ve üst karakter sınırı gösterilir; içerik kullanıcının vicdanına kalmıştır."""
    validity_changed = Signal(bool)

    def __init__(self, min_chars: int, placeholder: str = "Neden? Dürüstçe, kendi cümlelerinle yaz."):
        super().__init__()
        self.min_chars = min_chars
        self.edit = QPlainTextEdit()
        self.edit.setPlaceholderText(placeholder)
        self.edit.setFixedHeight(78)
        self.edit.setTabChangesFocus(True)
        self.hint = label("", "small")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        lay.addWidget(self.edit)
        lay.addWidget(self.hint)
        self.edit.textChanged.connect(self._changed)
        self._valid = False
        self._changed()

    def text(self) -> str:
        return normalize_reason(self.edit.toPlainText())

    def valid(self) -> bool:
        return self._valid

    def check(self) -> tuple[bool, str]:
        return validate_reason(self.edit.toPlainText(), min_chars=self.min_chars)

    def _changed(self) -> None:
        ok, message = self.check()
        n = len(self.text())
        if ok:
            self.hint.setText(f"{n} karakter" if self.min_chars <= 0 else f"{n} / en az {self.min_chars} karakter — hazır")
        else:
            self.hint.setText(f"{n} / en az {self.min_chars} karakter" if n < self.min_chars else message)
        self._valid = ok
        self.validity_changed.emit(ok)


class Chips(QWidget):
    """Tek seçimli çip grubu. Her çipin bir değeri vardır."""
    changed = Signal(object)

    def __init__(self, options: list[tuple[str, object]], current: int = 0):
        super().__init__()
        self.values = [v for _t, v in options]
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        for i, (text, _v) in enumerate(options):
            b = QPushButton(text)
            b.setCheckable(True)
            b.setProperty("variant", "chip")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.group.addButton(b, i)
            lay.addWidget(b)
            if i == current:
                b.setChecked(True)
        lay.addStretch(1)
        self.group.idClicked.connect(lambda i: self.changed.emit(self.values[i]))

    def value(self):
        i = self.group.checkedId()
        return self.values[i] if i >= 0 else None

    def set_value(self, value) -> None:
        for i, v in enumerate(self.values):
            if v == value:
                self.group.button(i).setChecked(True)

    def current_value(self):
        i = self.group.checkedId()
        return self.values[i] if i >= 0 else None

    def clear(self) -> None:
        """Hiçbir çip seçili olmasın (ör. ayarlar hiçbir hazır profille eşleşmiyorsa)."""
        self.group.setExclusive(False)
        for b in self.group.buttons():
            b.setChecked(False)
        self.group.setExclusive(True)
