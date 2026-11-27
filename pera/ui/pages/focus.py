from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QSpinBox, QVBoxLayout

from ...core import garden
from ...core.clock import fmt_duration, to_epoch
from ...core.focus import break_minutes
from ...core.store import PARKED_MAX, ParkedFull
from ..inputs import Chips, TimeBox
from ..widgets import GardenView, Ring, Section, Toggle, button, hbox, label, setting_row, vbox, wrap
from .common import Page, clear_layout

_DAY_NAMES = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]


class FocusPage(Page):
    title = "Odak ve molalar"

    def __init__(self, ctx):
        super().__init__(ctx)
        cfg = ctx.settings.get("focus")
        self.ring = Ring(210)
        self.purpose = QLineEdit()
        self.purpose.setPlaceholderText("Bu odak oturumunda neyi tamamlayacaksın? (isteğe bağlı)")
        self.purpose.setMaxLength(140)
        self.btn_start = button("Odağı başlat", "primary", self._start)
        self.btn_break = button("Mola başlat", "", lambda: ctx.controller.start_break())
        self.btn_stop = button("Durdur", "ghost", lambda: ctx.controller.stop_focus())
        self.presets = Chips([("25 dk", 25), ("45 dk", 45), ("50 dk", 50), ("60 dk", 60), ("90 dk", 90), ("Özel", 0)],
                             current={25: 0, 45: 1, 50: 2, 60: 3, 90: 4}.get(cfg["focus_min"], 5))
        self.break_info = label("", "small", wrap=True)
        self.custom = QSpinBox()
        self.custom.setRange(5, 180)
        self.custom.setValue(cfg["focus_min"])
        self.custom.setSuffix(" dk")
        self.custom.setFixedWidth(96)
        self.custom.setVisible(self.presets.value() == 0)
        self.custom.valueChanged.connect(lambda _v: self._update_break_info())
        self.presets.changed.connect(self._preset)
        self.custom.valueChanged.connect(lambda v: ctx.controller.set_setting("focus", "focus_min", v))
        left = vbox(self.ring, self.purpose,
                    hbox(self.btn_start, self.btn_break, self.btn_stop, spacing=8),
                    self.presets, self.custom, self.break_info, spacing=14)
        self.today = label("", "muted", wrap=True)
        self.last_session = label("", "small", wrap=True)
        sec_today = Section("Bugün", "Tamamlanan odak oturumları armut olarak birikir. Yarım kalan hiçbir şeyi silmez.")
        self.garden = GardenView()
        sec_today.add(self.garden)
        sec_today.add(self.today)
        sec_today.add(self.last_session)
        self.add(hbox(wrap(left), wrap(vbox(sec_today)), spacing=44))

        rem = Section("Hatırlatmalar", "Hepsi isteğe bağlı. Odak sırasında mola hatırlatması gelmez.")
        self.t_smart = Toggle(cfg["smart_break"])
        self.s_smart = self._spin(cfg["smart_break_after_min"], 20, 180, " dk")
        self.t_eye = Toggle(cfg["eye_break"])
        self.s_eye = self._spin(cfg["eye_every_min"], 10, 60, " dk")
        self.t_water = Toggle(cfg["water"])
        self.s_water = self._spin(cfg["water_every_min"], 20, 240, " dk")
        self.t_auto = Toggle(cfg["auto_break"])
        self.t_breaklen = Toggle(cfg["break_auto_len"])
        self.t_breaklen.toggled.connect(self._breaklen_toggled)
        self.s_blo = self._spin(cfg["break_min_lo"], 1, 60, " dk")
        self.s_bhi = self._spin(cfg["break_min_hi"], 1, 60, " dk")
        self.s_bman = self._spin(cfg["break_manual_min"], 0, 60, " dk")
        self.s_bman.setSpecialValueText("Otomatik")            # 0 = boş = otomatik
        self.s_bman.setEnabled(cfg["break_auto_len"])
        self.break_note = label("", "small", wrap=True)
        self.s_blo.valueChanged.connect(lambda v: self._break_setting("break_min_lo", v))
        self.s_bhi.valueChanged.connect(lambda v: self._break_setting("break_min_hi", v))
        self.s_bman.valueChanged.connect(lambda v: self._break_setting("break_manual_min", v))
        bd = ctx.settings.get("budget")
        self.t_budget = Toggle(bd["enabled"])
        self.s_wd = self._spin(bd["weekday_min"], 60, 1200, " dk")
        self.s_we = self._spin(bd["weekend_min"], 60, 1200, " dk")
        self.t_budget.toggled.connect(lambda on: ctx.controller.set_setting("budget", "enabled", on))
        self.s_wd.valueChanged.connect(lambda v: ctx.controller.set_setting("budget", "weekday_min", v))
        self.s_we.valueChanged.connect(lambda v: ctx.controller.set_setting("budget", "weekend_min", v))
        self.budget_today = label("", "small", wrap=True)
        self.t_walk = Toggle(cfg["walk_after_meal"])
        self.meal1 = TimeBox(cfg["meal_1"])
        self.meal2 = TimeBox(cfg["meal_2"])
        self.s_walk = self._spin(cfg["walk_delay_min"], 5, 60, " dk")
        ctl = ctx.controller
        self.t_walk.toggled.connect(lambda on: ctx.controller.set_setting("focus", "walk_after_meal", on))
        self.meal1.value_changed.connect(lambda v: ctx.controller.set_setting("focus", "meal_1", v))
        self.meal2.value_changed.connect(lambda v: ctx.controller.set_setting("focus", "meal_2", v))
        self.s_walk.valueChanged.connect(lambda v: ctx.controller.set_setting("focus", "walk_delay_min", v))
        self.t_smart.toggled.connect(lambda on: ctx.controller.set_setting("focus", "smart_break", on))
        self.t_eye.toggled.connect(lambda on: ctx.controller.set_setting("focus", "eye_break", on))
        self.t_water.toggled.connect(lambda on: ctx.controller.set_setting("focus", "water", on))
        self.t_auto.toggled.connect(lambda on: ctx.controller.set_setting("focus", "auto_break", on))
        self.s_smart.valueChanged.connect(lambda v: ctx.controller.set_setting("focus", "smart_break_after_min", v))
        self.s_eye.valueChanged.connect(lambda v: ctx.controller.set_setting("focus", "eye_every_min", v))
        self.s_water.valueChanged.connect(lambda v: ctx.controller.set_setting("focus", "water_every_min", v))
        rem.add(setting_row("Akıllı mola", "Kesintisiz aktif kullanım bu süreyi aşınca nazikçe önerir; 3 dakikalık ara sayacı sıfırlar.",
                            wrap(hbox(self.s_smart, self.t_smart, spacing=10))))
        rem.add(setting_row("Göz molası (20-20-20)", "Her aralıkta 20 saniye uzağa bakmayı hatırlatır.",
                            wrap(hbox(self.s_eye, self.t_eye, spacing=10))))
        rem.add(setting_row("Su hatırlatması", "Aktif kullanım sürerken belirli aralıklarla.",
                            wrap(hbox(self.s_water, self.t_water, spacing=10))))
        rem.add(setting_row("Yemekten sonra yürüyüş", "Öğün saatlerinden bu kadar sonra, bilgisayar başındaysan kısa bir yürüyüşü hatırlatır.",
                            wrap(hbox(self.s_walk, self.t_walk, spacing=10))))
        rem.add(setting_row("Öğle yemeği saati", "", self.meal1))
        rem.add(setting_row("Akşam yemeği saati", "", self.meal2))
        rem.add(setting_row("Mola süresini odak süresinden hesapla", "Hazır tablo: 25 dk odak → 5, 45 → 15, 50 → 10, 60 → 15, 90 → 15 dk mola. "
                            "Tabloda olmayan (özel) süreler dörtte bir kuralıyla hesaplanır. Sonuç her zaman alt ve üst sınırın içinde kalır.",
                            self.t_breaklen))
        rem.add(setting_row("Mola alt sınırı", "Otomatik mola bundan kısa olmaz.", self.s_blo))
        rem.add(setting_row("Mola üst sınırı", "Otomatik mola bundan uzun olmaz. Alt sınırdan küçük yazılırsa alt sınıra eşitlenir.", self.s_bhi))
        rem.add(setting_row("Mola süresi (elle)", "Otomatik yerine kendi mola sürenle çalışmak istersen yaz. Sınırların dışındaysa sınıra çekilir. "
                            "Uzun mola bunun 3 katıdır (en çok 30 dk).", self.s_bman))
        rem.add(self.break_note)
        rem.add(setting_row("Odak bitince molayı otomatik başlat", "Kapalıysa mola için sana sorar.", self.t_auto))
        self.add(rem)
        bud = Section("Günlük ekran bütçesi", "Aktif bilgisayar kullanımın için günlük bir üst sınır. %80'inde, dolunca ve aşınca nazikçe haber verir; "
                                              "yalnızca süreyi sayar, hiçbir içerik kaydetmez.")
        bud.add(setting_row("Ekran bütçesi", "Kapalıyken hiçbir şey sayılmaz ya da bildirilmez.", self.t_budget))
        bud.add(setting_row("Hafta içi", "", self.s_wd))
        bud.add(setting_row("Hafta sonu", "", self.s_we))
        bud.add(self.budget_today)
        self.add(bud)
        self._build_corner(ctx)
        self._build_parked(ctx)
        win = Section("Windows odak modu", "Windows'un Rahatsız Etme/Odak modu dışarıdan güvenle açılıp kapatılamıyor; bu yüzden Pera onu kendisi açmaz. "
                                           "Odak oturumu sırasında Pera kendi hatırlatmalarını zaten susturur. Windows'ta da sessizlik istersen "
                                           "Rahatsız Etme'yi ayarlardan elle açabilirsin.")
        win.add(hbox(button("Windows bildirim ayarlarını aç", "", lambda: ctx.controller.open_windows_notification_settings()), None, spacing=8))
        self.add(win)
        self.add(label("Kısayol: Ctrl + Alt + P ile odağı başlatabilir veya durdurabilirsin.", "small"))
        self.finish()

    # -- Odak Köşesi (köşe penceresi) ------------------------------------------------------------------
    def _build_corner(self, ctx) -> None:
        c = ctx.settings.get("corner")
        sec = Section("Odak Köşesi", "Odak ya da mola sırasında ekranın köşesinde, her şeyin üstünde duran küçük pencere. "
                                     "Sürükleyip başka bir köşeye bırakırsan en yakın köşeye yapışır. Tam ekran uygulamada ve gece kapanış kartı açıkken gizlenir.")
        self.c_enabled = Toggle(c["enabled"])
        self.c_enabled.toggled.connect(lambda on: ctx.controller.set_setting("corner", "enabled", on))
        sec.add(setting_row("Odak Köşesi açık", "Kapalıyken köşe penceresi hiç açılmaz.", self.c_enabled))
        self.c_corner = Chips([("Sağ alt", "br"), ("Sol alt", "bl"), ("Sağ üst", "tr"), ("Sol üst", "tl")], current=-1)
        self.c_corner.set_value(c["corner"])
        self.c_corner.changed.connect(lambda v: self._corner_set("corner", v, reset_margin=True))
        sec.add(label("Köşe", "small"))
        sec.add(self.c_corner)
        self.c_size = Chips([("Otomatik", "auto"), ("Mini", "mini"), ("Normal", "normal")], current=-1)
        self.c_size.set_value(c["size"])
        self.c_size.changed.connect(lambda v: self._corner_set("size", v))
        sec.add(label("Boyut (otomatik: odakta normal, molada mola görünümü)", "small"))
        sec.add(self.c_size)
        self.c_toggles = {}
        for key, title, hint in (("pinned", "Hep açık kalsın", "Odak ya da mola yokken de küçük boşta görünümüyle durur."),
                                 ("hide_time", "Süreyi gizle", "Yalnızca ince ilerleme çubuğu görünür."),
                                 ("fade_idle", "Boşta saydamlaş", "4 saniye fare etkileşimi olmazsa yarı saydam olur."),
                                 ("sound", "Bitiş sesi", "Odak ya da mola bitince yumuşak bir ton çalar. Uyku bölgesinde ve sunumda çalmaz."),
                                 ("quotes", "Molada söz göster", "Molada 2 dakikada bir değişen bir söz."),
                                 ("breath", "Molada nefes dairesi", "4 saniye al, 6 saniye ver.")):
            t = Toggle(c[key])
            t.toggled.connect(lambda on, k=key: ctx.controller.set_setting("corner", k, on))
            self.c_toggles[key] = t
            sec.add(setting_row(title, hint, t))
        self.c_parked = self._spin(c["show_parked"], 0, 5, " satır")
        self.c_parked.valueChanged.connect(lambda v: ctx.controller.set_setting("corner", "show_parked", int(v)))
        sec.add(setting_row("Molada gösterilen \"aklıma takılan\"", "Mola penceresinde en çok kaç not görünsün (0 = hiç).", self.c_parked))
        sec.add(hbox(button("Köşeyi sıfırla (sağ alt)", "", self._corner_reset), None, spacing=8))
        self.add(sec)

    def _corner_set(self, key: str, value, reset_margin: bool = False) -> None:
        self.ctx.controller.set_setting("corner", key, value)
        if reset_margin:                          # köşe seçilince mesafe varsayılana döner (16, 16)
            self.ctx.controller.set_setting("corner", "margin_x", 16)
            self.ctx.controller.set_setting("corner", "margin_y", 16)

    def _corner_reset(self) -> None:
        for key, value in (("corner", "br"), ("margin_x", 16), ("margin_y", 16), ("monitor", None)):
            self.ctx.controller.set_setting("corner", key, value)
        self._sync_corner()

    def _sync_corner(self) -> None:
        c = self.ctx.settings.get("corner")
        if self.c_corner.current_value() != c["corner"]:
            self.c_corner.set_value(c["corner"])
        if self.c_size.current_value() != c["size"]:
            self.c_size.set_value(c["size"])
        for key, t in self.c_toggles.items():
            if t.isChecked() != c[key]:
                t.blockSignals(True); t.setChecked(c[key]); t.blockSignals(False)

    # -- Aklıma takılanlar --------------------------------------------------------------------------------
    def _build_parked(self, ctx) -> None:
        sec = Section("Aklıma takılanlar", "Odakta dikkatini dağıtan şeyi buraya yaz, molada köşe penceresinde görürsün. "
                                           f"En çok {PARKED_MAX} not, her biri en çok 90 karakter. Yalnızca bu bilgisayarda kalır; günlüğe, dışa aktarmaya ve özete girmez.")
        self.p_entry = QLineEdit()
        self.p_entry.setMaxLength(90)
        self.p_entry.setPlaceholderText("Aklına takılan? Yaz, Enter'a bas")
        self.p_entry.returnPressed.connect(self._parked_add)
        sec.add(self.p_entry)
        self.p_notice = label("", "small", wrap=True)
        self.p_notice.hide()
        sec.add(self.p_notice)
        self.p_rows = QVBoxLayout()
        self.p_rows.setSpacing(4)
        sec.add(self.p_rows)
        self._p_sig = None
        self.add(sec)
        self._parked_render()

    def _parked_add(self) -> None:
        text = self.p_entry.text().strip()
        if not text:
            return
        try:
            self.ctx.store.parked_add(text, to_epoch(self.ctx.now()))
        except ParkedFull as exc:
            self.p_notice.setText(str(exc))          # dolu: reddedilir ve kullanıcıya söylenir
            self.p_notice.show()
            return
        except ValueError:
            return
        self.p_notice.hide()
        self.p_entry.clear()
        self._parked_render()

    def _parked_render(self) -> None:
        items = self.ctx.store.parked_list()
        sig = [(p["id"], p["text"]) for p in items]
        if sig == self._p_sig:
            return
        self._p_sig = sig
        clear_layout(self.p_rows)
        for p in items:
            row = QHBoxLayout()
            row.setSpacing(8)
            row.addWidget(label("· " + p["text"], "", wrap=True), 1)
            to_task = button("Göreve çevir", "ghost")
            to_task.clicked.connect(lambda _c=False, pid=p["id"]: self._parked_to_task(pid))
            rm = button("Sil", "ghost")
            rm.clicked.connect(lambda _c=False, pid=p["id"]: self._parked_delete(pid))
            row.addWidget(to_task)
            row.addWidget(rm)
            self.p_rows.addLayout(row)
        if not items:
            self.p_rows.addWidget(label("Şimdilik not yok.", "small"))

    def _parked_to_task(self, parked_id: int) -> None:
        self.ctx.store.parked_to_task(parked_id, to_epoch(self.ctx.now()))
        self._parked_render()

    def _parked_delete(self, parked_id: int) -> None:
        self.ctx.store.parked_delete(parked_id)
        self._parked_render()

    @staticmethod
    def _spin(value: int, lo: int, hi: int, suffix: str) -> QSpinBox:
        s = QSpinBox()
        s.setRange(lo, hi)
        s.setValue(value)
        s.setSuffix(suffix)
        s.setFixedWidth(96)
        return s

    def _breaklen_toggled(self, on: bool) -> None:
        self.ctx.controller.set_setting("focus", "break_auto_len", on)
        self.s_bman.setEnabled(on)
        self._update_break_info()

    def _break_setting(self, key: str, value: int) -> None:
        """Mola sınırı/elle süre yazıldı: kaydet, doğrulanmış değerleri kutulara geri yaz, kullanıcıya sonucu söyle."""
        self.ctx.controller.set_setting("focus", key, int(value))
        cfg = self.ctx.settings.get("focus")
        for box, name in ((self.s_blo, "break_min_lo"), (self.s_bhi, "break_min_hi"), (self.s_bman, "break_manual_min")):
            if box.value() != cfg[name]:
                box.blockSignals(True)
                box.setValue(cfg[name])
                box.blockSignals(False)
        manual = cfg["break_manual_min"]
        if key == "break_manual_min" and manual > 0 and cfg["break_auto_len"]:
            used = break_minutes(self.custom.value(), cfg)
            self.break_note.setText(f"Mola {used} dk olarak ayarlandı." + (f" (Sınırlar {cfg['break_min_lo']}–{cfg['break_min_hi']} dk.)" if used != manual else ""))
        else:
            self.break_note.setText("")
        self._update_break_info()

    def _update_break_info(self) -> None:
        cfg = self.ctx.settings.get("focus")
        if cfg["break_auto_len"]:
            short = break_minutes(self.custom.value(), cfg)
            long = break_minutes(self.custom.value(), cfg, long_break=True)
            how = "elle yazdığın süre" if cfg["break_manual_min"] > 0 else "odak süresine göre otomatik"
            self.break_info.setText(f"Mola: {short} dk, uzun mola: {long} dk ({how}).")
        else:
            self.break_info.setText(f"Mola: {cfg['short_break_min']} dk, uzun mola: {cfg['long_break_min']} dk (ayarlardaki sabit süre).")

    def _preset(self, value) -> None:
        self.custom.setVisible(value == 0)
        if value:
            self.ctx.controller.set_setting("focus", "focus_min", int(value))
            self.custom.setValue(int(value))
        self._update_break_info()

    def _start(self) -> None:
        self.ctx.controller.start_focus(self.custom.value(), self.purpose.text().strip())

    def refresh(self, force: bool = False) -> None:
        ctx = self.ctx
        now = ctx.now()
        ts = to_epoch(now)
        f = ctx.brain.focus
        if f.running:
            rem = f.remaining(ts)
            self.ring.set_state(f.progress(ts), f.state.kind, f"{rem // 60:02d}:{rem % 60:02d}",
                                "odak" if f.state.kind == "focus" else "mola")
        else:
            mins = ctx.settings.get("focus", "focus_min")
            self.ring.set_state(0.0, "idle", f"{mins:02d}:00", "hazır")
        self.btn_start.setVisible(not f.running)
        self.btn_break.setVisible(not f.running)
        self.btn_stop.setVisible(f.running)
        week = garden.week_pears(ctx.store, now.date())
        clean = ctx.brain.clean_nights(now)
        self.garden.set_days([(_DAY_NAMES[d.weekday()], n) for d, n in week], [bool(clean.get(d)) for d, _n in week])
        self._update_break_info()
        self._sync_corner()
        self._parked_render()
        sc = ctx.brain.screen_today(now)
        self.budget_today.setText(f"Bugün ekran: {fmt_duration(sc['used_s'])} / {fmt_duration(sc['limit_s'])}"
                                  if ctx.settings.get("budget", "enabled") else "")
        minutes = garden.focus_minutes_for_day(ctx.store, now.date())
        today_n = week[-1][1]
        stats = ctx.brain.break_stats(now.date())
        breaks = ""
        if stats["verified"] or stats["unverified"]:
            breaks = f" Mola: {stats['verified']} gerçekten alındı, {stats['unverified']} ekran başında geçti."
        self.today.setText(f"Bugün {today_n} oturum tamamlandı, toplam {fmt_duration(minutes * 60)} odak.{breaks}")
        recent = ctx.store.focus_rows(ts - 7 * 86400, ts + 1)
        latest = next((r for r in reversed(recent) if r.get("kind") == "focus" and r.get("status") == "completed"), None)
        if latest and (latest.get("purpose") or latest.get("reflection")):
            pieces = []
            if latest.get("purpose"):
                pieces.append("Amaç: " + latest["purpose"])
            if latest.get("reflection"):
                pieces.append("Sonunda: " + latest["reflection"])
            self.last_session.setText("Son odak · " + "  |  ".join(pieces))
        else:
            self.last_session.setText("Odak bitince ne yaptığını tek satırda kaydedebilirsin; tamamen isteğe bağlı.")
