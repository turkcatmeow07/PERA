"""Özel çizimli bileşenler: anahtar, grafikler, gün şeridi, halka, bahçe."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton,
                               QSizePolicy, QToolTip, QVBoxLayout, QWidget)

from ..core import helptext
from ..core.clock import fmt_duration
from . import icons, theme
from .theme import tokens


# ---- Küçük yardımcılar ------------------------------------------------------------------

def label(text: str = "", role: str = "", wrap: bool = False) -> QLabel:
    lab = QLabel(text)
    if role:
        lab.setProperty("role", role)
    lab.setWordWrap(wrap)
    lab.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
    return lab


def button(text: str, variant: str = "", on_click=None) -> QPushButton:
    b = QPushButton(text)
    if variant:
        b.setProperty("variant", variant)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setAutoDefault(False)
    if on_click:
        b.clicked.connect(lambda _checked=False: on_click())
    return b


def vbox(*items, spacing: int = 8, margins: tuple[int, int, int, int] = (0, 0, 0, 0)) -> QVBoxLayout:
    lay = QVBoxLayout()
    lay.setSpacing(spacing)
    lay.setContentsMargins(*margins)
    for item in items:
        _add(lay, item)
    return lay


def hbox(*items, spacing: int = 8, margins: tuple[int, int, int, int] = (0, 0, 0, 0)) -> QHBoxLayout:
    lay = QHBoxLayout()
    lay.setSpacing(spacing)
    lay.setContentsMargins(*margins)
    for item in items:
        _add(lay, item)
    return lay


def _add(lay, item) -> None:
    if item is None:
        lay.addStretch(1)
    elif isinstance(item, QWidget):
        lay.addWidget(item)
    else:
        lay.addLayout(item)


def wrap(layout) -> QWidget:
    w = QWidget()
    w.setLayout(layout)
    return w


def divider(vertical: bool = False) -> QFrame:
    line = _Divider(vertical)
    return line


class _Divider(QWidget):
    def __init__(self, vertical: bool):
        super().__init__()
        self.vertical = vertical
        if vertical:
            self.setFixedWidth(1)
        else:
            self.setFixedHeight(1)

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(tokens()["line"]))


class Section(QWidget):
    """Başlık + açıklama + içerik. Kutu çizmez; ayrımı boşluk ve ince çizgi yapar."""

    def __init__(self, title: str, hint: str = ""):
        super().__init__()
        self.body = QVBoxLayout()
        self.body.setSpacing(10)
        self.body.setContentsMargins(0, 0, 0, 0)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(4)
        self.title_label = label(title, "h2")
        outer.addWidget(self.title_label)
        self.hint_label = label(hint, "small", wrap=True) if hint else None
        if self.hint_label is not None:
            outer.addWidget(self.hint_label)
        outer.addSpacing(6)
        outer.addLayout(self.body)

    def set_texts(self, title: str, hint: str | None = None) -> None:
        self.title_label.setText(title)
        if hint is not None and self.hint_label is not None:
            self.hint_label.setText(hint)

    def add(self, item) -> None:
        _add(self.body, item)


class Surface(QWidget):
    """Hafif yükseltilmiş alan (yalnızca öne çıkan yerlerde kullanılır)."""

    def __init__(self, radius: int = 12):
        super().__init__()
        self.radius = radius

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = tokens()
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), self.radius, self.radius)
        p.fillPath(path, QColor(t["surface"]))
        p.setPen(QPen(QColor(t["line"]), 1))
        p.drawPath(path)


class IconLabel(QWidget):
    def __init__(self, name: str, size: int = 18, role: str = "muted"):
        super().__init__()
        self.name, self.role = name, role
        self.setFixedSize(size, size)

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        paint_color = QColor(tokens()["ink" if self.role == "ink" else "muted"])
        icons.paint_icon(p, self.name, QRectF(self.rect()), paint_color)


# ---- Anahtar ---------------------------------------------------------------------------------

class Toggle(QAbstractButton):
    def __init__(self, checked: bool = False):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(40, 22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def sizeHint(self) -> QSize:
        return QSize(40, 22)

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = tokens()
        on = self.isChecked()
        track = QColor(t["leaf"] if on else t["line_strong"])
        if not self.isEnabled():
            track.setAlpha(110)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(QRectF(0, 0, 40, 22), 11, 11)
        knob = QColor(t["on_leaf"] if on else t["raised"])
        p.setBrush(knob)
        x = 20 if on else 2
        p.drawEllipse(QRectF(x, 2, 18, 18))
        if self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(t["pear"]), 2))
            p.drawRoundedRect(QRectF(-1, -1, 42, 24), 12, 12)


class _InfoPopup(QFrame):
    """ℹ butonunun açtığı küçük açıklama balonu: dışarı tıklayınca ya da Esc ile kapanır, odak çalmaz."""

    def __init__(self, parent: QWidget, text: str):
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        t = tokens()
        self.setStyleSheet(f"QFrame#info {{ background: {t['raised']}; border: 1px solid {t['line_strong']}; border-radius: 10px; }}"
                           f"QLabel {{ background: transparent; color: {t['ink']}; }}")
        self.setObjectName("info")
        lab = QLabel(text)
        lab.setWordWrap(True)
        lab.setFixedWidth(300)
        lab.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.addWidget(lab)


class InfoButton(QAbstractButton):
    """Küçük \"i\" düğmesi (emoji değil, kodla çizilir). Tıklayınca, Enter/Boşluk ile ya da fareyle üstünde beklenince kısa açıklama gösterir."""

    def __init__(self, key: str):
        super().__init__()
        self.key = key
        self._text = helptext.text(key)
        self.setFixedSize(18, 18)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setToolTip(helptext.parts(key)[0])
        self.setAccessibleName("Bilgi")
        self.setAccessibleDescription(self._text)
        self.clicked.connect(self.show_info)
        self._popup: _InfoPopup | None = None

    def sizeHint(self) -> QSize:
        return QSize(18, 18)

    def show_info(self) -> None:
        self._popup = _InfoPopup(self, self._text)
        self._popup.adjustSize()
        spot = self.mapToGlobal(self.rect().bottomLeft())
        screen = self.screen().availableGeometry() if self.screen() else None
        x, y = spot.x() - 8, spot.y() + 6
        if screen is not None:
            x = max(screen.left() + 8, min(x, screen.right() - self._popup.width() - 8))
            if y + self._popup.height() > screen.bottom():
                y = self.mapToGlobal(self.rect().topLeft()).y() - self._popup.height() - 6
        self._popup.move(x, y)
        self._popup.show()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = tokens()
        hot = self.underMouse() or self.hasFocus()
        color = QColor(t["ink"] if hot else t["muted"])
        p.setPen(QPen(color, 1.3))
        p.setBrush(QColor(t["hover"]) if hot else Qt.BrushStyle.NoBrush)
        p.drawEllipse(QRectF(1.5, 1.5, 15, 15))
        font = QFont(self.font())
        font.setPixelSize(11)
        font.setWeight(QFont.Weight.DemiBold)
        p.setFont(font)
        p.drawText(QRectF(0, 0, 18, 18), Qt.AlignmentFlag.AlignCenter, "i")

    def enterEvent(self, e) -> None:
        self.update()

    def leaveEvent(self, e) -> None:
        self.update()


