"""Geçmiş sayfasının "Gün dokusu ve raporlar" sekmesi (karışım sınıfı): gün dokusu takvimi (T10.6), etki raporu (T10.5),
oyun süreleri (T10.3), haftalık kart (T10.4). Mantık `core/tiles.py`, `effects.py`, `gamestats.py`, `cardstats.py`, `history_views.py`'dedir."""
from __future__ import annotations

import datetime as dt

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QFileDialog, QLineEdit, QSizePolicy, QToolTip, QWidget

from ...core import gamestats, history_views, tiles
from ...core.clock import fmt_duration
from ..cardview import render
from ..theme import tokens
from ..widgets import Section, button, hbox, label, vbox

_ENERGY_COLORS = {1: "#566A68", 2: "#7E8F86", 3: "#A9B58A", 4: "#82C197", 5: "#E3DE9B"}
_HARD = "#8E7CC3"
_DAY_HEAD = ("Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz")


class TileGrid(QWidget):
    """Aylık gün dokusu: her gün bir hücre. Boş/gelecek günler soluk; seri ya da eksik vurgusu yok."""
    CELL, GAP, TOP = 34, 6, 22

    def __init__(self):
        super().__init__()
        self.weeks: list[list[tiles.Cell]] = []
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def set_weeks(self, weeks) -> None:
        self.weeks = weeks
        n = max(1, len(weeks))
        self.setFixedSize(7 * (self.CELL + self.GAP), self.TOP + n * (self.CELL + self.GAP))
        self.update()

    def _rect(self, r: int, c: int) -> QRectF:
        return QRectF(c * (self.CELL + self.GAP), self.TOP + r * (self.CELL + self.GAP), self.CELL, self.CELL)

    def color_of(self, cell: tiles.Cell) -> QColor | None:
        t = tokens()
        if cell.kind == "pad":
            return None
        if cell.kind == "energy":
            return QColor(_ENERGY_COLORS[cell.energy])
        if cell.kind == "hard":
            return QColor(_HARD)
        c = QColor(t["line_strong"] if cell.kind == "empty" else t["line"])
        c.setAlpha(150 if cell.kind == "empty" else 70)
        return c

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = tokens()
        p.setPen(QColor(t["muted"]))
        for i, name in enumerate(_DAY_HEAD):
            p.drawText(QRectF(i * (self.CELL + self.GAP), 0, self.CELL, self.TOP - 4), Qt.AlignmentFlag.AlignCenter, name)
        for r, week in enumerate(self.weeks):
            for c, cell in enumerate(week):
                color = self.color_of(cell)
                if color is None:
                    continue
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(color)
                rect = self._rect(r, c)
                p.drawRoundedRect(rect, 6, 6)
                if cell.kind == "hard" or (cell.kind == "energy" and cell.day.isoformat() in getattr(self, "hard_days", ())):
                    p.setPen(QPen(QColor(_HARD), 2))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 6, 6)
                p.setPen(QColor("#10201A" if cell.kind == "energy" else t["muted"]))
                p.drawText(rect, Qt.AlignmentFlag.AlignCenter, str(cell.day.day))

    def mouseMoveEvent(self, e) -> None:
        pos = e.position()
        for r, week in enumerate(self.weeks):
            for c, cell in enumerate(week):
                if cell.kind != "pad" and self._rect(r, c).contains(pos):
                    QToolTip.showText(e.globalPosition().toPoint(), cell.tip, self)
                    return
        QToolTip.hideText()


