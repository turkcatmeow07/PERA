from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QPlainTextEdit, QSpinBox, QVBoxLayout

from ...brand import APP_NAME, APP_VERSION
from ...core import maintenance, profiles
from ...paths import data_dir
from ..inputs import Chips
from ..widgets import Section, Toggle, button, hbox, label, setting_row, wrap
from .common import Page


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
    title = "Ayarlar ve gizlilik"

    def __init__(self, ctx):
        super().__init__(ctx)
        c = ctx.controller
        s = ctx.settings
        self.add(label("Ayarlar ve gizlilik", "h1"))

        # --- Görünüm ---
        look = Section("Görünüm")
        self.theme = _combo([("Sistemle aynı", "system"), ("Gündüz", "light"), ("Gece", "dark")], s.get("theme"))
        self.theme.currentIndexChanged.connect(lambda _i: c.set_theme(self.theme.currentData()))
        self.t_motion = Toggle(s.get("ui", "reduce_motion"))
        self.t_motion.toggled.connect(lambda on: c.set_setting("ui", "reduce_motion", on))
        look.add(setting_row("Tema", "Varsayılan gece. İstersen gündüzü veya Windows ile aynı görünümü seçebilirsin.", self.theme))
        look.add(setting_row("Hareketi azalt", "Maskot dolaşmaz, yalnızca durduğu yerde animasyon oynar.", self.t_motion))
        self.add(look)

        # --- Disiplin ---
        # --- Bildirim profili ---
        prof = Section("Bildirim profili", "Tek seçimle hatırlatma sıklığını, günlük bütçeyi, bildirim biçimini ve mola uyarısının sertleşmesini ayarlar. "
                                           "Uyku, gece kapanışı ve disiplin ayarlarına dokunmaz. Aşağıdan tek tek değiştirirsen profil \"özel\" olur.")
        order = [(profiles.PROFILES[k].name, k) for k in profiles.ORDER]
        self.profile = Chips(order, current=-1)
        self.profile.changed.connect(self._apply_profile)
        self.profile_note = label("", "small", wrap=True)
        prof.add(self.profile)
        prof.add(self.profile_note)
        self.add(prof)

        disc = Section("Disiplin", "Sıkı kipte susturma, erteleme ve çıkış gerekçe ister. Demir kipte haftalık iptal hakkı da yoktur. "
                                   "Uyku saatinde (zorunlu kapanış bölgesi) kip değiştirilemez; Görev Yöneticisi'nden sonlandırmayı Pera engellemez.")
        self.mode = _combo([("Demir (hak yok, çıkmak zor)", "iron"), ("Sıkı (gerekçe ister)", "strict"), ("Yumuşak (gerekçe istemez)", "gentle")], s.get("discipline", "mode"))
        self.mode.currentIndexChanged.connect(self._mode_changed)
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
        disc.add(setting_row("Kip", "", self.mode))
        disc.add(setting_row("Hatırlatma sıklığı", "Yok sayılan hatırlatmalar zaten giderek seyrekleşir.", self.intensity))
        disc.add(setting_row("Bildirim biçimi", "Windows bildirimleri Bildirim Merkezi'nde okunmuş/okunmamış olarak kalır. Düğmesi gerekenler (mola, kapanış) yine kartla gelir.", self.notif_mode))
        disc.add(setting_row("Sunum ve tam ekranda sessiz kal", "Gece hatırlatmaları tam ekran oyunlarda yine gelir; en geç kapanış hiç susmaz.", self.t_quiet))
        disc.add(setting_row("Yok sayılan mola uyarısı sertleşsin", "Akıllı mola uyarısı art arda yok sayılınca önce kararlı, sonra ısrarcı bir dille gelir. Kapalıyken hep aynı nazik dille gelir.", self.t_escalate))
        disc.add(setting_row("Günlük bildirim bütçesi", "Mola ve farkındalık bildirimleri bu sayıyı aşmaz. Gece rutini bu sınıra dahil değildir. 0 = kapalı.", self.daily_budget))
        self.add(disc)

        # --- Takip ---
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

        # --- Veri ---
        data = Section("Verilerin", f"Konum: {data_dir()}")
        data.add(hbox(button("JSON olarak dışa aktar", "", lambda: c.export_data("json")),
                      button("CSV olarak dışa aktar", "", lambda: c.export_data("csv")),
                      button("Klasörü aç", "ghost", c.open_data_folder), None, spacing=8))
        data.add(hbox(button("Bugünün kullanım verisini sil", "danger", lambda: c.delete_usage("today")),
                      button("Tüm kullanım geçmişini sil", "danger", lambda: c.delete_usage("all")), None, spacing=8))
        data.add(hbox(button("Pera'nın tüm verisini sıfırla", "danger", c.wipe_everything), None))
        self.add(data)

        # --- Farkındalık ---
        a = s.get("awareness")
        aw = Section("Farkındalık anı", "Seçtiğin uygulama açılınca kısa bir duraklama sunar (gece daha uzun). Hiçbir şeyi engellemez ya da kapatmaz.")
        self.t_aware = Toggle(a["enabled"])
        self.t_aware.toggled.connect(lambda on: c.set_setting("awareness", "enabled", on))
        self.aware_apps = QPlainTextEdit("\n".join(a["apps"]))
        self.aware_apps.setFixedHeight(80)
        self.aware_apps.setPlaceholderText("Satır başına bir exe (örn. steam.exe)")
        self.aware_cool = _spin(a["cooldown_min"], 5, 240, " dk")
        self.aware_cool.valueChanged.connect(lambda v: c.set_setting("awareness", "cooldown_min", v))
        aw.add(setting_row("Etkinleştir", "", self.t_aware))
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
        self.add(aw)

        # --- Bakım ---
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
        self.add(maint)

        about = Section(f"{APP_NAME} {APP_VERSION}", "Bilgisayar kullanırken daha dengeli bir hayat.")
        about.add(label("Pera yerel çalışır. Hesap, bulut eşitlemesi, reklam veya yapay zekâ sohbeti yoktur.",
                        "muted", wrap=True))
        self.add(about)
        self._sync_profile()
        self.finish()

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
        if self._install_kind != maintenance.INSTALLED:
            return
        reason = self.ctx.controller.uninstall_block_reason() or ""
        self.btn_uninstall.setEnabled(not reason)
        self.uninstall_note.setText(reason)
        self.uninstall_note.setVisible(bool(reason))

    # -- olaylar --------------------------------------------------------------------------------
    def _mode_changed(self, _i: int) -> None:
        mode = self.mode.currentData()
        current = self.ctx.settings.get("discipline", "mode")
        if mode == current:
            return
        rank = {"gentle": 0, "strict": 1, "iron": 2}
        if rank[mode] < rank[current]:
            if not self.ctx.controller.guarded_toggle("discipline", "mode", mode, "Disiplin kipi"):
                self._restore_mode(current)
                return
        elif mode == "iron":
            if not self.ctx.controller.confirm("Demir kip", "Haftalık iptal hakkı ve ek süre olmaz; ilk 24 saat kipten çıkılamaz. Emin misin?",
                                                "Demir kipe geç", True):
                self._restore_mode(current)
                return
        self.ctx.controller.set_setting("discipline", "mode", mode)

    def _restore_mode(self, mode: str) -> None:
        self.mode.blockSignals(True)
        self.mode.setCurrentIndex(max(0, self.mode.findData(mode)))
        self.mode.blockSignals(False)

    def _test(self) -> None:
        self.test_result.setText("Deneniyor…")
        ok, msg = self.ctx.controller.test_aw(self.port.value())
        self.test_result.setText(msg)

    def _save_excluded(self) -> None:
        self.ctx.controller.set_setting("tracking", "excluded_apps", _lines(self.excluded.toPlainText()))

