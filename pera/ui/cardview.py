"""Haftalık kartın çizimi (T10.4): `core/cardstats.Card` → QImage. Yerelde kaydedilir ya da panoya kopyalanır; ağ yok.

Kart her zaman koyu ve sabit renklidir (paylaşılan görsel temadan bağımsız okunur). Yalnızca sayılar ve süreler çizilir.
"""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen

W, H = 1080, 640
_BG, _INK, _MUTED, _PEAR, _LEAF = "#101B1D", "#E6EBE2", "#8FA19B", "#E3DE9B", "#82C197"
_ENERGY = {1: "#566A68", 2: "#7E8F86", 3: "#A9B58A", 4: "#82C197", 5: "#E3DE9B"}


def render(card) -> QImage:
    img = QImage(W, H, QImage.Format.Format_ARGB32)
    img.fill(QColor(_BG))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)

    def font(px, bold=False):
        f = QFont("Segoe UI", 1)
        f.setPixelSize(px)
        f.setBold(bold)
        return f

    p.setPen(QColor(_PEAR)); p.setFont(font(40, True))
    p.drawText(QRectF(56, 40, W - 112, 56), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, card.title)
    p.setPen(QColor(_MUTED)); p.setFont(font(20))
    p.drawText(QRectF(56, 94, W - 112, 30), Qt.AlignmentFlag.AlignLeft, "Haftalık özet · yalnızca sayılar, bu bilgisayarda hazırlandı")

    y = 150
    for name, value in card.rows:
        p.setPen(QColor(_MUTED)); p.setFont(font(26))
        p.drawText(QRectF(56, y, 400, 40), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name)
        p.setPen(QColor(_INK)); p.setFont(font(30, True))
        p.drawText(QRectF(430, y, 300, 40), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, value)
        y += 54

    # sağ: yedi günün odak çubukları, altında enerji noktaları
    left, right, base = 780, W - 56, 400
    peak = max(list(card.focus_days) + [1])
    slot = (right - left) / 7
    for i, minutes in enumerate(card.focus_days):
        h = 0 if not minutes else max(6, int(200 * minutes / peak))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(_LEAF if minutes else "#233438"))
        p.drawRoundedRect(QRectF(left + i * slot + 6, base - (h or 6), slot - 12, h or 6), 4, 4)
        e = card.energy[i] if i < len(card.energy) else 0
        p.setBrush(QColor(_ENERGY.get(e, "#233438")))
        p.drawEllipse(QRectF(left + i * slot + slot / 2 - 10, base + 20, 20, 20))
    p.setPen(QColor(_MUTED)); p.setFont(font(18))
    p.drawText(QRectF(right - 520, base + 52, 520, 26), Qt.AlignmentFlag.AlignRight, "Çubuk: günlük odak · Nokta: enerji (işaretlediysen)")
    p.setPen(QPen(QColor("#233438"), 2))
    p.drawLine(56, H - 70, W - 56, H - 70)
    p.setPen(QColor(_MUTED)); p.setFont(font(18))
    p.drawText(QRectF(56, H - 62, W - 112, 30), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
               "Pera · puan, seri ve karşılaştırma yok; yalnızca geçen haftanın kaydı.")
    p.end()
    return img