def setting_row(title: str, hint: str, control: QWidget, info: str | None = None) -> QWidget:
    """Ayar satırı: başlık (+ ℹ), tek satırlık ipucu ve sağda denetim. `info`: `core/helptext.py` anahtarı."""
    info = info or helptext.info_key(title)
    head = wrap(hbox(label(title), InfoButton(info), None, spacing=6)) if info else label(title)
    text = vbox(head, label(hint, "small", wrap=True) if hint else None, spacing=2)
    row = hbox(text, None, control, spacing=16)
    row.setAlignment(control, Qt.AlignmentFlag.AlignVCenter)
    return wrap(row)


class Segmented(QWidget):
    changed = Signal(int)

    def __init__(self, options: list[str], current: int = 0):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(1, 0, 0, 0)
        lay.setSpacing(0)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        for i, text in enumerate(options):
            b = QPushButton(text)
            b.setCheckable(True)
            b.setProperty("variant", "seg")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.group.addButton(b, i)
            lay.addWidget(b)
            if i == current:
                b.setChecked(True)
        self.group.idClicked.connect(self.changed.emit)

    def index(self) -> int:
        return self.group.checkedId()

    def set_index(self, i: int) -> None:
        button_ = self.group.button(i)
        if button_:
            button_.setChecked(True)


