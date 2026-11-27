"""Ana pencere: sol gezinme + sayfa yığını."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

from ..brand import APP_NAME
from . import icons, theme
from .frame import FramelessWindow
from .pages.daily import DailyPage
from .pages.focus import FocusPage
from .pages.health import HealthPage
from .pages.night import NightPage
from .pages.notifications import NotificationsPage
from .pages.mascot import MascotPage
from .pages.overview import OverviewPage
from .pages.settings_page import SettingsPage
from .pages.usage import UsagePage
from .theme import tokens
from .widgets import label

NAV = [("overview", "Genel bakış", "overview"), ("daily", "Günlük", "daily"), ("usage", "Kullanım", "usage"), ("focus", "Odak ve molalar", "focus"),
       ("night", "Gece rutini", "night"), ("notifications", "Bildirimler", "bell"), ("health", "Sağlık kontrolü", "check"), ("mascot", "Pear", "pet"), ("settings", "Ayarlar ve gizlilik", "settings")]


class NavButton(QAbstractButton):
    def __init__(self, icon: str, text: str):
        super().__init__()
        self.icon_name = icon
        self.badge = 0
        self.setText(text)
        self.setCheckable(True)
        # Mouse selection no longer leaves Qt's dotted focus frame around the tab.
        # Keyboard users can still reach every tab with Tab/Shift+Tab.
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setFixedHeight(40)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = tokens()
        on = self.isChecked()
        if on or self.underMouse():
            p.fillRect(self.rect(), QColor(t["sel"] if on else t["hover"]))
        if on:
            p.fillRect(0, 8, 3, self.height() - 16, QColor(t["pear"] if theme.name() == "dark" else t["leaf"]))
        if self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(t["leaf"]), 1))
            p.drawRoundedRect(self.rect().adjusted(3, 3, -3, -3), 7, 7)
        icons.paint_icon(p, self.icon_name, QRectF(16, 10, 20, 20), QColor(t["ink"] if on else t["muted"]))
        p.setPen(QColor(t["ink"] if on else t["muted"]))
        f = theme.font(14, theme.QFont.Weight.DemiBold if on else theme.QFont.Weight.Normal)
        p.setFont(f)
        p.drawText(QRectF(48, 0, self.width() - 56, self.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())
        if self.badge > 0:
            text = str(self.badge) if self.badge < 100 else "99+"
            w = 22 if len(text) < 3 else 30
            box = QRectF(self.width() - w - 14, (self.height() - 18) / 2, w, 18)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(t["pear"] if theme.name() == "dark" else t["leaf"]))
            p.drawRoundedRect(box, 9, 9)
            p.setPen(QColor(t["bg"] if "bg" in t else "#10201c"))
            p.setFont(theme.font(11, theme.QFont.Weight.DemiBold))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    def enterEvent(self, e) -> None:
        self.update()

    def leaveEvent(self, e) -> None:
        self.update()


class Sidebar(QWidget):
    selected = Signal(str)

    def __init__(self):
        super().__init__()
        self.setFixedWidth(212)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 18, 0, 14)
        lay.setSpacing(2)
        self.buttons: dict[str, NavButton] = {}
        for key, text, icon in NAV:
            b = NavButton(icon, text)
            b.clicked.connect(lambda _c=False, k=key: self.selected.emit(k))
            self.buttons[key] = b
            lay.addWidget(b)
        lay.addStretch(1)
        self.status = label("", "small", wrap=True)
        self.status.setContentsMargins(18, 0, 14, 0)
        lay.addWidget(self.status)

    def select(self, key: str) -> None:
        for k, b in self.buttons.items():
            b.setChecked(k == key)

    def set_badge(self, key: str, n: int) -> None:
        b = self.buttons.get(key)
        if b is not None and b.badge != n:
            b.badge = n
            b.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        t = tokens()
        p.fillRect(self.rect(), QColor(t["side"]))
        p.setPen(QPen(QColor(t["line"]), 1))
        p.drawLine(self.width() - 1, 0, self.width() - 1, self.height())


class MainWindow(FramelessWindow):
    def __init__(self, ctx):
        super().__init__(APP_NAME, (900, 640))
        self.ctx = ctx
        self.resize(1040, 720)
        row = QHBoxLayout(self.content)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.sidebar = Sidebar()
        row.addWidget(self.sidebar)
        self.stack = QStackedWidget()
        row.addWidget(self.stack, 1)
        self.pages: dict[str, QWidget] = {}
        for key, cls in (("overview", OverviewPage), ("daily", DailyPage), ("usage", UsagePage), ("focus", FocusPage),
                         ("night", NightPage), ("notifications", NotificationsPage), ("health", HealthPage), ("mascot", MascotPage), ("settings", SettingsPage)):
            try:
                page = cls(ctx)
            except Exception as exc:  # tek sayfanın hatası uygulamayı düşürmesin
                from ..logs import get_logger
                get_logger("ui").exception("sayfa oluşturulamadı: %s", key)
                page = label(f"Bu sayfa yüklenemedi ({type(exc).__name__}). Günlük dosyasına bak.", "warn", wrap=True)
            self.pages[key] = page
            self.stack.addWidget(page)
        self.sidebar.selected.connect(self.show_page)
        self.show_page("overview")

    def show_page(self, key: str) -> None:
        self.current = key
        self.stack.setCurrentWidget(self.pages[key])
        self.sidebar.select(key)
        page = self.pages[key]
        if hasattr(page, "refresh"):
            page.refresh(True)

    def refresh_current(self, force: bool = False) -> None:
        page = self.pages.get(getattr(self, "current", "overview"))
        if page is not None and hasattr(page, "refresh") and self.isVisible():
            page.refresh(force)

    def set_unread(self, n: int) -> None:
        self.sidebar.set_badge("notifications", n)

    def set_status(self, text: str) -> None:
        self.sidebar.status.setText(text)
