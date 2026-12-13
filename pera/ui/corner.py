"""Odak Köşesi: ekranın köşesinde, her şeyin üstünde duran küçük odak/mola penceresi (`CornerWindow`).

Pencere kendi sayacını TUTMAZ: kalan süre ve ilerleme `FocusManager`'dan okunur. Gece kilidini, çıkış kapısını, gözcüyü ve deneme
haftasını etkilemez; yalnızca odak/mola durumunu gösterir. Metin girişi yoktur (yakala kutusu Tur 7'dedir).
Geometri ve gösterim kuralları saf mantıktadır: `core/corner.py`, `core/cornerview.py`.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QPoint, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..core import corner as geo
from ..core import cornerview as cv
from ..core import sozler
from ..core.clock import fmt_hhmm, from_epoch, to_epoch
from ..logs import get_logger
from ..paths import resource_path
from . import fonts

log = get_logger("corner")

PAD = 16
RADIUS = 14
TICK_SLOW_MS = 500
TICK_FAST_MS = 66                  # nefes / nabız animasyonu (~15 FPS)
RESTORE_S = 4                      # boşta saydamlık için
SOZ_JSON = "pera/data/sozler.json"


def _color(hex_code: str, alpha: float = 1.0) -> QColor:
    c = QColor(hex_code)
    c.setAlphaF(max(0.0, min(1.0, alpha)))
    return c


class OriginalCard(QWidget):
    """"Orijinali gör": widget'ın üstünde açılan ayrı küçük pencere (Korece/Japonca/Çince, romanizasyon, okunuş, not)."""
    closed = Signal()

    def __init__(self):
        flags = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                 | Qt.WindowType.WindowDoesNotAcceptFocus)
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedWidth(340)
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 14, 18, 14)
        root.setSpacing(5)
        self.lang = QLabel()
        self.lang.setFont(fonts.sans_font(10))
        self.lang.setStyleSheet(f"color:{cv.DIM};letter-spacing:1px;")
        self.text = QLabel()
        self.text.setFont(fonts.cjk_font(22))
        self.text.setWordWrap(True)
        self.text.setStyleSheet(f"color:{cv.TEXT};")
        self.roman = QLabel()
        self.roman.setFont(fonts.serif_font(12))
        self.roman.setWordWrap(True)
        self.roman.setStyleSheet(f"color:{cv.TEXT};")
        self.read = QLabel()
        self.read.setFont(fonts.sans_font(11))
        self.read.setWordWrap(True)
        self.read.setStyleSheet(f"color:{cv.DIM};")
        self.note = QLabel()
        self.note.setFont(fonts.serif_font(12, italic=False))
        self.note.setWordWrap(True)
        self.note.setStyleSheet(f"color:{cv.TEXT};")
        for w in (self.lang, self.text, self.roman, self.read, self.note):
            root.addWidget(w)
        row = QHBoxLayout()
        row.addStretch(1)
        self.btn = QPushButton("Kapat")
        self.btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn.setFont(fonts.sans_font(11))
        self.btn.setStyleSheet(f"QPushButton{{color:{cv.GREEN};background:transparent;border:1px solid {cv.DIM};border-radius:8px;padding:3px 12px;}}"
                               f"QPushButton:hover{{border-color:{cv.GREEN};}}")
        self.btn.clicked.connect(self.close)
        row.addWidget(self.btn)
        root.addLayout(row)

    def show_for(self, soz: sozler.Soz) -> None:
        o = soz.orig
        self.lang.setVisible(bool(o))
        self.text.setVisible(bool(o))
        self.roman.setVisible(bool(o))
        self.read.setVisible(bool(o))
        if o:
            self.lang.setText(o.lang.upper())
            self.text.setText(o.text)
            self.roman.setText(o.roman)
            self.read.setText(f"Okunuşu: {o.read}")
        self.note.setVisible(bool(soz.note))
        self.note.setText(soz.note)
        self.adjustSize()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), RADIUS, RADIUS)
        p.fillPath(path, _color(cv.BG, 0.96))
        p.setPen(QPen(_color(cv.DIM, 0.55), 1))
        p.drawPath(path)

    def closeEvent(self, e) -> None:
        super().closeEvent(e)
        self.closed.emit()