class TabPanel(QWidget):
    """Sekme içeriği: Page gövdesiyle aynı aralıkta dikey yığın."""

    def __init__(self):
        super().__init__()
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(26)

    def add(self, item) -> None:
        _add(self.body, item)


class TabHost(QWidget):
    """Sayfa içi sekmeler (Oturum | Hareket molası | Ayarlar gibi). Yalnızca seçili panel görünür; diğerleri yer tutmaz.

    Adlandırılmış seçim (`select_name`) derin bağlantı içindir: arama ve \"Değiştir →\" bağlantıları sekmeyi adıyla açar."""
    changed = Signal(int)

    def __init__(self, names: list[str], current: int = 0):
        super().__init__()
        self.names = list(names)
        self.bar = Segmented(self.names, current)
        self.panels = [TabPanel() for _ in self.names]
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(22)
        lay.addWidget(self.bar, 0, Qt.AlignmentFlag.AlignLeft)
        for panel in self.panels:
            lay.addWidget(panel)
        self.bar.changed.connect(self._show)
        self._show(current, emit=False)

    def panel(self, index: int) -> TabPanel:
        return self.panels[index]

    def index(self) -> int:
        return self.bar.index()

    def select(self, index: int) -> None:
        if 0 <= index < len(self.panels):
            self.bar.set_index(index)
            self._show(index)

    def select_name(self, name: str) -> bool:
        if name in self.names:
            self.select(self.names.index(name))
            return True
        return False

    def _show(self, index: int, emit: bool = True) -> None:
        for i, panel in enumerate(self.panels):
            panel.setVisible(i == index)
        if emit:
            self.changed.emit(index)


