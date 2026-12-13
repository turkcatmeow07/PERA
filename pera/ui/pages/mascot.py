from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QLabel

from .. import icons
from ..theme import tokens
from ..widgets import Section, Toggle, button, hbox, label, setting_row, vbox, wrap
from .common import Page, page_header


class MascotPage(Page):
    title = "Pear"

    def __init__(self, ctx):
        super().__init__(ctx)
        cfg = ctx.settings.get("mascot")
        self.add(page_header("Pear", "Masaüstündeki küçük eşlikçin: ne zaman görüneceğini, nasıl yaşayacağını ve tam ekranda ne yapacağını buradan seçersin."))

        self.motion_note = label("", "dusk", wrap=True)
        self.motion_btn = button("Hareket ayarını aç", "ghost", lambda: ctx.controller.go("settings", "Görünüm ve hareket"))
        self.motion_box = wrap(vbox(self.motion_note, hbox(self.motion_btn, None, spacing=8), spacing=8))
        self.add(self.motion_box)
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
        self.fullscreen_mode = self._combo([("Tam ekranda gizle", "hide"), ("Tam ekran uygulamalarda göster", "show"),
                                            ("Yalnızca oyun ve sunumda gizle", "games_only")], cfg.get("fullscreen_mode", "hide"))
        self.fullscreen_mode.currentIndexChanged.connect(
            lambda _i: ctx.controller.set_setting("mascot", "fullscreen_mode", self.fullscreen_mode.currentData()))
        self.keep_on_top = Toggle(cfg.get("keep_on_top", True))
        self.keep_on_top.toggled.connect(lambda on: ctx.controller.set_setting("mascot", "keep_on_top", on))
        self.speed = self._combo([("Sakin", "slow"), ("Normal", "normal"), ("Hareketli", "fast")], cfg["speed"])
        self.speed.currentIndexChanged.connect(lambda _i: ctx.controller.set_setting("mascot", "speed", self.speed.currentData()))
        self.scale = self._combo([("Küçük", "0.8"), ("Normal", "1.0"), ("Büyük", "1.25")], str(cfg["scale"]) if str(cfg["scale"]) in ("0.8", "1.0", "1.25") else "1.0")
        self.scale.currentIndexChanged.connect(lambda _i: ctx.controller.set_setting("mascot", "scale", float(self.scale.currentData())))

        controls = vbox(
            setting_row("Pear masaüstünde görünsün", "İlk kurulumda kapalıdır; dilediğin zaman açabilirsin.", self.enabled),
            setting_row("Masaüstünde dolaşsın", "Kapalıysa bulunduğu yerde durur. Odak sırasında zaten sakinleşir.", self.wander),
            setting_row("Tam ekranda", "Gizle: oyun ve tam ekran uygulamada görünmez (varsayılan). Göster: WhatsApp gibi uygulama olduğu anlaşılan tam ekran pencerelerde "
                        "ekranın alt kenarından bakar; oyun ve sunumda yine gizli kalır. Yalnızca oyun ve sunumda gizle: sunumda ve tam ekran oyunda gizli, diğer her yerde görünür. "
                        "Görünmüyorsa Ayarlar › Sistem ve bakım › Sistem sağlığı sayfasından Pear raporunu kopyalayabilirsin.", self.fullscreen_mode),
            setting_row("Üstte kalmayı yenile", "Pear görünürken, başka bir pencerenin altında kalırsa odağı çalmadan yeniden en üste alınır.", self.keep_on_top),
            setting_row("Pear'ın temposu", "Daha sakin bir animasyon veya daha canlı bir tempo seç.", self.speed),
            setting_row("Boyut", "Ekran ölçeğine göre ayarlanır.", self.scale),
            spacing=14,
        )
        hero.add(hbox(mark, wrap(controls), spacing=24))
        hero.add(self.state)
        self.add(hero)

        pet = ctx.settings.get("pet")
        life = Section("Pear'ın hayatı", "Pear kendi başının çaresine bakar: çay içer, simit yer, üşür, canı sıkılır. Senden yalnızca biraz ilgi ve hareket ister. "
                       "Hepsi yerelde, internetsiz çalışır; Pear ölmez, puan ya da ceza yoktur.")
        self.life_toggles: dict[str, Toggle] = {}
        for key, title, hint in (
                ("life", "Pear'ın ihtiyaçları ve ruh hâli", "Tokluk, enerji, hareket, ilgi; ruh hâline göre farklı davranır. Kapalıysa Pear eskisi gibi sade kalır."),
                ("culture", "Yeme-içme, mevsim ve mahalle oyunları", "Gün saatine göre çay, simit, ayran, çekirdek; kışın üşüme; hareket molasında seksek ve ip atlama. Odakta hiçbiri olmaz."),
                ("sulk", "Somurtma", "Uzun süre ilgi görmezse ya da hareket molaları art arda atlanırsa Pear en çok 2 dakika somurtur; okşayınca hemen barışır. Odakta, uyku saatinde ve \"zor gün\"de olmaz."),
                ("desk", "Odakta masa kurma", "Odak başlayınca Pear masayı getirir ve yanında çalışır. Tıklarsan rahatsız olduğunu gösterir."),
                ("peek", "Tam ekranda kenardan bakma", "Tam ekran bir uygulamanın üstünde Pear içeriği örtmesin diye ekranın alt kenarından dakikada bir 10 saniye bakar. Oyun ve sunumda görünmez."),
                ("wilt", "Solma (isteğe bağlı)", "90 dakikadan uzun süre hareket molası vermeden bilgisayar başında kalırsan Pear yavaş yavaş solar; tek bir hareket molası onu toparlar. "
                         "Ölmez, hiçbir şey kaybolmaz; odakta, uyku saatinde ve \"zor gün\"de solmaz. Varsayılan kapalı; kapatmak istediğinde gerekçe sorulmaz.")):
            tg = Toggle(pet[key])
            tg.toggled.connect(lambda on, k=key: ctx.controller.set_setting("pet", k, bool(on)))
            self.life_toggles[key] = tg
            life.add(setting_row(title, hint, tg))
        self.add(life)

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
        reduced = bool(self.ctx.settings.get("ui", "reduce_motion"))
        self.motion_box.setVisible(reduced)
        if reduced:
            self.motion_note.setText("Hareket seviyesi Sakin ya da Kapalı: Pear dolaşmaz ve odakta masa ritüeli oynamaz, masa hazır görünür. "
                                     "Ritüeli görmek istersen hareketi Tam yap.")
        cfg = self.ctx.settings.get("mascot")
        self._set_toggle(self.enabled, cfg["enabled"])
        self._set_toggle(self.wander, cfg["wander"])
        idx = self.fullscreen_mode.findData(cfg.get("fullscreen_mode", "hide"))
        if idx >= 0 and self.fullscreen_mode.currentIndex() != idx:
            self.fullscreen_mode.blockSignals(True)
            self.fullscreen_mode.setCurrentIndex(idx)
            self.fullscreen_mode.blockSignals(False)
        self._set_toggle(self.keep_on_top, cfg.get("keep_on_top", True))
        self.state.setText("Pear masaüstünde." if cfg["enabled"] else "Pear şu anda kapalı.")
        pet = self.ctx.settings.get("pet")
        for key, toggle in self.life_toggles.items():
            self._set_toggle(toggle, pet[key])

    @staticmethod
    def _set_toggle(toggle, value: bool) -> None:
        if toggle.isChecked() == bool(value):
            return
        toggle.blockSignals(True)
        toggle.setChecked(bool(value))
        toggle.blockSignals(False)
