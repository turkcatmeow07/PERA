from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QSpinBox, QVBoxLayout

from ...core import garden
from ...core.clock import fmt_duration, fmt_hhmm, from_epoch, to_epoch
from ...core.focus import break_minutes
from ...core import focusstats
from ...core.session import plan_session, preview_text
from ...core import sessionclock
from ...core.navmap import PAGE_TABS
from ...core.cornerview import format_clock
from ...core.store import PARKED_MAX, ParkedFull
from ..inputs import Chips
from ..widgets import GardenView, PlanStrip, Ring, Section, TabHost, Toggle, button, hbox, label, setting_row, vbox, wrap
from .common import Page, clear_layout, page_header

_DAY_NAMES = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]


TABS = PAGE_TABS["focus"]


class FocusPage(Page):
    title = "Odak"

    def __init__(self, ctx):
        super().__init__(ctx)
        self._target = None                     # sekme panellerine yönlendirme: `add` seçili panele ekler
        cfg = ctx.settings.get("focus")
        self.ring = Ring(210)
        self.purpose = QLineEdit()
        self.purpose.setPlaceholderText("Bu odak oturumunda neyi tamamlayacaksın? (isteğe bağlı)")
        self.purpose.setMaxLength(140)
        self.btn_start = button("Odağı başlat", "primary", self._start)
        self.btn_break = button("Mola başlat", "", lambda: ctx.controller.start_break())
        self.btn_stop = button("Durdur", "ghost", lambda: ctx.controller.stop_focus())
        self.btn_skip = button("Hareket molasını atla", "ghost", lambda: ctx.controller.skip_move_break())
        self.btn_distract = button("Dağıldım", "ghost", self._distracted)
        self.distract_info = label("", "small", wrap=True)
        self.resume_label = label("", "dusk", wrap=True)           # "Kaldığın yer": son oturumun kapanış notu (T7.3)
        self._start_timer = focusstats.StartTimer()                # amaca ilk yazma -> Başlat süresi (T7.1)
        self.purpose.textChanged.connect(lambda text: self._start_timer.text_changed(to_epoch(ctx.now()), text))
        self.presets = Chips([("25 dk", 25), ("45 dk", 45), ("50 dk", 50), ("60 dk", 60), ("90 dk", 90), ("Özel", 0)],
                             current={25: 0, 45: 1, 50: 2, 60: 3, 90: 4}.get(ctx.brain.effective_focus_min(), 5))   # gün tipi açıksa onun süresi (T10.1)
        self.break_info = label("", "small", wrap=True)
        self.session_info = label("", "small", wrap=True)
        self.custom = QSpinBox()
        self.custom.setRange(5, 180)
        self.custom.setValue(ctx.brain.effective_focus_min())
        self.custom.setSuffix(" dk")
        self.custom.setFixedWidth(96)
        self.custom.setVisible(self.presets.value() == 0)
        self.custom.valueChanged.connect(lambda _v: self._update_break_info())
        self.presets.changed.connect(self._preset)
        self.custom.valueChanged.connect(lambda v: ctx.controller.set_setting("focus", "focus_min", v))
        left = vbox(self.ring, self.resume_label, self.purpose,
                    hbox(self.btn_start, self.btn_break, self.btn_stop, self.btn_skip, self.btn_distract, spacing=8),
                    self.distract_info, self.presets, self.custom, self.session_info, self.break_info, spacing=14)
        self.today = label("", "muted", wrap=True)
        self.last_session = label("", "small", wrap=True)
        self.week_stats = label("", "small", wrap=True)
        sec_today = Section("Bugün", "Tamamlanan odak oturumları armut olarak birikir. Yarım kalan hiçbir şeyi silmez.")
        self.garden = GardenView()
        sec_today.add(self.garden)
        sec_today.add(self.today)
        sec_today.add(self.last_session)
        sec_today.add(self.week_stats)
        self.add(page_header("Odak", "Odak oturumu başlat, araya hareket molası koy, mola ve köşe pencere ayarlarını yap."))
        self.tabs = TabHost(TABS)
        self.add(self.tabs)
        self._target = self.tabs.panel(0)
        self.add(hbox(wrap(left), wrap(vbox(sec_today)), spacing=44))
        self._build_parked(ctx)
        self._target = self.tabs.panel(1)
        self._build_session(ctx)
        self._target = self.tabs.panel(2)
        brk = Section("Mola süreleri", "Odak bittikten sonra gelen mola. Blok arası kısa mola ayrıdır: Hareket molası sekmesi. "
                      "Hatırlatmalar (göz, su, yürüyüş) Ayarlar sayfasındadır.")
        cfg = ctx.settings.get("focus")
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
        self.t_auto.toggled.connect(lambda on: ctx.controller.set_setting("focus", "auto_break", on))
        brk.add(setting_row("Mola süresini odak süresinden hesapla", "Hazır tablo: 25 dk odak → 5, 45 → 15, 50 → 10, 60 → 15, 90 → 15 dk mola. "
                            "Tabloda olmayan (özel) süreler dörtte bir kuralıyla hesaplanır. Sonuç her zaman alt ve üst sınırın içinde kalır.",
                            self.t_breaklen))
        brk.add(setting_row("Mola alt sınırı", "Otomatik mola bundan kısa olmaz.", self.s_blo))
        brk.add(setting_row("Mola üst sınırı", "Otomatik mola bundan uzun olmaz. Alt sınırdan küçük yazılırsa alt sınıra eşitlenir.", self.s_bhi))
        brk.add(setting_row("Mola süresi (elle)", "Otomatik yerine kendi mola sürenle çalışmak istersen yaz. Sınırların dışındaysa sınıra çekilir. "
                            "Uzun mola bunun 3 katıdır (en çok 30 dk).", self.s_bman))
        brk.add(self.break_note)
        brk.add(setting_row("Odak bitince molayı otomatik başlat", "Kapalıysa mola için sana sorar.", self.t_auto))
        self.add(brk)
        self._build_corner(ctx)
        self._target = self.tabs.panel(0)
        self.add(label("Kısayol: Ctrl + Alt + P ile odağı başlatabilir veya durdurabilirsin.", "small"))
        self._target = None
        self.finish()

    def add(self, item) -> None:
        if getattr(self, "_target", None) is not None:
            self._target.add(item)
        else:
            super().add(item)

    def open_tab(self, name: str) -> bool:
        """Derin bağlantı: sekmeyi adıyla açar (arama, \"Değiştir →\" bağlantıları)."""
        return self.tabs.select_name(name)

    # -- Oturum modu (hareket molası) ---------------------------------------------------------------------
    def _build_session(self, ctx) -> None:
        cfg = ctx.settings.get("focus")
        sec = Section("Hareket molası", "Uzun odağı kısa kalk-yürü molalarıyla bloklara böler. Ana sayaç toplam çalışma süresini sayar; "
                      "hareket molasında durur ve mola bitince kaldığı yerden sürer. Amaç dersi bölmek değil, hareket etmek.")
        self.t_move = Toggle(cfg["move_break"])
        self.s_mblock = self._spin(cfg["move_block_min"], 15, 45, " dk")
        self.s_mlen = self._spin(cfg["move_break_min"], 0, 10, " dk")
        self.s_mlen.setSpecialValueText("Otomatik")                # 0 = otomatik (2 ya da 5 dk)
        self.s_mlight = self._spin(cfg["move_light_upto_min"], 15, 120, " dk")
        self.t_move.toggled.connect(lambda on: self._move_setting("move_break", bool(on)))
        self.s_mblock.valueChanged.connect(lambda v: self._move_setting("move_block_min", int(v)))
        self.s_mlen.valueChanged.connect(lambda v: self._move_setting("move_break_min", int(v)))
        self.s_mlight.valueChanged.connect(lambda v: self._move_setting("move_light_upto_min", int(v)))
        sec.add(setting_row("Hareket molası", "Her blok arasında kısa kalk-yürü molası. Kapatmak senin kararın.", self.t_move))
        self.plan_strip = PlanStrip()
        self.move_preview = label("", "small", wrap=True)
        sec.add(self.plan_strip)
        sec.add(self.move_preview)
        sec.add(setting_row("Blok süresi", "Hedef çalışma bloğu (15–45 dk).", self.s_mblock))
        sec.add(setting_row("Hareket molası süresi", "Otomatik: toplam süre kısaysa 2 dk, uzunsa 5 dk. İstersen kendin yaz (1–10 dk).", self.s_mlen))
        sec.add(setting_row("Hafif mola sınırı", "Toplam odak bu süreye kadarsa hareket molası 2 dk olur.", self.s_mlight))
        self.add(sec)
        warn = Section("Uyarılar", "Hareket molasından önce kart ya da pencere açılmaz; yalnızca köşe penceresindeki satır yumuşakça belirir ve kısa, alçak bir ses çalar. "
                       "Sunumda ve uyku saatinde ses çalmaz.")
        self.t_warn5 = Toggle(cfg["move_warn_5"])
        self.t_warn1 = Toggle(cfg["move_warn_1"])
        self.t_warnsound = Toggle(cfg["move_warn_sound"])
        for toggle, key in ((self.t_warn5, "move_warn_5"), (self.t_warn1, "move_warn_1"), (self.t_warnsound, "move_warn_sound")):
            toggle.toggled.connect(lambda on, k=key: ctx.controller.set_setting("focus", k, bool(on)))
        warn.add(setting_row("Son 5 dakika", "Tek yumuşak ton.", wrap(hbox(button("Dinle", "ghost", lambda: ctx.controller.preview_move_alert(300)), self.t_warn5, spacing=10))))
        warn.add(setting_row("Son 1 dakika", "İki kısa ton.", wrap(hbox(button("Dinle", "ghost", lambda: ctx.controller.preview_move_alert(60)), self.t_warn1, spacing=10))))
        warn.add(setting_row("Uyarı sesi", "Kapalıysa uyarılar yalnızca köşe penceresinde görünür.", self.t_warnsound))
        warn.add(label("Pera hareketi ölçemez; hareket molası bir öneridir. Süreler ayarlanabilir varsayılandır, tıbbi bir kural değildir.", "small", wrap=True))
        self.add(warn)

    def _move_setting(self, key: str, value) -> None:
        self.ctx.controller.set_setting("focus", key, value)
        self._update_move_preview()

    def _update_move_preview(self) -> None:
        if not hasattr(self, "move_preview"):
            return                      # sayfa kurulurken ayar kutuları henüz yok
        cfg = self.ctx.settings.get("focus")
        for box, name in ((self.s_mblock, "move_block_min"), (self.s_mlen, "move_break_min"), (self.s_mlight, "move_light_upto_min")):
            box.setEnabled(cfg["move_break"])
        plan = plan_session(self.custom.value(), cfg)
        self.plan_strip.set_plan(plan)
        example = plan_session(90, cfg)
        self.move_preview.setText(f"Seçili süre ({self.custom.value()} dk): {preview_text(plan)}\nÖrnek, 90 dk: {preview_text(example)}")
        for toggle in (self.t_warn5, self.t_warn1):
            toggle.setEnabled(cfg["move_break"])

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
                                 ("quotes_focus", "Odakta söz göster", "Odakta 5 dakikada bir değişen kısa bir söz (normal boyutta, süre gizli değilken). Hareketi azalt açıksa oturum boyunca sabit kalır."),
                                 ("breath", "Molada nefes dairesi", "Seçtiğin nefes düzenine göre; hareketi azalt açıksa sabit durur."),
                                 ("night_breath", "Kapanış kartında nefes önerisi", "Gece kapanış önerisi kartının altına bir satır eklenir; kartın süresi ve düğmeleri değişmez.")):
            t = Toggle(c[key])
            t.toggled.connect(lambda on, k=key: ctx.controller.set_setting("corner", k, on))
            self.c_toggles[key] = t
            sec.add(setting_row(title, hint, t))
        self.c_pattern = Chips([("4 al, 6 ver", "4-6"), ("4 al, 7 tut, 8 ver", "4-7-8")], current=-1)
        self.c_pattern.set_value(c["breath_pattern"])
        self.c_pattern.changed.connect(lambda v: ctx.controller.set_setting("corner", "breath_pattern", v))
        sec.add(label("Nefes düzeni (molada nefes dairesi açıkken). 4-7-8'in üstünlüğüne dair güçlü kanıt yok; başın dönerse bırak.", "small", wrap=True))
        sec.add(self.c_pattern)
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
        if self.c_pattern.current_value() != c["breath_pattern"]:
            self.c_pattern.set_value(c["breath_pattern"])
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
        self._update_move_preview()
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
        text = self.purpose.text().strip()
        delay = self._start_timer.started(to_epoch(self.ctx.now()), text)       # amaç boşsa ölçülmez
        self.ctx.controller.start_focus(self.custom.value(), text, delay)

    def _distracted(self) -> None:
        """"Dağıldım": tek dokunuş, kullanıcının beyanı. Geri bildirim sakin ve suçlamaz."""
        count = self.ctx.controller.record_distraction()
        if count:
            self.distract_info.setText(focusstats.distract_ack(count))

    def refresh(self, force: bool = False) -> None:
        ctx = self.ctx
        now = ctx.now()
        ts = to_epoch(now)
        f = ctx.brain.focus
        if f.running:
            rem = f.remaining(ts)
            st = f.state
            clock = f.clock(ts)
            caption = "odak" if st.kind == "focus" else ("hareket" if st.move else "mola")
            progress = f.progress(ts)
            if clock is not None and st.kind == "focus":          # ana sayaç: kalan net çalışma süresi (K-40)
                rem, progress = clock.net_remaining_s, clock.progress
            self.ring.set_state(progress, st.kind, f"{rem // 60:02d}:{rem % 60:02d}", caption)
            if clock is None:
                self.session_info.setText("")
            elif st.move:
                self.session_info.setText(f"Hareket molası · {sessionclock.sub_line(clock, format_clock)}. Kalk, yürü, su iç.")
            else:
                end = fmt_hhmm(from_epoch(ts + clock.focus_end_in_s))
                self.session_info.setText(f"Blok {st.block_index + 1}/{st.block_total} · {sessionclock.sub_line(clock, format_clock)} · "
                                          f"Bitiş ≈ {end} (hareket molaları dahil)")
        else:
            mins = self.custom.value()
            self.ring.set_state(0.0, "idle", f"{mins:02d}:00", "hazır")
            self.session_info.setText(ctx.brain.anchor_hint(now))
        self.btn_start.setVisible(not f.running)
        self.btn_break.setVisible(not f.running)
        self.btn_stop.setVisible(f.running)
        self.btn_skip.setVisible(f.running and f.state.move)
        self.btn_distract.setVisible(f.running and f.state.kind == "focus")
        if not (f.running and f.state.kind == "focus"):
            self.distract_info.setText("")
        if not f.running:
            self.session_info.setText("")
        week = garden.week_pears(ctx.store, now.date())
        clean = ctx.brain.clean_nights(now)
        self.garden.set_days([(_DAY_NAMES[d.weekday()], n) for d, n in week], [bool(clean.get(d)) for d, _n in week])
        self._update_break_info()
        self._sync_corner()
        self._parked_render()
        minutes = garden.focus_minutes_for_day(ctx.store, now.date())
        today_n = week[-1][1]
        stats = ctx.brain.break_stats(now.date())
        breaks = ""
        if stats["verified"] or stats["unverified"]:
            breaks = f" Mola: {stats['verified']} gerçekten alındı, {stats['unverified']} ekran başında geçti."
        self.today.setText(f"Bugün {today_n} oturum tamamlandı, toplam {fmt_duration(minutes * 60)} odak.{breaks}")
        recent = ctx.store.focus_rows(ts - 7 * 86400, ts + 1)
        week_lines = [focusstats.planning_line(focusstats.planning_avg_s(recent)),
                      focusstats.uninterrupted_line(focusstats.uninterrupted_summary(recent))]
        self.week_stats.setText("Son 7 gün · " + " ".join(x for x in week_lines if x) if any(week_lines) else "")
        latest_note = ctx.store.latest_reflection(ts - focusstats.RESUME_NOTE_MAX_AGE_S)
        note = (focusstats.resume_note(latest_note, ts, ctx.store.focus_rows(latest_note["ts"], ts + 1))
                if latest_note else None)
        self.resume_label.setText(f"Kaldığın yer: {note}" if note and not f.running else "")
        self.resume_label.setVisible(bool(note) and not f.running)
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