class PlanStrip(QWidget):
    """Oturum planı şeridi: çalışma blokları, hareket molaları ve sondaki mola, duvar saati süresine orantılı.

    Aynı görünüm Odak sayfasının \"Hareket molası\" sekmesinde canlı önizleme olarak kullanılır."""

    def __init__(self):
        super().__init__()
        self._plan = None
        self.setMinimumHeight(54)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_plan(self, plan) -> None:
        self._plan = plan
        self.update()

    def segments(self) -> list[tuple[str, int]]:
        """[(tür, dk)]: tür ∈ block | move | final. Saf veri; çizim ve test buradan okur."""
        plan = self._plan
        if plan is None:
            return []
        out: list[tuple[str, int]] = []
        for i, b in enumerate(plan.blocks):
            out.append(("block", b))
            if i < len(plan.blocks) - 1 and plan.move_break_min:
                out.append(("move", plan.move_break_min))
        out.append(("final", plan.final_break_min))
        return out

    def paintEvent(self, _e) -> None:
        segs = self.segments()
        if not segs:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = tokens()
        total = sum(m for _k, m in segs)
        gap = 3
        width = self.width() - gap * (len(segs) - 1)
        x, top, h = 0.0, 18, 14
        colors = {"block": QColor(t["pear"]), "move": QColor(t["leaf"]), "final": QColor(t["line_strong"])}
        font = QFont(self.font())
        font.setPixelSize(11)
        p.setFont(font)
        for kind, minutes in segs:
            w = max(6.0, width * minutes / total)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(colors[kind])
            p.drawRoundedRect(QRectF(x, top, w, h), 4, 4)
            if w >= 26 or kind == "block":
                p.setPen(QColor(t["ink"] if kind == "block" else t["muted"]))
                p.drawText(QRectF(x - 8, top + h + 4, w + 16, 16), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, f"{minutes} dk")
            x += w + gap
        lx = 0.0
        fm = p.fontMetrics()
        for kind, text in (("block", "Çalışma"), ("move", "Hareket molası"), ("final", "Sondaki mola")):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(colors[kind])
            p.drawEllipse(QRectF(lx, 3, 8, 8))
            p.setPen(QColor(t["muted"]))
            p.drawText(QRectF(lx + 13, 0, 130, 14), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
            lx += 13 + fm.horizontalAdvance(text) + 18


# ---- Grafikler ----------------------------------------------------------------------------------

class BarChart(QWidget):
    """Basit çubuk grafik. values: saniye; labels: eksen yazıları (seyrek gösterilir)."""

    def __init__(self, height: int = 150):
        super().__init__()
        self.values: list[float] = []
        self.labels: list[str] = []
        self.highlight = -1
        self.label_every = 1
        self.setMinimumHeight(height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(height)
        self.setMouseTracking(True)

    def set_data(self, values: list[float], labels: list[str], highlight: int = -1, label_every: int = 1) -> None:
        self.values, self.labels, self.highlight, self.label_every = list(values), list(labels), highlight, label_every
        self.update()

    def _geometry(self):
        n = max(1, len(self.values))
        left, bottom = 4, 22
        width = self.width() - left * 2
        slot = width / n
        return n, left, bottom, slot

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = tokens()
        n, left, bottom, slot = self._geometry()
        top = 6
        base_y = self.height() - bottom
        peak = max(self.values + [1])
        p.setPen(QPen(QColor(t["line"]), 1))
        p.drawLine(QPointF(0, base_y + 0.5), QPointF(self.width(), base_y + 0.5))
        bar_w = max(3.0, slot * 0.58)
        p.setFont(theme.font(11))
        for i, v in enumerate(self.values):
            h = 0 if v <= 0 else max(2.0, (base_y - top) * v / peak)
            x = left + i * slot + (slot - bar_w) / 2
            color = QColor(t["leaf"] if i == self.highlight else t["idle"])
            if i == self.highlight:
                color = QColor(t["active"])
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(color)
            if h > 0:
                p.drawRoundedRect(QRectF(x, base_y - h, bar_w, h), 2.5, 2.5)
            if i < len(self.labels) and i % self.label_every == 0:
                p.setPen(QColor(t["muted"]))
                p.drawText(QRectF(left + i * slot - 10, base_y + 4, slot + 20, 16), Qt.AlignmentFlag.AlignCenter, self.labels[i])

    def mouseMoveEvent(self, e) -> None:
        n, left, _b, slot = self._geometry()
        i = int((e.position().x() - left) // slot)
        if 0 <= i < len(self.values):
            name = self.labels[i] if i < len(self.labels) else str(i)
            QToolTip.showText(e.globalPosition().toPoint(), f"{name}: {fmt_duration(self.values[i])}", self)


class DayStrip(QWidget):
    """Günün 24 saatlik şeridi: aktif / boşta / bilinmeyen + şimdi işareti."""

    def __init__(self):
        super().__init__()
        self.segments: list[tuple[float, float, str]] = []
        self.now_frac: float | None = None
        self.setFixedHeight(52)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_data(self, segments: list[tuple[float, float, str]], now_frac: float | None) -> None:
        self.segments, self.now_frac = segments, now_frac
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = tokens()
        w = self.width()
        bar = QRectF(0, 4, w, 22)
        path = QPainterPath()
        path.addRoundedRect(bar, 5, 5)
        p.fillPath(path, QColor(t["line"]))
        p.setClipPath(path)
        for a, b, kind in self.segments:
            r = QRectF(bar.left() + a * w, bar.top(), max(1.0, (b - a) * w), bar.height())
            if kind == "active":
                p.fillRect(r, QColor(t["active"]))
            elif kind == "idle":
                p.fillRect(r, QColor(t["idle"]))
            else:
                p.fillRect(r, QBrush(QColor(t["unknown"]), Qt.BrushStyle.BDiagPattern))
        p.setClipping(False)
        p.setFont(theme.font(11))
        p.setPen(QColor(t["muted"]))
        for hour in (0, 6, 12, 18, 24):
            x = hour / 24 * w
            align = Qt.AlignmentFlag.AlignLeft if hour == 0 else (Qt.AlignmentFlag.AlignRight if hour == 24 else Qt.AlignmentFlag.AlignHCenter)
            rect = QRectF(x - 20 if 0 < hour < 24 else (x if hour == 0 else x - 40), 30, 40, 16)
            p.drawText(rect, align, f"{hour:02d}")
        if self.now_frac is not None:
            x = self.now_frac * w
            p.setPen(QPen(QColor(t["pear"] if theme.name() == "dark" else t["ink"]), 2))
            p.drawLine(QPointF(x, 0), QPointF(x, 28))


class Legend(QWidget):
    def __init__(self, items: list[tuple[str, str]]):
        super().__init__()
        self.items = items
        self.setFixedHeight(18)
        self.setMinimumWidth(sum(90 + len(txt) * 3 for _k, txt in items))

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = tokens()
        p.setFont(theme.font(12))
        x = 0.0
        for kind, text in self.items:
            r = QRectF(x, 3, 12, 12)
            if kind == "unknown":
                p.fillRect(r, QBrush(QColor(t["unknown"]), Qt.BrushStyle.BDiagPattern))
            else:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(t[kind]))
                p.drawRoundedRect(r, 3, 3)
            p.setPen(QColor(t["muted"]))
            width = p.fontMetrics().horizontalAdvance(text)
            p.drawText(QPointF(x + 18, 14), text)
            x += 18 + width + 18


class AppBars(QWidget):
    """Uygulama listesi: ad + yatay çubuk + süre."""

    def __init__(self):
        super().__init__()
        self.rows: list[tuple[str, int]] = []
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(40)

    def set_rows(self, rows: list[tuple[str, int]]) -> None:
        self.rows = rows
        self.setFixedHeight(max(40, len(rows) * 34))
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = tokens()
        peak = max([s for _n, s in self.rows] + [1])
        name_w, time_w = 150, 70
        bar_x, bar_w = name_w + 8, max(10, self.width() - name_w - time_w - 16)
        for i, (name, secs) in enumerate(self.rows):
            y = i * 34
            p.setFont(theme.font(14))
            p.setPen(QColor(t["ink"]))
            p.drawText(QRectF(0, y, name_w, 28), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       p.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, name_w))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(t["line"]))
            p.drawRoundedRect(QRectF(bar_x, y + 10, bar_w, 8), 4, 4)
            p.setBrush(QColor(t["leaf"]))
            p.drawRoundedRect(QRectF(bar_x, y + 10, max(4.0, bar_w * secs / peak), 8), 4, 4)
            p.setPen(QColor(t["muted"]))
            p.setFont(theme.font(13))
            p.drawText(QRectF(self.width() - time_w, y, time_w, 28), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                       fmt_duration(secs, short=False))


