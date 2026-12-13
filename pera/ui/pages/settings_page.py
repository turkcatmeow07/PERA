from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QLineEdit, QPlainTextEdit, QSpinBox, QVBoxLayout

from ...brand import APP_NAME, APP_VERSION
from ...core import friendcode, maintenance, motion, profiles
from ...core.navmap import PAGE_TABS
from ...core.clock import fmt_duration
from ...paths import data_dir
from ..inputs import Chips, TimeBox
from ..widgets import Section, TabHost, Toggle, button, hbox, label, setting_row, wrap
from .common import Page, page_header

TABS = PAGE_TABS["settings"]

PRIVACY_READS = ("Pera şunları okur: bilgisayarın aktif, boşta ya da kilitli olduğu; istersen ön plandaki uygulamanın program adı; "
                 "Pear için pencere kenarları ve ekran ölçüleri.")
PRIVACY_NEVER = ("Pera şunları okumaz ve saklamaz: ekran görüntüsü, pencere başlığı, web adresi, belge adı, tuş vuruşu, mikrofon, kamera. "
                 "Bilgisayarın dışına hiçbir şey göndermez; yalnızca bu bilgisayardaki ActivityWatch'a (127.0.0.1) bağlanabilir. "
                 "İstersen açtığın tarayıcı eşlikçisi de sitenin adresini değil yalnızca türünü (video, sosyal, oyun) bildirir.")


def _combo(options: list[tuple[str, str]], current: str) -> QComboBox:
    box = QComboBox()
    for text, value in options:
        box.addItem(text, value)
    index = max(0, box.findData(current))
    box.setCurrentIndex(index)
    box.setFixedWidth(220)
    return box


def _spin(value: int, lo: int, hi: int, suffix: str = "", width: int = 110) -> QSpinBox:
    s = QSpinBox()
    s.setRange(lo, hi)
    s.setValue(value)
    s.setSuffix(suffix)
    s.setFixedWidth(width)
    return s


def _lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


