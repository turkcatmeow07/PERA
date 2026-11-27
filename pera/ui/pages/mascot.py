from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QLabel

from .. import icons
from ..theme import tokens
from ..widgets import Section, Toggle, button, hbox, label, setting_row, vbox, wrap
from .common import Page


class MascotPage(Page):
    title = "Pear"

    def __init__(self, ctx):
        super().__init__(ctx)
        cfg = ctx.settings.get("mascot")
        self.add(label("Pear", "h1"))
        self.add(label("Masaüstündeki küçük eşlikçin. İstersen görünür, istersen sessizce kenarda kalır.",
                       "muted", wrap=True))

        hero = Section("Masaüstü arkadaşı", "Animasyonlar yerel dosyalardan çalışır. Ekran görüntüsü veya pencere başlığı alınmaz.")
        mark = QLabel()
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setPixmap(icons.logo_pixmap("app", 112))
        mark.setFixedSize(144, 144)
        self.state = label("Pear kapalı", "muted")
        self.enabled = Toggle(cfg["enabled"])
        self.enabled.toggled.connect(lambda on: ctx.controller.set_setting("mascot", "enabled", on))
        self.wander = Toggle(cfg["wander"])
        self.wander.toggled.connect(lambda on: ctx.controller.set_setting("mascot", "wander", on))
        self.hide_fullscreen = Toggle(cfg.get("hide_fullscreen", True))
        self.hide_fullscreen.toggled.connect(lambda on: ctx.controller.set_setting("mascot", "hide_fullscreen", on))
        self.speed = self._combo([("Sakin", "slow"), ("Normal", "normal"), ("Hareketli", "fast")], cfg["speed"])
        self.speed.currentIndexChanged.connect(lambda _i: ctx.controller.set_setting("mascot", "speed", self.speed.currentData()))
        self.scale = self._combo([("Küçük", "0.8"), ("Normal", "1.0"), ("Büyük", "1.25")], str(cfg["scale"]) if str(cfg["scale"]) in ("0.8", "1.0", "1.25") else "1.0")
        self.scale.currentIndexChanged.connect(lambda _i: ctx.controller.set_setting("mascot", "scale", float(self.scale.currentData())))

        controls = vbox(
            setting_row("Pear masaüstünde görünsün", "İlk kurulumda kapalıdır; dilediğin zaman açabilirsin.", self.enabled),
            setting_row("Masaüstünde dolaşsın", "Kapalıysa bulunduğu yerde durur. Odak sırasında zaten sakinleşir.", self.wander),
            setting_row("Tam ekranda gizlensin", "Oyun, sunum ve tam ekran video sırasında görünmez.", self.hide_fullscreen),
            setting_row("Hareket", "Daha sakin bir animasyon veya daha canlı bir tempo seç.", self.speed),
            setting_row("Boyut", "Ekran ölçeğine göre ayarlanır.", self.scale),
            spacing=14,
        )
        hero.add(hbox(mark, wrap(controls), spacing=24))
        hero.add(self.state)
        self.add(hero)

        note = Section("Gizlilik ve performans")
        note.add(label("Pear yalnızca monitör çalışma alanlarını ve görünür pencerelerin dikdörtgenlerini kullanır. "
                        "Başlık, web adresi veya ekran içeriği okunmaz. Yüzey taraması yalnızca dolaşma açıkken "
                        "seyrek aralıklarla yapılır.", "muted", wrap=True))
        self.add(note)
        self.finish()

    @staticmethod
    def _combo(options: list[tuple[str, str]], current: str):
        from PySide6.QtWidgets import QComboBox
        box = QComboBox()
        for text, value in options:
            box.addItem(text, value)
        box.setCurrentIndex(max(0, box.findData(current)))
        box.setFixedWidth(180)
        return box

    def refresh(self, force: bool = False) -> None:
        cfg = self.ctx.settings.get("mascot")
        self._set_toggle(self.enabled, cfg["enabled"])
        self._set_toggle(self.wander, cfg["wander"])
        self._set_toggle(self.hide_fullscreen, cfg.get("hide_fullscreen", True))
        self.state.setText("Pear masaüstünde." if cfg["enabled"] else "Pear şu anda kapalı.")

    @staticmethod
    def _set_toggle(toggle, value: bool) -> None:
        if toggle.isChecked() == bool(value):
            return
        toggle.blockSignals(True)
        toggle.setChecked(bool(value))
        toggle.blockSignals(False)