class CornerWindow(QWidget):
    """Köşe penceresi. `now_fn() -> datetime` güvenilir saati verir; `context_fn() -> dict` Pear'ın bağlamını (tam ekran vb.)."""
    moved_to = Signal(dict)            # sürükleyip bırakınca {corner, margin_x, margin_y, monitor}
    distract_requested = Signal()      # "Dağıldım" dokunuşu (T11.0a); kaydı Controller yapar

    def __init__(self, brain, settings, store, now_fn: Callable, context_fn: Callable[[], dict] | None = None,
                 night_open_fn: Callable[[], bool] | None = None, rng=None):
        flags = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                 | Qt.WindowType.WindowDoesNotAcceptFocus)
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.brain, self.settings, self.store = brain, settings, store
        self.now_fn = now_fn
        self.context_fn = context_fn or (lambda: {})
        self.night_open_fn = night_open_fn or (lambda: False)
        fonts.load_fonts()
        self.view: cv.View = cv.hidden_view()
        self._queue = self._build_queue(rng)                       # mola: dinlenme + çalışma sözleri
        self._focus_queue = self._build_queue(rng, pools=("work",))  # odak: yalnızca çalışma sözleri (K-22)
        self.soz: sozler.Soz | None = None
        self._soz_ts: int | None = None
        self._session_key: tuple | None = None
        self._break_started = time.monotonic()
        self._last_input = time.monotonic()
        self._hover = False
        self._drag: QPoint | None = None
        self._pressed_hit: tuple | None = None
        self._drag_moved = False
        self._hits: list[tuple[QRect, str, object]] = []
        self._purpose_cache: tuple[int | None, str] = (None, "")
        self._flash: tuple[str, float] | None = None              # kısa geri bildirim: ("Not aldım", bitiş anı)
        self._parked: list[dict] = []
        self._card = OriginalCard()
        self._card.closed.connect(self._card_closed)
        self._timer = QTimer(self)
        self._timer.setInterval(TICK_SLOW_MS)
        self._timer.timeout.connect(self.refresh)
        self._rect_sig: tuple | None = None
        self._connected_screens = False

    # ---- yaşam döngüsü ----------------------------------------------------------------------------
    def start(self) -> None:
        self._connect_screens()
        self._timer.start()
        self.refresh()

    def stop(self) -> None:
        self._timer.stop()
        self._card.close()
        self.hide()

    def apply_settings(self) -> None:
        self._rect_sig = None
        self.refresh()

    # ---- veri ---------------------------------------------------------------------------------------
    def _build_queue(self, rng, pools=("rest", "work")) -> sozler.SozQueue:
        try:
            return sozler.SozQueue(sozler.load(resource_path(SOZ_JSON), pools), rng)
        except Exception:
            log.exception("sözler yüklenemedi; söz gösterilmeyecek")
            return sozler.SozQueue([], rng)

    def _cfg(self) -> dict:
        return self.settings.get("corner")

    def stage_anchor(self) -> tuple[tuple[int, int, int, int], str] | None:
        """Pear'ın masa sahnesi için pencere dikdörtgeni (fiziksel px) ve köşe; pencere görünmüyorsa None."""
        if not self.isVisible():
            return None
        g, dpr = self.frameGeometry(), self.devicePixelRatioF()
        return (int(g.left() * dpr), int(g.top() * dpr), int((g.right() + 1) * dpr), int((g.bottom() + 1) * dpr)), str(self._cfg()["corner"])

    def reset_purpose(self) -> None:
        """Tek odak dışarıdan değişti (yakala kutusu): önbelleği düşür, bir sonraki çizimde yeniden oku."""
        self._purpose_cache = (None, "")
        self.update()

    def flash(self, text: str, seconds: float = 2.5) -> None:
        self._flash = (text, time.monotonic() + seconds)
        self.update()

    def toast_rect(self, size: tuple[int, int], reserve: tuple[int, int, int, int] | None = None) -> tuple[int, int] | None:
        """Bildirim kartının sol-üst konumu (T11.1): pencerenin ekran ortasına bakan yanı; Pear dikdörtgeni (`reserve`) boş bırakılır.
        Pencere görünmüyorsa None (kart eski sağ alt konumunda açılır)."""
        if not self.isVisible():
            return None
        g = self.frameGeometry()
        wr = (g.x(), g.y(), g.x() + g.width(), g.y() + g.height())
        area = geo.choose_area(self.areas(), hint_point=(g.center().x(), g.center().y())).rect
        rect = geo.toast_stack(wr, [size], area, str(self._cfg()["corner"]), reserve=reserve)[0]
        return None if rect is None else (rect[0], rect[1])

    def _reduce(self) -> bool:
        return bool(self.settings.get("ui", "reduce_motion"))

    def _purpose(self) -> str:
        """Tek odak (oturum amacı); yalnızca odakta ve süre/oturum değişince sorgulanır."""
        sid = self.brain.focus.state.session_id
        if sid != self._purpose_cache[0]:
            text = ""
            try:
                row = self.store.focus_running()
                if row and row.get("id") == sid:
                    text = str(row.get("purpose") or "")
            except Exception:
                log.exception("odak amacı okunamadı")
            self._purpose_cache = (sid, text)
        return self._purpose_cache[1]

    def current_view(self) -> cv.View:
        now_ts = to_epoch(self.now_fn())
        fm = self.brain.focus
        ctx = {}
        try:
            ctx = self.context_fn() or {}
        except Exception:
            log.exception("bağlam okunamadı")
        clock = fm.clock(now_ts)
        fcfg = self.brain.settings.get("focus")
        warn = tuple(level for level, name in ((300, "move_warn_5"), (60, "move_warn_1")) if fcfg.get(name, True))
        end_text = ""
        if clock is not None and not clock.in_move:
            end_text = "Bitiş " + fmt_hhmm(from_epoch(now_ts + clock.focus_end_in_s))
        return cv.compute_view(
            kind=fm.state.kind if fm.running else "idle", remaining_s=fm.remaining(now_ts), progress=fm.progress(now_ts),
            last_done=fm.last_done, now_ts=now_ts, cfg=self._cfg(),
            fullscreen=bool(ctx.get("fullscreen") or ctx.get("quiet")), night_card_open=bool(self.night_open_fn()),
            clock=clock, warn_levels=warn, end_text=end_text)

    # ---- ana adım -----------------------------------------------------------------------------------
    def refresh(self) -> None:
        try:
            self._step()
        except Exception:
            log.exception("köşe penceresi adımı başarısız")

    def _step(self) -> None:
        view = self.current_view()
        now_ts = to_epoch(self.now_fn())
        cfg = self._cfg()
        if not view.visible:
            if self.isVisible():
                self._card.close()
                self.hide()
            self.view = view
            return
        self._update_break_content(view, now_ts, cfg)
        self.view = view
        self._parked = self.store.parked_list(limit=cfg["show_parked"]) if view.phase == "break" and cfg["show_parked"] > 0 else []
        self._apply_geometry(view)
        self._apply_opacity(cfg)
        fast = ((view.phase == "break" and cfg["breath"]) or view.pulse or view.sub_alert == 2) and not self._reduce()
        interval = TICK_FAST_MS if fast else TICK_SLOW_MS
        if self._timer.interval() != interval:
            self._timer.setInterval(interval)
        if not self.isVisible():
            self.show()
        self.update()

    def _update_break_content(self, view: cv.View, now_ts: int, cfg: dict) -> None:
        """Söz: molada (120 sn'de bir) ve odakta (300 sn'de bir, tek satır alanı; K-22). Yeni oturumda hemen; kart açıkken bekler."""
        phase = view.phase
        wanted = (phase == "break" and cfg["quotes"]) or (phase == "focus" and view.focus_quote)
        if not wanted:
            if phase not in ("break", "focus"):
                self._session_key = None
            return
        key = (phase, self.brain.focus.state.session_id, self.brain.focus.state.start_ts)
        if key != self._session_key:
            self._session_key = key
            self._break_started = time.monotonic()
            self._soz_ts = None
            self._card.close()
        interval = cv.quote_interval(phase, self._reduce())
        due = (self._soz_ts is None) if interval is None else sozler.refresh_due(self._soz_ts, now_ts, interval, self._card.isVisible())
        if due:
            self.soz = (self._focus_queue if phase == "focus" else self._queue).next()
            self._soz_ts = now_ts

    def _card_closed(self) -> None:
        self.update()

    # ---- konum ----------------------------------------------------------------------------------
    def areas(self) -> list[geo.Area]:
        screens = QGuiApplication.screens()
        primary = QGuiApplication.primaryScreen()
        out = []
        for s in screens:
            g = s.availableGeometry()
            out.append(geo.Area(self._screen_key(s), (g.x(), g.y(), g.x() + g.width(), g.y() + g.height()), s is primary))
        return out

    @staticmethod
    def _screen_key(screen) -> str:
        return f"{screen.name()}|{screen.serialNumber() or ''}"

    def _connect_screens(self) -> None:
        if self._connected_screens:
            return
        self._connected_screens = True
        app = QGuiApplication.instance()
        app.screenAdded.connect(self._screens_changed)
        app.screenRemoved.connect(self._screens_changed)
        app.primaryScreenChanged.connect(self._screens_changed)
        for s in QGuiApplication.screens():
            self._watch(s)

    def _watch(self, screen) -> None:
        for sig in (screen.availableGeometryChanged, screen.geometryChanged, screen.logicalDotsPerInchChanged):
            sig.connect(self._screens_changed)

    def _screens_changed(self, *_a) -> None:
        for s in QGuiApplication.screens():
            try:
                self._watch(s)
            except Exception:
                pass
        self._rect_sig = None                          # çözünürlük/monitör/ölçek/görev çubuğu değişti: konumu yeniden üret
        QTimer.singleShot(250, self.refresh)

    def _focus_quote_fit(self, width: int) -> tuple[str, int]:
        """Odak sözü: (en çok 2 satıra sığan metin, satır sayısı). Uzun söz sonu '…' ile kesilir; söz yoksa ("", 0)."""
        if not (self.view.focus_quote and self.soz is not None):
            return "", 0
        fm = QFontMetrics(fonts.serif_font(11))
        box = QRect(0, 0, width - 2 * PAD, 400)
        limit = cv.FOCUS_QUOTE_MAX_LINES * fm.lineSpacing() + 2

        def height(text: str) -> int:
            return fm.boundingRect(box, int(Qt.TextFlag.TextWordWrap), text).height()
        text = self.soz.text
        if height(text) > limit:
            cut = text
            while len(cut) > 8 and height(cut + "…") > limit:
                cut = cut[:-1]
            text = cut.rstrip(" ,;:.-") + "…"
        lines = max(1, min(cv.FOCUS_QUOTE_MAX_LINES, round(height(text) / max(1, fm.lineSpacing()))))
        return text, lines

    def _content_height(self, view: cv.View) -> int:
        if view.layout == "break":
            return self._break_layout(view.size[0])["height"]
        if view.layout == "normal" and view.phase == "focus":
            return cv.normal_height(bool(self._purpose()), self._focus_quote_fit(view.size[0])[1], bool(view.sub_text))
        return view.size[1]

    def _apply_geometry(self, view: cv.View) -> None:
        width = view.size[0]
        height = self._content_height(view)
        cfg = self._cfg()
        areas = self.areas()
        sig = (width, height, cfg["corner"], cfg["margin_x"], cfg["margin_y"], cfg["monitor"], tuple((a.key, a.rect) for a in areas))
        if sig == self._rect_sig and self._drag is None:
            return
        self._rect_sig = sig
        if self._drag is not None:
            return
        rect = geo.resolve_rect(cfg, areas, (width, height))
        self.setFixedSize(rect[2] - rect[0], rect[3] - rect[1])
        self.move(rect[0], rect[1])

    # ---- saydamlık --------------------------------------------------------------------------------------
    def _apply_opacity(self, cfg: dict) -> None:
        idle = 0.0 if self._hover or self._drag is not None else time.monotonic() - self._last_input
        target = cv.idle_opacity(idle, cfg["fade_idle"], self._reduce())
        if abs(self.windowOpacity() - target) > 0.01:
            self.setWindowOpacity(target)               # hareketi azaltta da anlık (geçiş animasyonu yok)

    def enterEvent(self, e) -> None:
        self._hover = True
        self._last_input = time.monotonic()
        self._apply_opacity(self._cfg())
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:
        self._hover = False
        self._last_input = time.monotonic()
        super().leaveEvent(e)

    # ---- fare: sürükle-yapış, satır sil, orijinali gör -------------------------------------------------
    def _hit(self, pos: QPoint):
        for rect, kind, payload in self._hits:
            if rect.contains(pos):
                return kind, payload
        return None, None

    def mousePressEvent(self, e) -> None:
        self._last_input = time.monotonic()
        if e.button() != Qt.MouseButton.LeftButton:
            return
        kind, _p = self._hit(e.position().toPoint())
        if kind:
            self._pressed_hit = (kind, _p)
            return
        self._pressed_hit = None
        self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
        self._drag_moved = False

    def mouseMoveEvent(self, e) -> None:
        self._last_input = time.monotonic()
        if self._drag is not None and e.buttons() & Qt.MouseButton.LeftButton:
            self._drag_moved = True
            self.move(e.globalPosition().toPoint() - self._drag)
            return
        kind, _p = self._hit(e.position().toPoint())
        self.setCursor(Qt.CursorShape.PointingHandCursor if kind else Qt.CursorShape.ArrowCursor)

    def mouseReleaseEvent(self, e) -> None:
        self._last_input = time.monotonic()
        if e.button() != Qt.MouseButton.LeftButton:
            return
        if self._drag is not None:
            self._drag = None
            if self._drag_moved:
                self._drop()
            return
        pressed = self._pressed_hit
        self._pressed_hit = None
        kind, payload = self._hit(e.position().toPoint())
        if pressed and kind == pressed[0] and payload == pressed[1]:
            self._activate(kind, payload)

    def _drop(self) -> None:
        """Bırakılan konumdan en yakın köşe seçilir, mesafe yeniden hesaplanır, pencere o köşeye yapışır."""
        g = self.frameGeometry()
        rect = (g.x(), g.y(), g.x() + g.width(), g.y() + g.height())
        drop = geo.snap_drop(self.areas(), rect)
        self.moved_to.emit(drop)
        self._rect_sig = None
        self.refresh()

    def _activate(self, kind: str, payload) -> None:
        if kind == "park":
            self.store.parked_delete(int(payload))                    # tıkla-sil
            self.refresh()
        elif kind == "orig" and self.soz is not None:
            self._open_card()
        elif kind == "distract":
            self.distract_requested.emit()

    def _open_card(self) -> None:
        if self._card.isVisible():
            self._card.close()
            return
        self._card.show_for(self.soz)
        g = self.frameGeometry()
        area = geo.choose_area(self.areas(), hint_point=(g.center().x(), g.center().y())).rect
        x = g.right() + 1 - self._card.width() if self._cfg()["corner"] in ("br", "tr") else g.x()
        y = g.y() - self._card.height() - 8
        if y < area[1]:
            y = g.bottom() + 9
        x = max(area[0], min(x, area[2] - self._card.width()))
        y = max(area[1], min(y, area[3] - self._card.height()))
        self._card.move(x, y)
        self._card.show()
        self.update()

    # ---- çizim ------------------------------------------------------------------------------------------
    def _break_layout(self, width: int) -> dict:
        """Mola yerleşimi: nefes dairesi + söz + 'aklıma takılanlar'. Yükseklik içeriğe göre hesaplanır."""
        cfg = self._cfg()
        inner = width - 2 * PAD
        circle = 56 if cfg["breath"] else 0
        text_left = PAD + (circle + 14 if circle else 0)
        text_w = width - PAD - text_left
        quote_h = author_h = 0
        if cfg["quotes"] and self.soz is not None:
            qfm = QFontMetrics(fonts.serif_font(12))
            quote_h = qfm.boundingRect(QRect(0, 0, text_w, 400), int(Qt.TextFlag.TextWordWrap), self.soz.text).height()
            quote_h = min(quote_h, qfm.lineSpacing() * 5)
            author_h = 16 if self.soz.author else 0
        has_btn = bool(cfg["quotes"] and self.soz is not None and (self.soz.orig or self.soz.note))
        block = max(circle, quote_h + author_h + (22 if has_btn else 0))
        y = 44
        content_bottom = y + block
        parked_h = 0
        if self._parked:
            parked_h = 14 + 16 + 17 * len(self._parked)
        height = content_bottom + 10 + parked_h + 26
        return {"inner": inner, "circle": circle, "text_left": text_left, "text_w": text_w, "quote_h": quote_h, "author_h": author_h,
                "has_btn": has_btn, "block_top": y, "block": block, "parked_top": content_bottom + 10,
                "height": max(150 if block else 92, int(height))}

    def paintEvent(self, _e) -> None:
        v = self.view
        if not v.visible:
            return
        self._hits = []
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        w, h = self.width(), self.height()
        path = QPainterPath()
        path.addRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), RADIUS, RADIUS)
        p.fillPath(path, _color(cv.BG, 0.94))
        p.setPen(QPen(_color(v.accent, 0.28), 1))
        p.drawPath(path)
        accent = _color(v.accent, cv.pulse_alpha(time.monotonic(), self._reduce()) if v.pulse else 1.0)
        if v.layout == "mini":
            self._paint_mini(p, v, accent, w, h)
        elif v.layout == "normal":
            self._paint_normal(p, v, accent, w, h)
        else:
            self._paint_break(p, v, accent, w, h)
        self._paint_bar(p, v, accent, w, h)

    def _paint_bar(self, p: QPainter, v: cv.View, accent: QColor, w: int, h: int) -> None:
        if v.phase not in ("focus", "break"):
            return
        thin = 2 if v.layout == "mini" else 3
        left, right = (PAD if v.layout != "mini" else 14), w - (PAD if v.layout != "mini" else 14)
        y = h - (8 if v.layout == "mini" else 12)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(_color(cv.DIM, 0.35))
        p.drawRoundedRect(QRectF(left, y, right - left, thin), thin / 2, thin / 2)
        p.setBrush(accent)
        p.drawRoundedRect(QRectF(left, y, (right - left) * v.progress, thin), thin / 2, thin / 2)
        for mark in v.marks:                     # hareket molası çentikleri (oturum modu)
            x = left + (right - left) * mark
            p.setBrush(_color(cv.GREEN if mark > v.progress else cv.BG, 0.9))
            p.drawRect(QRectF(x - 0.75, y - 2, 1.5, thin + 4))

    def _paint_mini(self, p: QPainter, v: cv.View, accent: QColor, w: int, h: int) -> None:
        if v.show_time:
            p.setFont(fonts.digit_font(26))
            p.setPen(accent)
            p.drawText(QRect(0, 4, w, h - 14), int(Qt.AlignmentFlag.AlignCenter), v.time_text)
        else:
            p.setFont(fonts.sans_font(11))
            p.setPen(_color(cv.DIM))
            p.drawText(QRect(0, 0, w, h - 8), int(Qt.AlignmentFlag.AlignCenter), v.label)

    def _label(self, p: QPainter, v: cv.View, x: int, y: int) -> None:
        p.setFont(fonts.sans_font(10, weight=QFont.Weight.DemiBold))
        p.setPen(_color(v.accent, 0.9))
        p.drawText(QRect(x, y, 140, 16), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), v.label.upper())

    def _paint_distract(self, p: QPainter, v: cv.View, w: int) -> None:
        """"Dağıldım" (T11.0a): odakta, normal boyutta sağ üstte küçük metin düğmesi. Tek dokunuş, kullanıcının beyanı."""
        if v.phase != "focus":
            return
        now = time.monotonic()
        flash = self._flash if self._flash and self._flash[1] > now else None
        text = flash[0] if flash else "Dağıldım"
        rect = QRect(w - PAD - 84, 9, 84, 20)
        p.setFont(fonts.sans_font(10, weight=QFont.Weight.DemiBold))
        p.setPen(_color(cv.TEXT, 0.9) if flash else _color(cv.DIM, 0.95))
        p.drawText(rect, int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), text)
        if not flash:
            self._hits.append((rect, "distract", None))

    def _paint_normal(self, p: QPainter, v: cv.View, accent: QColor, w: int, h: int) -> None:
        self._label(p, v, PAD, 12)
        self._paint_distract(p, v, w)
        if v.phase == "done":
            p.setFont(fonts.digit_font(34))
            p.setPen(accent)
            p.drawText(QRect(PAD, 30, w - 2 * PAD, 50), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), "Tamamlandı")
        elif v.show_time:
            p.setFont(fonts.digit_font(44))
            p.setPen(accent)
            p.drawText(QRect(PAD, 26, w - 2 * PAD, 54), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), v.time_text)
        purpose = self._purpose() if v.phase == "focus" else ""
        sub_top, purpose_top, quote_top = cv.normal_tops(bool(purpose), bool(v.sub_text))
        if v.sub_text and v.phase == "focus":
            self._paint_sub(p, v, PAD, sub_top, w - 2 * PAD)
        if purpose:
            p.setFont(fonts.serif_font(12))
            p.setPen(_color(cv.TEXT, 0.9))
            fm = QFontMetrics(p.font())
            p.drawText(QRect(PAD, purpose_top, w - 2 * PAD, 18), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                       fm.elidedText(purpose, Qt.TextElideMode.ElideRight, w - 2 * PAD))
        quote, lines = self._focus_quote_fit(w) if v.phase == "focus" else ("", 0)
        if quote:                                    # odakta söz (K-22): en çok 2 satır, sakin, tıklanmaz
            p.setFont(fonts.serif_font(11))
            p.setPen(_color(cv.TEXT, 0.7))
            p.drawText(QRect(PAD, quote_top, w - 2 * PAD, lines * cv.FOCUS_QUOTE_LINE_H + 2), int(Qt.TextFlag.TextWordWrap), quote)

    def _paint_sub(self, p: QPainter, v: cv.View, x: int, y: int, width: int, with_end: bool = True) -> None:
        """Oturum modu alt satırı: \"Hareket molasına 24:10\". Son 5 dk yumuşak, son 1 dk belirgin yeşil (hareketi azaltta sabit)."""
        if v.sub_alert == 2:
            color = _color(cv.GREEN, cv.pulse_alpha(time.monotonic(), self._reduce()))
        elif v.sub_alert == 1:
            color = _color(cv.GREEN, 0.85)
        else:
            color = _color(cv.DIM)
        weight = QFont.Weight.DemiBold if v.sub_alert else QFont.Weight.Normal
        p.setFont(fonts.sans_font(10, weight=weight))
        p.setPen(color)
        p.drawText(QRect(x, y, width, 16), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), v.sub_text)
        if with_end and v.end_text:
            p.setFont(fonts.sans_font(10))
            p.setPen(_color(cv.DIM, 0.8))
            p.drawText(QRect(x, y, width, 16), int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), v.end_text)

    def _paint_break(self, p: QPainter, v: cv.View, accent: QColor, w: int, h: int) -> None:
        cfg = self._cfg()
        lay = self._break_layout(w)
        self._label(p, v, PAD, 12)
        if v.sub_text:                               # hareket molası: donmuş odak süresi
            self._paint_sub(p, v, PAD, 27, w // 2 - PAD, with_end=False)
        if v.show_time:
            p.setFont(fonts.digit_font(26))
            p.setPen(accent)
            p.drawText(QRect(w // 2, 6, w // 2 - PAD, 32), int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), v.time_text)
        top = lay["block_top"]
        if lay["circle"]:
            label, scale, opacity = cv.breath_state(time.monotonic() - self._break_started, self._reduce(), cfg["breath_pattern"])
            d = lay["circle"]
            cx, cy = PAD + d / 2, top + d / 2
            r = d / 2 * scale
            p.setPen(QPen(_color(v.accent, opacity), 1.5))
            p.setBrush(_color(v.accent, opacity * 0.18))
            p.drawEllipse(QRectF(cx - r, cy - r, 2 * r, 2 * r))
            p.setFont(fonts.sans_font(9))
            p.setPen(_color(cv.TEXT, 0.75))
            p.drawText(QRect(PAD, int(cy - 8), d, 16), int(Qt.AlignmentFlag.AlignCenter), label)
        y = top
        if cfg["quotes"] and self.soz is not None:
            p.setFont(fonts.serif_font(12))
            p.setPen(_color(cv.TEXT, 0.95))
            p.drawText(QRect(lay["text_left"], y, lay["text_w"], lay["quote_h"] + 2), int(Qt.TextFlag.TextWordWrap), self.soz.text)
            y += lay["quote_h"]
            if lay["author_h"]:
                p.setFont(fonts.sans_font(10))
                p.setPen(_color(cv.DIM))
                p.drawText(QRect(lay["text_left"], y + 2, lay["text_w"], 14), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                           QFontMetrics(p.font()).elidedText("— " + self.soz.author, Qt.TextElideMode.ElideRight, lay["text_w"]))
                y += lay["author_h"]
            if lay["has_btn"]:
                text = "Orijinali gör" if self.soz.orig else "Notu gör"
                rect = QRect(lay["text_left"], y + 4, min(110, lay["text_w"]), 18)
                p.setFont(fonts.sans_font(10, weight=QFont.Weight.DemiBold))
                p.setPen(_color(v.accent, 0.95))
                p.drawText(rect, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), text + (" ▾" if not self._card.isVisible() else " ▴"))
                self._hits.append((rect, "orig", 1))
        if self._parked:
            py = lay["parked_top"]
            p.setPen(QPen(_color(cv.DIM, 0.35), 1))
            p.drawLine(PAD, py, w - PAD, py)
            p.setFont(fonts.sans_font(9, weight=QFont.Weight.DemiBold))
            p.setPen(_color(cv.DIM))
            p.drawText(QRect(PAD, py + 4, w - 2 * PAD, 14), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), "AKLIMA TAKILANLAR · tıkla, sil")
            p.setFont(fonts.sans_font(11))
            fm = QFontMetrics(p.font())
            for i, item in enumerate(self._parked):
                row = QRect(PAD, py + 20 + 17 * i, w - 2 * PAD, 17)
                p.setPen(_color(cv.TEXT, 0.9))
                p.drawText(row, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                           fm.elidedText("· " + item["text"], Qt.TextElideMode.ElideRight, row.width()))
                self._hits.append((row, "park", item["id"]))