class SettingsPage(Page):
    title = "Ayarlar"

    def __init__(self, ctx):
        super().__init__(ctx)
        c = ctx.controller
        s = ctx.settings
        self._target = None                       # sekme panellerine yönlendirme (`add`)
        self.add(page_header("Ayarlar", "Görünüm, bildirim, takip, veri ve bakım. Odak, Gece ve Pear ayarları kendi sayfalarındadır."))
        self.tabs = TabHost(TABS)
        self.add(self.tabs)
        self._target = self.tabs.panel(0)

        # --- Görünüm ---
        look = Section("Görünüm")
        self.theme = _combo([("Sistemle aynı", "system"), ("Gündüz", "light"), ("Gece", "dark")], s.get("theme"))
        self.theme.currentIndexChanged.connect(lambda _i: c.set_theme(self.theme.currentData()))
        self.motion = _combo([(motion.LEVEL_NAMES[k], k) for k in motion.LEVELS], motion.level(s.get("ui")))
        self.motion.currentIndexChanged.connect(self._motion_changed)
        look.add(setting_row("Tema", "Varsayılan gece. İstersen gündüzü veya Windows ile aynı görünümü seçebilirsin.", self.theme))
        look.add(setting_row("Hareket (animasyonlar)", "Tam, Sakin ya da Kapalı. Pera, Windows'ta animasyonlar kapalıysa ilk açılışta Sakin başlar.", self.motion))
        self.add(look)

        # --- Disiplin ---
        # --- Bildirim profili ---
        self._target = self.tabs.panel(1)
        prof = Section("Bildirim profili", "Tek seçimle hatırlatma sıklığını, günlük bütçeyi, bildirim biçimini ve mola uyarısının sertleşmesini ayarlar. "
                                           "Uyku, gece kapanışı ve disiplin ayarlarına dokunmaz. Aşağıdan tek tek değiştirirsen profil \"özel\" olur.")
        order = [(profiles.PROFILES[k].name, k) for k in profiles.ORDER]
        self.profile = Chips(order, current=-1)
        self.profile.changed.connect(self._apply_profile)
        self.profile_note = label("", "small", wrap=True)
        prof.add(self.profile)
        prof.add(self.profile_note)
        self.add(prof)

        disc = Section("Hatırlatma ve bildirim biçimi", "Pera'nın seni ne sıklıkla ve hangi kanaldan uyaracağı. Gece kapanışı ve disiplin kipi Gece sayfasındadır.")
        self.intensity = _combo([("Normal", "normal"), ("Seyrek", "low")], s.get("reminders", "intensity"))
        self.intensity.currentIndexChanged.connect(lambda _i: self._setting_changed("reminders", "intensity", self.intensity.currentData()))
        self.notif_mode = _combo([("Windows bildirimi + Pera kartı", "both"),
                                  ("Yalnız Windows bildirimi (bilgi kartları)", "windows"),
                                  ("Yalnız Pera kartı", "card")], s.get("notifications", "mode"))
        self.notif_mode.currentIndexChanged.connect(lambda _i: self._setting_changed("notifications", "mode", self.notif_mode.currentData()))
        self.t_quiet = Toggle(s.get("reminders", "quiet_fullscreen"))
        self.t_quiet.toggled.connect(lambda on: c.set_setting("reminders", "quiet_fullscreen", on))
        self.daily_budget = _spin(s.get("reminders", "daily_budget"), 0, 30, " / gün", 120)
        self.daily_budget.valueChanged.connect(lambda v: self._setting_changed("reminders", "daily_budget", v))
        self.t_escalate = Toggle(s.get("reminders", "escalation"))
        self.t_escalate.toggled.connect(lambda on: self._setting_changed("reminders", "escalation", on))
        disc.add(setting_row("Hatırlatma sıklığı", "Yok sayılan hatırlatmalar zaten giderek seyrekleşir.", self.intensity))
        disc.add(setting_row("Bildirim biçimi", "Windows bildirimleri Bildirim Merkezi'nde okunmuş/okunmamış olarak kalır. Düğmesi gerekenler (mola, kapanış) yine kartla gelir.", self.notif_mode))
        disc.add(setting_row("Sunum ve tam ekranda sessiz kal", "Gece hatırlatmaları tam ekran oyunlarda yine gelir; en geç kapanış hiç susmaz.", self.t_quiet))
        disc.add(setting_row("Yok sayılan mola uyarısı sertleşsin", "Akıllı mola uyarısı art arda yok sayılınca önce kararlı, sonra ısrarcı bir dille gelir. Kapalıyken hep aynı nazik dille gelir.", self.t_escalate))
        disc.add(setting_row("Günlük bildirim bütçesi", "Mola ve farkındalık bildirimleri bu sayıyı aşmaz. Gece rutini bu sınıra dahil değildir. 0 = kapalı.", self.daily_budget))
        self.add(disc)
        self._build_reminders(ctx)

        # --- Takip ---
        self._target = self.tabs.panel(2)
        privacy = Section("Pera neyi okur, neyi okumaz?", "Bütün veri bu bilgisayarda kalır.")
        privacy.add(label(PRIVACY_READS, "muted", wrap=True))
        privacy.add(label(PRIVACY_NEVER, "muted", wrap=True))
        self.add(privacy)
        tr = s.get("tracking")
        track = Section("Kullanım takibi", "Hepsi bu bilgisayarda kalır. Başlık, web adresi, belge adı ve içerik kaydedilmez; "
                                           "klavye ve ekran okunmaz.")
        self.t_track = Toggle(tr["enabled"])
        self.t_track.toggled.connect(lambda on: c.set_setting("tracking", "enabled", on))
        self.source = _combo([("Otomatik (ActivityWatch, yoksa Pera)", "auto"), ("Yalnızca ActivityWatch", "activitywatch"),
                              ("Yalnızca Pera takipçisi", "pera")], tr["source"])
        self.source.currentIndexChanged.connect(lambda _i: c.set_setting("tracking", "source", self.source.currentData()))
        self.port = _spin(tr["aw_port"], 1, 65535)
        self.port.valueChanged.connect(lambda v: c.set_setting("tracking", "aw_port", v))
        self.test_result = label("", "small", wrap=True)
        self.level = _combo([("Uygulama adı", "app"), ("Yalnızca kategori", "category"), ("Hiçbiri (sadece aktif/boşta)", "none")], tr["store_level"])
        self.level.currentIndexChanged.connect(lambda _i: c.set_setting("tracking", "store_level", self.level.currentData()))
        self.afk = _spin(tr["afk_after_s"] // 60, 1, 30, " dk")
        self.afk.valueChanged.connect(lambda v: c.set_setting("tracking", "afk_after_s", v * 60))
        self.retention = _spin(tr["retention_days"], 7, 3650, " gün")
        self.retention.valueChanged.connect(lambda v: c.set_setting("tracking", "retention_days", v))
        self.excluded = QPlainTextEdit("\n".join(tr["excluded_apps"]))
        self.excluded.setFixedHeight(80)
        self.excluded.setPlaceholderText("Takipten hariç tutulacak uygulamalar, satır başına bir exe (örn. keepass.exe)")
        track.add(setting_row("Takibi etkinleştir", "Kapalıyken yalnızca hatırlatmalar çalışır.", self.t_track))
        track.add(setting_row("Kaynak", "ActivityWatch yoksa Pera Windows'tan yalnızca boşta süresi ve uygulama adını okur.", self.source))
        track.add(setting_row("ActivityWatch bağlantı noktası", "Yalnızca bu bilgisayardaki sunucuya (127.0.0.1) bağlanılır; veri yalnızca okunur.", self.port))
        track.add(hbox(button("Bağlantıyı dene", "", self._test), self.test_result, None, spacing=12))
        track.add(setting_row("Neyi saklasın", "Hariç tutulan uygulamalar yalnızca 'Hariç tutulan' diye sayılır.", self.level))
        track.add(setting_row("Boşta sayılma süresi", "Bu kadar girdisiz kalınca boşta sayılır.", self.afk))
        track.add(setting_row("Saklama süresi", "Bundan eski kullanım kayıtları otomatik silinir.", self.retention))
        track.add(self.excluded)
        track.add(hbox(button("Hariç listesini kaydet", "", self._save_excluded), None))
        self.add(track)
        self._build_budget(ctx)

        # --- Veri ---
        data = Section("Verilerin", f"Konum: {data_dir()}")
        data.add(hbox(button("JSON olarak dışa aktar", "", lambda: c.export_data("json")),
                      button("CSV olarak dışa aktar", "", lambda: c.export_data("csv")),
                      button("Klasörü aç", "ghost", c.open_data_folder), None, spacing=8))
        data.add(label("Yedek: tüm verin tek dosyada (gerekçeler ve görev metinleri dahil, bu yüzden güvenli bir yerde sakla). "
                       "Geri yüklemede uyku kuralların, haftalık hakkın ve deneme kaydın sıfırlanmaz.", "small", wrap=True))
        data.add(hbox(button("Yedek al", "", c.backup_data), button("Yedekten geri yükle", "", c.restore_data), None, spacing=8))
        data.add(hbox(button("Bugünün kullanım verisini sil", "danger", lambda: c.delete_usage("today")),
                      button("Tüm kullanım geçmişini sil", "danger", lambda: c.delete_usage("all")), None, spacing=8))
        data.add(hbox(button("Pera'nın tüm verisini sıfırla", "danger", c.wipe_everything), None))
        self._target = self.tabs.panel(3)
        self.add(data)

        # --- Farkındalık ---
        a = s.get("awareness")
        aw = Section("Uygulama duraklaması", "Seçtiğin uygulama açılınca kısa bir duraklama sunar (gece daha uzun): \"şimdi bunu gerçekten istiyor muyum?\" anı. Hiçbir şeyi engellemez ya da kapatmaz.")
        self.t_aware = Toggle(a["enabled"])
        self.t_aware.toggled.connect(lambda on: c.set_setting("awareness", "enabled", on))
        self.aware_apps = QPlainTextEdit("\n".join(a["apps"]))
        self.aware_apps.setFixedHeight(80)
        self.aware_apps.setPlaceholderText("Satır başına bir exe (örn. steam.exe)")
        self.aware_cool = _spin(a["cooldown_min"], 5, 240, " dk")
        self.aware_cool.valueChanged.connect(lambda v: c.set_setting("awareness", "cooldown_min", v))
        aw.add(setting_row("Uygulama duraklaması açık", "", self.t_aware))
        aw.add(setting_row("Soru aralığı", "Aynı uygulama için en erken bu kadar sonra yeniden sorar.", self.aware_cool))
        aw.add(self.aware_apps)
        aw.add(hbox(button("Listeyi kaydet", "", lambda: c.set_setting("awareness", "apps", _lines(self.aware_apps.toPlainText()))), None))
        aw.add(label("Gece listesi: yalnızca gece rutini başladıktan sonra (uyku saatlerinde) sorulur ve duraklama daha uzundur.", "small", wrap=True))
        self.night_apps = QPlainTextEdit("\n".join(a["night_apps"]))
        self.night_apps.setFixedHeight(80)
        self.night_apps.setPlaceholderText("Gece için ek exe'ler (örn. discord.exe)")
        self.night_pause = _spin(a["night_pause_s"], 5, 60, " sn")
        self.night_pause.valueChanged.connect(lambda v: c.set_setting("awareness", "night_pause_s", v))
        aw.add(setting_row("Gece duraklaması", "Gece listesindeki bir uygulama açılınca bu kadar saniye bekletir.", self.night_pause))
        aw.add(self.night_apps)
        aw.add(hbox(button("Gece listesini kaydet", "", lambda: c.set_setting("awareness", "night_apps", _lines(self.night_apps.toPlainText()))), None))
        self._target = self.tabs.panel(2)
        self.add(aw)

        # --- Tarayıcı eşlikçisi, +18 sayımı, arkadaş kartı (Tur 14, K-45; hepsi varsayılan kapalı) ---
        self._target = self.tabs.panel(2)
        w = s.get("web")
        web = Section("Tarayıcı eşlikçisi", "Chrome/Edge eklentisi açık sitenin yalnızca TÜRÜNÜ (video, sosyal medya, oyun, diğer) Pera'ya bildirir. "
                      "Adres, başlık ve sayfa içeriği gönderilmez; Pera yalnızca bu bilgisayarda (127.0.0.1) dinler. Varsayılan kapalı.")
        self.t_web = Toggle(w["enabled"])
        self.t_web.toggled.connect(lambda on: c.set_setting("web", "enabled", on))
        self.web_port = _spin(w["port"], 1024, 65535, "")
        self.web_port.valueChanged.connect(lambda v: c.set_setting("web", "port", v))
        web.add(setting_row("Tarayıcı eşlikçisi açık", "Açınca Pera bir gizli anahtar üretir; eklentiye yapıştırırsın.", self.t_web))
        web.add(setting_row("Bağlantı noktası", "Başka bir program kullanıyorsa değiştir.", self.web_port))
        web.add(hbox(button("Anahtarı kopyala", "", c.copy_web_token), button("Yeni anahtar üret", "ghost", c.regenerate_web_token),
                     button("Eklenti klasörünü aç", "ghost", c.open_extension_folder), None, spacing=8))
        self.web_today = label("", "muted", wrap=True)
        web.add(self.web_today)
        self.add(web)
        adult = Section("+18 sayımı (kendi listene göre)", "Yalnızca eklentide KENDİ yazdığın sitelerde geçen süreyi sayar. Sayı Windows hesabına bağlı şifreli yerel kayıtta durur; "
                        "dışa aktarmaya, haftalık özete ve arkadaş kartına girmez. Pera ekranı, başlığı ya da adresi okumaz. Tarayıcı eşlikçisi açıkken çalışır.")
        self.t_adult = Toggle(w["adult_level"] == "count")
        self.t_adult.toggled.connect(lambda on: c.set_setting("web", "adult_level", "count" if on else "off"))
        adult.add(setting_row("Sayım açık", "Kapatınca şifreli kayıtlar silinir.", self.t_adult))
        self.add(adult)
        fr = s.get("friends")
        fsec = Section("Arkadaş kartı", "Hesap ve bulut yok: kartını metin olarak kopyalarsın, arkadaşın panodan ekler. Karta yalnızca takma adın ve işaretlediğin sayılar girer; "
                       "gerekçe, görev metni, uyku saati ve +18 sayısı hiçbir zaman girmez. Sıralama ya da yarış yoktur.")
        self.nick = QLineEdit(fr["nick"])
        self.nick.setMaxLength(friendcode.MAX_NICK)
        self.nick.setPlaceholderText("Takma ad")
        self.nick.setFixedWidth(220)
        self.nick.editingFinished.connect(lambda: c.set_setting("friends", "nick", friendcode.clean_nick(self.nick.text())))
        self.t_fshare = Toggle(fr["share_focus"])
        self.t_fshare.toggled.connect(lambda on: c.set_setting("friends", "share_focus", on))
        self.t_tshare = Toggle(fr["share_tasks"])
        self.t_tshare.toggled.connect(lambda on: c.set_setting("friends", "share_tasks", on))
        fsec.add(setting_row("Takma ad", "Kartında görünür.", self.nick))
        fsec.add(setting_row("Haftalık odak süresini paylaş", "Son 7 günün odak dakikası.", self.t_fshare))
        fsec.add(setting_row("Tamamlanan işleri paylaş", "Son 7 günde tamamlanan iş sayısı.", self.t_tshare))
        fsec.add(hbox(button("Kartımı kopyala", "", c.copy_friend_card), button("Panodaki kartı ekle", "", c.add_friend_from_clipboard), None, spacing=8))
        self.friends_box = QVBoxLayout()
        fsec.add(wrap(self.friends_box))
        self.add(fsec)
        self._refresh_friends()

        # --- Sistem ve bakım ---
        self._target = self.tabs.panel(4)
        sysh = Section("Sistem sağlığı", "Pera'nın kritik parçaları (gece kapanışı, gözcü, kısayollar) çalışıyor mu? Bir sorun varsa teşhis ve hata raporu burada.")
        sysh.add(hbox(button("Sistem sağlığını aç", "", lambda: c.go("health")), None, spacing=8))
        self.add(sysh)
        info = c.install_info() or maintenance.InstallInfo(maintenance.DEV)
        self._install_kind = info.kind
        maint = Section("Bakım", "Pera'nın nasıl kurulduğu ve kaldırılması.")
        maint.add(label(maintenance.kind_text(info.kind), "muted", wrap=True))
        self.uninstall_note = label("", "warn", wrap=True)
        self.btn_uninstall = button("Pera'yı kaldır", "danger", lambda: c.request_uninstall())
        if info.kind == maintenance.INSTALLED:
            maint.add(label("Kaldırmak çıkış sayılır: gerekçe ister, kısa bir bekleme vardır ve kayda geçer. "
                            "Uyku saati yaklaşırken ve uyku bölgesinde kapalıdır. Ayarların, günlüğün ve kayıtların silinmez.", "small", wrap=True))
            maint.add(self.uninstall_note)
            maint.add(hbox(self.btn_uninstall, None, spacing=8))
        if maintenance.cleanup_available(info.kind):
            maint.add(label(maintenance.CLEANUP_TEXT, "small", wrap=True))
            maint.add(hbox(button("Pera'yı temizle", "danger", lambda: c.request_cleanup()), None, spacing=8))
        self.add(maint)
        pin = Section("PIN", "Çıkış, kaldırma/temizleme ve yedekten geri yükleme öncesi bir PIN sorar. Ek bir duraklamadır; güvenlik sınırı "
                      "değildir ve gece kilidindeki kapıların yerine geçmez. Varsayılan kapalı.")
        self.pin_state = label("", "muted", wrap=True)
        pin.add(self.pin_state)
        pin.add(hbox(button("PIN kur / değiştir", "", c.set_pin), button("PIN'i kaldır", "ghost", c.clear_pin), None, spacing=8))
        self.add(pin)
        self._refresh_pin()

        about = Section(f"{APP_NAME} {APP_VERSION}", "Bilgisayar kullanırken daha dengeli bir hayat.")
        about.add(label("Pera yerel çalışır. Hesap, bulut eşitlemesi, reklam veya yapay zekâ sohbeti yoktur.",
                        "muted", wrap=True))
        self.add(about)
        self._target = None
        self._sync_profile()
        self.finish()

    def _refresh_friends(self) -> None:
        c = self.ctx.controller
        while self.friends_box.count():
            item = self.friends_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                item.layout().deleteLater()
        friends = c.friends_list() if c else []
        if not friends:
            self.friends_box.addWidget(label("Henüz arkadaş yok.", "small"))
            return
        for f, line in zip(friends, friendcode.friend_lines(friends)):
            fid = f["id"]
            self.friends_box.addLayout(hbox(label(line, "muted", wrap=True), button("Kaldır", "ghost", lambda _=False, i=fid: c.remove_friend(i)), spacing=8))

    def _refresh_pin(self) -> None:
        c = self.ctx.controller
        on = bool(c and c.pin_enabled())
        self.pin_state.setText("PIN açık." if on else "PIN kapalı.")

    def add(self, item) -> None:
        if getattr(self, "_target", None) is not None:
            self._target.add(item)
        else:
            super().add(item)

    def open_tab(self, name: str) -> bool:
        """Derin bağlantı: sekmeyi adıyla açar."""
        return self.tabs.select_name(name)

    def _motion_changed(self, _i: int) -> None:
        for key, value in motion.settings_for(self.motion.currentData()).items():
            self.ctx.controller.set_setting("ui", key, value)

    def _build_reminders(self, ctx) -> None:
        """Hatırlatmalar (eskiden Odak sayfasındaydı): akıllı mola, göz, su, yemek sonrası yürüyüş. Odak sırasında hiçbiri gelmez."""
        c, cfg = ctx.controller, ctx.settings.get("focus")
        rem = Section("Hatırlatmalar", "Hepsi isteğe bağlı. Odak sırasında mola hatırlatması gelmez.")
        self.t_smart, self.s_smart = Toggle(cfg["smart_break"]), _spin(cfg["smart_break_after_min"], 20, 180, " dk")
        self.t_eye, self.s_eye = Toggle(cfg["eye_break"]), _spin(cfg["eye_every_min"], 10, 60, " dk")
        self.t_water, self.s_water = Toggle(cfg["water"]), _spin(cfg["water_every_min"], 20, 240, " dk")
        self.t_walk, self.s_walk = Toggle(cfg["walk_after_meal"]), _spin(cfg["walk_delay_min"], 5, 60, " dk")
        self.meal1, self.meal2 = TimeBox(cfg["meal_1"]), TimeBox(cfg["meal_2"])
        for toggle, key in ((self.t_smart, "smart_break"), (self.t_eye, "eye_break"), (self.t_water, "water"), (self.t_walk, "walk_after_meal")):
            toggle.toggled.connect(lambda on, k=key: c.set_setting("focus", k, bool(on)))
        for spin, key in ((self.s_smart, "smart_break_after_min"), (self.s_eye, "eye_every_min"), (self.s_water, "water_every_min"), (self.s_walk, "walk_delay_min")):
            spin.valueChanged.connect(lambda v, k=key: c.set_setting("focus", k, int(v)))
        self.meal1.value_changed.connect(lambda v: c.set_setting("focus", "meal_1", v))
        self.meal2.value_changed.connect(lambda v: c.set_setting("focus", "meal_2", v))
        rem.add(setting_row("Akıllı mola", "Kesintisiz aktif kullanım bu süreyi aşınca nazikçe önerir; 3 dakikalık ara sayacı sıfırlar.", wrap(hbox(self.s_smart, self.t_smart, spacing=10))))
        rem.add(setting_row("Göz molası (20-20-20)", "Her aralıkta 20 saniye uzağa bakmayı hatırlatır.", wrap(hbox(self.s_eye, self.t_eye, spacing=10))))
        rem.add(setting_row("Su hatırlatması", "Aktif kullanım sürerken belirli aralıklarla.", wrap(hbox(self.s_water, self.t_water, spacing=10))))
        rem.add(setting_row("Yemekten sonra yürüyüş", "Öğün saatlerinden bu kadar sonra, bilgisayar başındaysan kısa bir yürüyüşü hatırlatır.", wrap(hbox(self.s_walk, self.t_walk, spacing=10))))
        rem.add(setting_row("Öğle yemeği saati", "", self.meal1))
        rem.add(setting_row("Akşam yemeği saati", "", self.meal2))
        self.add(rem)
        win = Section("Windows odak modu", "Windows'un Rahatsız Etme/Odak modu dışarıdan güvenle açılıp kapatılamıyor; bu yüzden Pera onu kendisi açmaz. "
                                           "Odak oturumu sırasında Pera kendi hatırlatmalarını zaten susturur. Windows'ta da sessizlik istersen "
                                           "Rahatsız Etme'yi ayarlardan elle açabilirsin.")
        win.add(hbox(button("Windows bildirim ayarlarını aç", "", lambda: c.open_windows_notification_settings()), None, spacing=8))
        self.add(win)

    def _build_budget(self, ctx) -> None:
        """Günlük ekran bütçesi (eskiden Odak sayfasındaydı): kullanım takibinin süresine dayanır."""
        c = ctx.controller
        bd = ctx.settings.get("budget")
        bud = Section("Günlük ekran bütçesi", "Aktif bilgisayar kullanımın için günlük bir üst sınır. %80'inde, dolunca ve aşınca nazikçe haber verir; "
                                              "yalnızca süreyi sayar, hiçbir içerik kaydetmez.")
        self.t_budget = Toggle(bd["enabled"])
        self.s_wd, self.s_we = _spin(bd["weekday_min"], 60, 1200, " dk"), _spin(bd["weekend_min"], 60, 1200, " dk")
        self.t_budget.toggled.connect(lambda on: c.set_setting("budget", "enabled", on))
        self.s_wd.valueChanged.connect(lambda v: c.set_setting("budget", "weekday_min", v))
        self.s_we.valueChanged.connect(lambda v: c.set_setting("budget", "weekend_min", v))
        self.budget_today = label("", "small", wrap=True)
        bud.add(setting_row("Ekran bütçesi", "Kapalıyken hiçbir şey sayılmaz ya da bildirilmez.", self.t_budget))
        bud.add(setting_row("Hafta içi", "", self.s_wd))
        bud.add(setting_row("Hafta sonu", "", self.s_we))
        bud.add(self.budget_today)
        self.add(bud)

    def _setting_changed(self, section: str, key: str, value) -> None:
        self.ctx.controller.set_setting(section, key, value)
        self._sync_profile()

    def _apply_profile(self, key: str) -> None:
        for section, name, value in profiles.values_for(key):
            self.ctx.controller.set_setting(section, name, value)
        self._sync_profile()

    def _sync_profile(self) -> None:
        """Profil çiplerini ve aşağıdaki denetimleri gerçek ayarlarla eşle (sinyal göndermeden)."""
        s = self.ctx.settings
        for widget, value in ((self.intensity, s.get("reminders", "intensity")), (self.notif_mode, s.get("notifications", "mode"))):
            i = widget.findData(value)
            if i >= 0 and i != widget.currentIndex():
                widget.blockSignals(True); widget.setCurrentIndex(i); widget.blockSignals(False)
        for widget, value in ((self.daily_budget, s.get("reminders", "daily_budget")),):
            if widget.value() != value:
                widget.blockSignals(True); widget.setValue(value); widget.blockSignals(False)
        if self.t_escalate.isChecked() != s.get("reminders", "escalation"):
            self.t_escalate.blockSignals(True); self.t_escalate.setChecked(s.get("reminders", "escalation")); self.t_escalate.blockSignals(False)
        key = profiles.detect(s.get)
        if key == profiles.CUSTOM:
            self.profile.clear()
            self.profile_note.setText("Şu an: özel (ayarlar hiçbir hazır profille birebir aynı değil).")
        else:
            self.profile.set_value(key)
            self.profile_note.setText(profiles.PROFILES[key].blurb)

    def refresh(self, force: bool = False) -> None:
        """Kaldır düğmesi, çıkış kilidi/uyku bölgesinde devre dışı kalır ve nedeni yazar."""
        self._sync_profile()
        self._refresh_pin()
        self._refresh_friends()
        if getattr(self.ctx, "controller", None):
            txt = self.ctx.controller.web_today_text()
            self.web_today.setText(f"Bugün tarayıcıda: {txt}" if txt else "Bugün henüz tarayıcı verisi yok.")
        sc = self.ctx.brain.screen_today(self.ctx.now())
        self.budget_today.setText(f"Bugün ekran: {fmt_duration(sc['used_s'])} / {fmt_duration(sc['limit_s'])}"
                                  if self.ctx.settings.get("budget", "enabled") else "")
        if self._install_kind != maintenance.INSTALLED:
            return
        reason = self.ctx.controller.uninstall_block_reason() or ""
        self.btn_uninstall.setEnabled(not reason)
        self.uninstall_note.setText(reason)
        self.uninstall_note.setVisible(bool(reason))

    # -- olaylar --------------------------------------------------------------------------------
    def _test(self) -> None:
        self.test_result.setText("Deneniyor…")
        ok, msg = self.ctx.controller.test_aw(self.port.value())
        self.test_result.setText(msg)

    def _save_excluded(self) -> None:
        self.ctx.controller.set_setting("tracking", "excluded_apps", _lines(self.excluded.toPlainText()))