class Ring(QWidget):
    def __init__(self, size: int = 200):
        super().__init__()
        self.progress = 0.0
        self.mode = "idle"
        self.main_text = "25:00"
        self.sub_text = ""
        self.setFixedSize(size, size)

    def set_state(self, progress: float, mode: str, main_text: str, sub_text: str) -> None:
        self.progress, self.mode, self.main_text, self.sub_text = progress, mode, main_text, sub_text
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = tokens()
        r = QRectF(self.rect()).adjusted(10, 10, -10, -10)
        pen = QPen(QColor(t["line"]), 8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawEllipse(r)
        if self.progress > 0:
            pen.setColor(QColor(t["dusk"] if self.mode == "break" else t["leaf"]))
            p.setPen(pen)
            p.drawArc(r, 90 * 16, int(-self.progress * 360 * 16))
        p.setPen(QColor(t["ink"]))
        p.setFont(theme.font(40, QFont.Weight.Light, display=True))
        p.drawText(QRectF(0, self.height() / 2 - 34, self.width(), 52), Qt.AlignmentFlag.AlignCenter, self.main_text)
        p.setPen(QColor(t["muted"]))
        p.setFont(theme.font(13))
        p.drawText(QRectF(0, self.height() / 2 + 16, self.width(), 22), Qt.AlignmentFlag.AlignCenter, self.sub_text)


class GardenView(QWidget):
    """Son 7 gün: her tamamlanan odak oturumu bir armut. Hiçbir şey çürümez."""

    def __init__(self):
        super().__init__()
        self.days: list[tuple[str, int]] = []
        self.moons: list[bool] = []
        self.setFixedHeight(120)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_days(self, days: list[tuple[str, int]], moons: list[bool] | None = None) -> None:
        self.days = days
        self.moons = moons or []
        self.update()

    def _pear(self, p: QPainter, cx: float, cy: float, s: float, col: QColor) -> None:
        body = QPainterPath()
        body.moveTo(cx, cy - s * 0.55)
        body.cubicTo(cx + s * 0.28, cy - s * 0.55, cx + s * 0.3, cy - s * 0.2, cx + s * 0.5, cy + s * 0.15)
        body.cubicTo(cx + s * 0.66, cy + s * 0.62, cx - s * 0.66, cy + s * 0.62, cx - s * 0.5, cy + s * 0.15)
        body.cubicTo(cx - s * 0.3, cy - s * 0.2, cx - s * 0.28, cy - s * 0.55, cx, cy - s * 0.55)
        p.fillPath(body, col)
        stem = QPen(QColor(tokens()["muted"]), max(1.0, s * 0.07))
        stem.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(stem)
        p.drawLine(QPointF(cx, cy - s * 0.55), QPointF(cx + s * 0.06, cy - s * 0.82))

    def _moon(self, p: QPainter, cx: float, cy: float, r: float) -> None:
        outer = QPainterPath()
        outer.addEllipse(QPointF(cx, cy), r, r)
        cut = QPainterPath()
        cut.addEllipse(QPointF(cx + r * 0.55, cy - r * 0.2), r * 0.85, r * 0.85)
        p.fillPath(outer.subtracted(cut), QColor(tokens()["pear"]))

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = tokens()
        n = max(1, len(self.days))
        slot = self.width() / n
        p.setFont(theme.font(11))
        pear_col = QColor(t["pear"])
        for i, (name, count) in enumerate(self.days):
            cx = slot * i + slot / 2
            p.setPen(QColor(t["muted"]))
            p.drawText(QRectF(slot * i, self.height() - 18, slot, 16), Qt.AlignmentFlag.AlignCenter, name)
            if i < len(self.moons) and self.moons[i]:
                self._moon(p, slot * i + 14, 14, 9)               # temiz gece ödülü
            shown = min(count, 3)
            for k in range(shown):
                self._pear(p, cx, self.height() - 44 - k * 24, 20, pear_col)
            if count > 3:
                p.setPen(QColor(t["ink"]))
                p.drawText(QRectF(slot * i, 0, slot, 14), Qt.AlignmentFlag.AlignCenter, f"{count}")
            elif count == 0:
                p.setPen(QPen(QColor(t["line_strong"]), 1))
                p.drawLine(QPointF(cx - 6, self.height() - 38), QPointF(cx + 6, self.height() - 38))
