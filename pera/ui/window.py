"""Ana pencere: sol gezinme + sayfa yığını."""
from __future__ import annotations

import time

from PySide6.QtCore import QEvent, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (QAbstractButton, QGraphicsOpacityEffect, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem,
                               QStackedWidget, QVBoxLayout, QWidget)

from ..brand import APP_NAME
from ..core import motion, navmap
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

# Menü üç gruba ayrılır (aralarında boşluk): her gün · izle ve arkadaş · araçlar. Sağlık kontrolü menüden çıktı: Ayarlar › Sistem
# içinden ve menü altındaki durum satırından açılır (`SUB_PAGES`).
NAV = [("overview", "Bugün", "overview"), ("daily", "Plan", "daily"), ("focus", "Odak", "focus"), ("night", "Gece", "night"),
       ("usage", "Geçmiş", "usage"), ("mascot", "Pear", "pet"),
       ("notifications", "Bildirimler", "bell"), ("settings", "Ayarlar", "settings")]
NAV_GROUP_END = frozenset({"night", "mascot"})
SUB_PAGES = {"health": "settings"}            # menüde yeri olmayan sayfa -> menüde vurgulanacak ana sayfa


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


class _Indicator(QWidget):
    """Seçili sayfayı gösteren ince çubuk; Sidebar içinde yay fiziğiyle kayar (hareket seviyesine göre anlık)."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFixedSize(3, 24)

    def paintEvent(self, _e) -> None:
        t = tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(t["pear"] if theme.name() == "dark" else t["leaf"]))
        p.drawRoundedRect(QRectF(0, 0, 3, self.height()), 1.5, 1.5)


class Sidebar(QWidget):
    selected = Signal(str)

    def __init__(self):
        super().__init__()
        self.setFixedWidth(212)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 18, 0, 14)
        lay.setSpacing(2)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Ara…  Ctrl+K")
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName("Sayfa ve ayar ara")
        box = QWidget()
        box_lay = QVBoxLayout(box)
        box_lay.setContentsMargins(12, 0, 12, 10)
        box_lay.addWidget(self.search)
        lay.addWidget(box)
        self.buttons: dict[str, NavButton] = {}
        for key, text, icon in NAV:
            b = NavButton(icon, text)
            b.clicked.connect(lambda _c=False, k=key: self.selected.emit(k))
            self.buttons[key] = b
            lay.addWidget(b)
            if key in NAV_GROUP_END:
                lay.addSpacing(14)
        lay.addStretch(1)
        self.status = label("", "small", wrap=True)
        self.status.setContentsMargins(18, 0, 14, 0)
        lay.addWidget(self.status)
        self.motion_fn = lambda: {}                          # MainWindow ayar bölümünü verir (`ui`)
        self._current: str | None = None
        self.indicator = _Indicator(self)
        self.indicator.hide()
        self._spring = motion.Spring(0.0, motion.NORMAL)
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self._last_tick = 0.0

    def select(self, key: str) -> None:
        for k, b in self.buttons.items():
            b.setChecked(k == key)
        self._current = key
        self._move_indicator(animate=True)

    def _target_y(self) -> float | None:
        b = self.buttons.get(self._current or "")
        return None if b is None or not b.geometry().height() else float(b.geometry().top() + 8)

    def _move_indicator(self, animate: bool) -> None:
        y = self._target_y()
        if y is None:
            return
        ui = self.motion_fn()
        first = not self.indicator.isVisible()
        self._spring.preset = motion.NORMAL if motion.level(ui) == "full" else motion.CALM
        if first or not animate or not self.isVisible() or motion.duration_ms(200, ui) == 0:
            self._timer.stop()
            self._spring.value = self._spring.target = y
            self._spring.velocity = 0.0
            self.indicator.move(0, int(round(y)))
            self.indicator.show()
            return
        self._spring.set_target(y)
        self._last_tick = time.monotonic()
        self._timer.start()

    def _tick(self) -> None:
        now = time.monotonic()
        self._spring.step(now - self._last_tick)
        self._last_tick = now
        self.indicator.move(0, int(round(self._spring.value)))
        if self._spring.settled:
            self._timer.stop()

    def showEvent(self, e) -> None:
        super().showEvent(e)
        self._move_indicator(animate=False)

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        self._move_indicator(animate=False)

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


class SearchResults(QListWidget):
    """Arama sonuçları: kenar çubuğunun altında açılan küçük liste. Seçilen giriş sayfayı ve sekmeyi açar."""
    chosen = Signal(object)

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.itemClicked.connect(lambda item: self.chosen.emit(item.data(Qt.ItemDataRole.UserRole)))
        self.hide()

    def style(self) -> None:
        t = tokens()
        self.setStyleSheet(f"QListWidget {{ background: {t['raised']}; border: 1px solid {t['line_strong']}; border-radius: 10px; padding: 4px; outline: 0; }}"
                           f"QListWidget::item {{ padding: 6px 8px; border-radius: 6px; color: {t['ink']}; }}"
                           f"QListWidget::item:selected {{ background: {t['sel']}; color: {t['ink']}; }}")

    def show_results(self, entries: list, anchor: QWidget) -> None:
        self.clear()
        if not entries:
            item = QListWidgetItem("Sonuç yok. Başka bir sözcük dene.")
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.addItem(item)
        for e in entries:
            item = QListWidgetItem(f"{e.title}\n{e.where}")
            item.setData(Qt.ItemDataRole.UserRole, e)
            self.addItem(item)
        self.style()
        self.setCurrentRow(0 if entries else -1)
        spot = anchor.mapTo(self.parentWidget(), anchor.rect().bottomLeft())
        self.setGeometry(spot.x(), spot.y() + 4, 292, min(8, max(1, self.count())) * 46 + 12)
        self.raise_()
        self.show()

    def move_selection(self, delta: int) -> None:
        if self.count():
            self.setCurrentRow(max(0, min(self.count() - 1, self.currentRow() + delta)))

    def current_entry(self):
        item = self.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None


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
        self.sidebar.motion_fn = lambda: ctx.settings.get("ui")
        self._fade: QVariantAnimation | None = None
        self._fade_page: QWidget | None = None
        self.sidebar.selected.connect(self.show_page)
        self.results = SearchResults(self.content)
        self.results.chosen.connect(self._open_entry)
        self.sidebar.search.textChanged.connect(self._search_changed)
        self.sidebar.search.installEventFilter(self)
        self._shortcut = QShortcut(QKeySequence("Ctrl+K"), self)             # yalnızca pencere açıkken; genel kısayol değildir
        self._shortcut.activated.connect(self.focus_search)
        self.show_page("overview")

    # -- arama (Ctrl+K) ----------------------------------------------------------------------
    def focus_search(self) -> None:
        self.sidebar.search.setFocus()
        self.sidebar.search.selectAll()

    def _search_changed(self, text: str) -> None:
        if not text.strip():
            self.results.hide()
            return
        self.results.show_results(navmap.search(text), self.sidebar.search)

    def _open_entry(self, entry) -> None:
        if entry is None:
            return
        self.results.hide()
        self.sidebar.search.blockSignals(True)
        self.sidebar.search.clear()
        self.sidebar.search.blockSignals(False)
        self.show_page(entry.page, entry.tab)

    def eventFilter(self, obj, event) -> bool:
        if obj is self.sidebar.search and event.type() == QEvent.Type.KeyPress and self.results.isVisible():
            key = event.key()
            if key == Qt.Key.Key_Down:
                self.results.move_selection(1)
                return True
            if key == Qt.Key.Key_Up:
                self.results.move_selection(-1)
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._open_entry(self.results.current_entry())
                return True
            if key == Qt.Key.Key_Escape:
                self.results.hide()
                self.sidebar.search.clear()
                return True
        return super().eventFilter(obj, event)

    def show_page(self, key: str, tab: str | None = None) -> None:
        previous = getattr(self, "current", None)
        self.current = key
        self.stack.setCurrentWidget(self.pages[key])
        self.sidebar.select(SUB_PAGES.get(key, key))
        page = self.pages[key]
        if previous is not None and previous != key:
            self._fade_in(page)
        if tab and hasattr(page, "open_tab"):
            page.open_tab(tab)
        if hasattr(page, "refresh"):
            page.refresh(True)

    def _fade_in(self, page: QWidget) -> None:
        """Sayfa geçişi: yeni sayfa kısa süre solarak görünür (Tam 180 ms, Sakin 90 ms, Kapalı anlık). Hareket motorunun eğrisi kullanılır."""
        ms = motion.duration_ms(180, self.ctx.settings.get("ui"))
        if ms <= 0 or not self.isVisible():
            return
        if self._fade is not None:
            self._fade.stop()
            if self._fade_page is not None:
                self._fade_page.setGraphicsEffect(None)    # yarıda kesilen geçişin efekti takılı kalmasın
        self._fade_page = page
        effect = QGraphicsOpacityEffect(page)
        page.setGraphicsEffect(effect)
        anim = QVariantAnimation(self)
        anim.setDuration(ms)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.valueChanged.connect(lambda v: effect.setOpacity(motion.ease_out_cubic(float(v))))

        def done() -> None:
            page.setGraphicsEffect(None)           # efekt yalnızca geçiş sırasında durur (boşta maliyeti sıfır)
        anim.finished.connect(done)
        self._fade = anim
        anim.start()

    def refresh_current(self, force: bool = False) -> None:
        page = self.pages.get(getattr(self, "current", "overview"))
        if page is not None and hasattr(page, "refresh") and self.isVisible():
            page.refresh(force)

    def set_unread(self, n: int) -> None:
        self.sidebar.set_badge("notifications", n)

    def set_status(self, text: str) -> None:
        self.sidebar.status.setText(text)
