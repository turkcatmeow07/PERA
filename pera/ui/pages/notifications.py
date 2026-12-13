"""Bildirimler: Pera'nın gönderdiği bildirimlerin okunmuş/okunmamış durumuyla gelen kutusu."""
from __future__ import annotations

import datetime as dt

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QVBoxLayout

from ...core.clock import from_epoch
from ..widgets import Section, button, hbox, label
from .common import Page, page_header

_KIND = {"pre": "Gece", "due": "Gece", "late": "Gece", "nag": "Gece", "deadline": "Gece", "smart_break": "Mola",
         "eye": "Göz", "water": "Su", "walk": "Yürüyüş", "awareness": "Farkındalık", "focus_done": "Odak",
         "break_done": "Mola", "night_report": "Gece raporu", "screen": "Ekran bütçesi"}


class _Row(QFrame):
    def __init__(self, row: dict, on_click):
        super().__init__()
        self.row, self.on_click = row, on_click
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 6, 0, 6)
        lay.setSpacing(2)
        unread = row["read_ts"] is None
        when = from_epoch(row["ts"])
        stamp = f"{when:%d.%m %H:%M} · {_KIND.get(row['kind'], 'Pera')}"
        lay.addWidget(label(stamp, "small"))
        lay.addWidget(label(("● " if unread else "") + row["title"], "dusk" if unread else "muted", wrap=True))
        lay.addWidget(label(row["body"], "muted", wrap=True))

    def mousePressEvent(self, e) -> None:
        self.on_click(self.row)


class NotificationsPage(Page):
    title = "Bildirimler"

    def __init__(self, ctx):
        super().__init__(ctx)
        self._sig = None
        self.add(page_header("Bildirimler", "Pera'nın sana gönderdiği tüm kartların kaydı. Okunmayanlar vurgulanır."))
        head = Section("Gelen kutusu", "Pera'nın gönderdiği bildirimler burada durur. Okunmamışlar vurgulanır; "
                                       "karta dokunmak ya da düğmeye basmak okundu sayar. Windows bildirimleri de burada görünür.")
        self.summary = label("", "dusk", wrap=True)
        head.add(self.summary)
        head.add(hbox(button("Tümünü okundu say", "", lambda: self._mark_all()),
                      button("Temizle", "", lambda: self._clear()), None, spacing=8))
        self.add(head)
        self.list_section = Section("Son bildirimler")
        self.list_lay = QVBoxLayout()
        self.list_lay.setSpacing(4)
        self.list_section.add(self.list_lay)
        self.empty = label("Henüz bildirim yok.", "muted")
        self.list_section.add(self.empty)
        self.add(self.list_section)
        self.finish()

    def _mark_all(self) -> None:
        self.ctx.controller.mark_notifications_read(None)
        self.refresh(True)

    def _clear(self) -> None:
        if self.ctx.controller.confirm("Bildirimleri temizle", "Gelen kutusundaki tüm bildirimler silinsin mi?", "Temizle", True):
            self.ctx.controller.clear_notifications()
            self.refresh(True)

    def _open(self, row: dict) -> None:
        if row["read_ts"] is None:
            self.ctx.controller.mark_notifications_read([row["id"]])
            self.refresh(True)

    def refresh(self, force: bool = False) -> None:
        store = self.ctx.store
        rows = store.notif_list(100)
        unread = store.notif_unread_count()
        sig = (len(rows), unread, rows[0]["id"] if rows else 0, tuple(r["read_ts"] is None for r in rows))
        if sig == self._sig and not force:
            return
        self._sig = sig
        self.summary.setText(f"{unread} okunmamış bildirim." if unread else "Okunmamış bildirim yok.")
        while self.list_lay.count():
            item = self.list_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.empty.setVisible(not rows)
        for row in rows:
            self.list_lay.addWidget(_Row(row, self._open))