class HistoryExtras:
    def _build_texture(self, ctx) -> None:
        self.tile_month = (ctx.now().year, ctx.now().month)
        sec = Section("Gün dokusu", "Her gün bir hücre; rengi Plan sayfasında işaretlediğin enerji (açık gri → sarı) ya da zor gün (mor). "
                                    "İşaretsiz gün eksik değildir, yalnızca boştur.")
        self.tile_title = label("", "h2")
        self.tile_grid = TileGrid()
        sec.add(hbox(button("‹", "ghost", lambda: self._tile_shift(-1)), self.tile_title, button("›", "ghost", lambda: self._tile_shift(1)), None, spacing=8))
        sec.add(self.tile_grid)
        self.tile_summary = label("", "small", wrap=True)
        sec.add(self.tile_summary)
        self.add(sec)

    def _tile_shift(self, delta: int) -> None:
        self.tile_month = tiles.shift_month(*self.tile_month, delta)
        self._tile_render()

    def _tile_render(self) -> None:
        y, m = self.tile_month
        now = self.ctx.now()
        energy, hard = history_views.energy_maps(self.ctx.store, y, m)
        weeks = tiles.month_grid(y, m, now.date(), energy, hard)
        self.tile_grid.hard_days = hard
        self.tile_grid.set_weeks(weeks)
        months = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")
        self.tile_title.setText(f"{months[m - 1]} {y}")
        self.tile_summary.setText(tiles.month_summary(weeks))

    def _build_effects(self, ctx) -> None:
        sec = Section("Etki raporu", "Odak, uyku ve telefon süren arasındaki birliktelikler. Neden-sonuç iddiası yok; her karşılaştırma için her grupta en az 3 gün gerekir.")
        self.effects_text = label("", "", wrap=True)
        sec.add(self.effects_text)
        self.add(sec)

    def _build_games(self, ctx) -> None:
        sec = Section("Oyun süreleri", "Oyunları sen seçersin (örn. cs2.exe). Pera yalnızca zaten toplanan uygulama adına bakar; pencere başlığı ya da içerik okunmaz. "
                                       "Kullanım takibi açık olmalı.")
        self.games_rows = vbox(spacing=4)
        sec.add(self.games_rows)
        self.game_entry = QLineEdit()
        self.game_entry.setPlaceholderText("Uygulama adı (örn. valorant.exe)")
        self.game_entry.setMaxLength(80)
        self.game_entry.returnPressed.connect(self._game_add)
        sec.add(hbox(self.game_entry, button("Ekle", "", self._game_add), spacing=8))
        self.games_line = label("", "small", wrap=True)
        sec.add(self.games_line)
        self.add(sec)

    def _game_add(self) -> None:
        names = list(self.ctx.settings.get("games", "apps"))
        names.append(self.game_entry.text())
        self.ctx.controller.set_setting("games", "apps", gamestats.clean_list(names))
        self.game_entry.clear()
        self._games_render()

    def _game_remove(self, name: str) -> None:
        self.ctx.controller.set_setting("games", "apps", [n for n in self.ctx.settings.get("games", "apps") if n != name])
        self._games_render()

    def _games_render(self) -> None:
        from .common import clear_layout
        clear_layout(self.games_rows)
        apps = list(self.ctx.settings.get("games", "apps"))
        for name in apps:
            row = hbox(label(name), None, spacing=8)
            rm = button("Kaldır", "ghost")
            rm.clicked.connect(lambda _c=False, n=name: self._game_remove(n))
            row.addWidget(rm)
            self.games_rows.addLayout(row)
        now = self.ctx.now()
        if not apps:
            self.games_line.setText("Henüz oyun seçmedin.")
        elif not self.ctx.settings.get("tracking", "enabled"):
            self.games_line.setText("Kullanım takibi kapalı; süre toplanmıyor.")
        else:
            rows = history_views.game_totals(self.ctx.brain, now, 7)
            lines = [f"{name}: {fmt_duration(s)}" for name, s in rows]
            lines.append(gamestats.line(rows, 7, fmt_duration))
            self.games_line.setText("Son 7 gün\n" + "\n".join(lines))

    def _build_card(self, ctx) -> None:
        sec = Section("Haftalık kart", "Son 7 günün özetini küçük bir görsel olarak kaydet ya da kopyala. Yalnızca sayılar ve süreler vardır; uygulama, görev, sınav adı yok. "
                                       "Hiçbir yere kendiliğinden gönderilmez.")
        self.card_note = label("", "small", wrap=True)
        sec.add(hbox(button("Kartı kaydet (PNG)", "", self._card_save), button("Panoya kopyala", "ghost", self._card_copy), None, spacing=8))
        sec.add(self.card_note)
        self.add(sec)

    def _card_image(self):
        return render(history_views.week_card(self.ctx.brain, self.ctx.now()))

    def _card_save(self) -> None:
        name = f"Pera_hafta_{self.ctx.now():%Y%m%d}.png"
        path, _ = QFileDialog.getSaveFileName(self, "Kartı kaydet", name, "PNG görseli (*.png)")
        if path:
            ok = self._card_image().save(path, "PNG")
            self.card_note.setText("Kart kaydedildi." if ok else "Kart kaydedilemedi; başka bir klasör dene.")

    def _card_copy(self) -> None:
        QGuiApplication.clipboard().setImage(self._card_image())
        self.card_note.setText("Kart panoya kopyalandı.")

    def _extras_refresh(self) -> None:
        self._tile_render()
        self.effects_text.setText("\n\n".join(history_views.effect_lines(self.ctx.brain, self.ctx.now())))
        self._games_render()
