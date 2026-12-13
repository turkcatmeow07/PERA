"""Açılır kutular: gerekçe, susturma, erteleme, kapanış, çıkış ve ilk kurulum."""
from __future__ import annotations

import datetime as dt

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (QCheckBox, QHBoxLayout, QLineEdit, QRadioButton, QSpinBox, QStackedWidget, QVBoxLayout, QWidget)

from ..activity import winapi
from ..brand import APP_NAME
from ..core import sleepplan
from ..core.cornerview import night_breath_hint
from ..core.clock import fmt_hhmm, parse_hhmm
from ..core.snooze import EXIT_MIN_REASON_CHARS
from .frame import Sheet
from .inputs import Chips, ReasonBox, TimeBox
from .widgets import button, hbox, label


def _buttons(*items) -> QHBoxLayout:
    return hbox(None, *items, spacing=10)


class ReasonDialog(Sheet):
    """Tek amaçlı gerekçe isteyen kutu (ayar kapatma vb.). Doğrulama gizlidir."""

    def __init__(self, title: str, message: str, confirm: str, min_chars: int, danger: bool = False, parent=None):
        super().__init__(title, 480, parent=parent)
        self.root.addWidget(label(message, "muted", wrap=True))
        self.box = ReasonBox(min_chars)
        self.root.addWidget(self.box)
        self.error = label("", "warn", wrap=True)
        self.root.addWidget(self.error)
        self.ok = button(confirm, "danger" if danger else "primary")
        self.ok.setEnabled(self.box.valid())
        self.box.validity_changed.connect(self.ok.setEnabled)
        cancel = button("Vazgeç", "ghost")
        cancel.clicked.connect(self.reject)
        self.ok.clicked.connect(self._submit)
        self.root.addLayout(_buttons(cancel, self.ok))

    def _submit(self) -> None:
        ok, message = self.box.check()
        if not ok:
            self.error.setText(message)
            return
        self.accept()

    @property
    def reason(self) -> str:
        return self.box.text()


class SnoozeDialog(Sheet):
    def __init__(self, brain, now: dt.datetime, parent=None):
        super().__init__("Hatırlatmaları sustur", 500, parent=parent)
        self.brain, self.now = brain, now
        self.until: dt.datetime | None = None
        self.root.addWidget(label("Bu sürede gece, mola ve su hatırlatmaları gelmez. En geç kapanış saati yine de çalışır.",
                                  "muted", wrap=True))
        self.chips = Chips([("15 dk", 15), ("30 dk", 30), ("1 saat", 60), ("2 saat", 120), ("Bugünlük", "today"),
                            ("Özel", "custom")], current=1)
        self.root.addWidget(self.chips)
        self.custom = QSpinBox()
        self.custom.setRange(1, 480)
        self.custom.setValue(45)
        self.custom.setSuffix(" dakika")
        self.custom.setFixedWidth(150)
        self.custom.setVisible(False)
        self.root.addWidget(self.custom)
        self.today_note = label("", "small", wrap=True)
        self.today_note.setVisible(False)
        self.root.addWidget(self.today_note)
        self.box = ReasonBox(brain.min_reason())
        self.root.addWidget(self.box)
        self.error = label("", "warn", wrap=True)
        self.root.addWidget(self.error)
        self.ok = button("Sustur", "primary")
        self.ok.setEnabled(self.box.valid())
        self.box.validity_changed.connect(self.ok.setEnabled)
        self.chips.changed.connect(self._chip_changed)
        cancel = button("Vazgeç", "ghost")
        cancel.clicked.connect(self.reject)
        self.ok.clicked.connect(self._submit)
        self.root.addLayout(_buttons(cancel, self.ok))
        self._chip_changed(self.chips.value())

    def _chip_changed(self, value) -> None:
        self.custom.setVisible(value == "custom")
        self.today_note.setVisible(value == "today")
        if value == "today":
            wake = parse_hhmm(brain_wake(self.brain))
            from ..core.snooze import next_wake_after
            self.today_note.setText(f"Yarın {fmt_hhmm(next_wake_after(self.now, wake))} uyanma saatine kadar sürer."
                                    if next_wake_after(self.now, wake).date() != self.now.date()
                                    else f"{fmt_hhmm(next_wake_after(self.now, wake))} uyanma saatine kadar sürer.")
        self.adjustSize()

    def _submit(self) -> None:
        value = self.chips.value()
        try:
            if value == "today":
                self.until = self.brain.snooze(self.now, "today", None, self.box.text())
            else:
                minutes = self.custom.value() if value == "custom" else int(value)
                self.until = self.brain.snooze(self.now, "minutes", minutes, self.box.text())
        except ValueError as exc:
            self.error.setText(str(exc))
            return
        self.accept()


def brain_wake(brain) -> str:
    return brain.settings.get("sleep", "wake")


class PostponeDialog(Sheet):
    def __init__(self, brain, now: dt.datetime, parent=None):
        super().__init__("Kapanışı ertele", 500, parent=parent)
        self.brain, self.now = brain, now
        info = brain.night_info(now)
        self.options = sleepplan.postpone_options(now, info.night)
        self.root.addWidget(label(
            f"Zorunlu kapanış {fmt_hhmm(info.latest)}; ertelenebilecek son an bu, sonrası yok.", "muted", wrap=True))
        self.chips = Chips([(o.label, o.until) for o in self.options]) if self.options else None
        if self.chips:
            self.root.addWidget(self.chips)
        else:
            self.root.addWidget(label("Ertelenebilecek zaman kalmadı.", "warn"))
        self.box = ReasonBox(brain.min_reason())
        self.root.addWidget(self.box)
        self.error = label("", "warn", wrap=True)
        self.root.addWidget(self.error)
        self.ok = button("Ertele", "primary")
        self.ok.setEnabled(bool(self.options) and self.box.valid())
        self.box.validity_changed.connect(lambda ok: self.ok.setEnabled(bool(self.options) and ok))
        cancel = button("Vazgeç", "ghost")
        cancel.clicked.connect(self.reject)
        self.ok.clicked.connect(self._submit)
        self.root.addLayout(_buttons(cancel, self.ok))

    def _submit(self) -> None:
        if not self.chips:
            return
        until = self.chips.value()
        try:
            self.brain.postpone_shutdown(self.now, until, self.box.text())
        except ValueError as exc:
            self.error.setText(str(exc))
            return
        self.accept()


class ShutdownDialog(Sheet):
    """Kapanış önerisi (offer) ya da en geç kapanış geri sayımı (deadline)."""

    def __init__(self, brain, data: dict, parent=None):
        super().__init__("", 500, parent=parent)
        self.brain, self.data = brain, data
        self.mode = data["mode"]
        self.result_action = "dismiss"
        self.countdown = int(data["countdown_s"])
        self.remaining = self.countdown
        self._shutdown_started = False
        self._ticker = QTimer(self)
        self._ticker.setInterval(1000)
        self._ticker.timeout.connect(self._tick)
        self.root.addWidget(label(data["title"], "h1"))
        self.root.addWidget(label(data["body"], "muted", wrap=True))
        ccfg = brain.settings.get("corner")
        if self.mode == "offer" and ccfg.get("night_breath", True):          # isteğe bağlı nefes önerisi (T6.2); kart davranışı değişmez
            self.root.addWidget(label(night_breath_hint(ccfg.get("breath_pattern", "4-6")), "small", wrap=True))
        self.checks: list[QCheckBox] = []
        state = brain.night_state(brain.night_info().night)
        if data["checklist"]:
            self.root.addSpacing(4)
            for item in data["checklist"]:
                cb = QCheckBox(item)
                cb.setChecked(item in state["checked"])
                cb.toggled.connect(lambda on, text=item: self.brain.toggle_checked(brain.clock(), text, on))
                self.checks.append(cb)
                self.root.addWidget(cb)
        self.status = label("", "dusk", wrap=True)
        self.root.addWidget(self.status)
        self.btn_now = button("Şimdi kapat", "primary")
        self.btn_postpone = button("Ertele", "")
        self.btn_snooze = button("Sustur", "ghost")
        self.btn_abort = button("Vazgeç", "")
        self.btn_cancel_night = button("Bu geceyi iptal et", "danger")
        self.btn_now.clicked.connect(self._start_shutdown)
        self.btn_postpone.clicked.connect(self._postpone)
        self.btn_snooze.clicked.connect(self._snooze)
        self.btn_abort.clicked.connect(self._abort)
        self.btn_cancel_night.clicked.connect(self._emergency)
        self.row = QHBoxLayout()
        self.row.setSpacing(10)
        self.root.addLayout(self.row)
        self._show_buttons()
        # At the latest bedtime boundary the user still chooses whether to shut down.
        # Never initiate an OS shutdown just because the app launched or a timer fired.

    def _show_buttons(self, counting: bool = False) -> None:
        while self.row.count():
            item = self.row.takeAt(0)
            if item.widget():
                item.widget().hide()
        self.row.addStretch(1)
        if counting:
            widgets = [self.btn_cancel_night] if self.mode == "deadline" else [self.btn_abort]
        elif self.mode == "deadline":
            widgets = [self.btn_cancel_night, self.btn_now]
        else:
            widgets = [self.btn_snooze]
            if self.data["options"]:
                widgets.append(self.btn_postpone)
            widgets.append(self.btn_now)
        for w in widgets:
            self.row.addWidget(w)
            w.show()

    def _start_shutdown(self) -> None:
        if self._shutdown_started:
            return
        ok = winapi.shutdown_start(self.countdown, "Pera: gece rutini kapanışı")
        if not ok and winapi.IS_WINDOWS:
            self.status.setText("Kapatma başlatılamadı. Bilgisayarı elle kapatabilirsin.")
            return
        self._shutdown_started = True
        self.brain.record_shutdown(self.brain.clock())
        self.remaining = self.countdown
        self._show_buttons(counting=True)
        self._update_status()
        self._ticker.start()

    def _update_status(self) -> None:
        if not winapi.IS_WINDOWS:
            self.status.setText("Önizleme: kapatma yalnızca Windows'ta çalışır.")
        else:
            self.status.setText(f"{self.remaining} saniye içinde kapanıyor. Kaydedilmemiş işler korunur; Windows sana soracaktır.")

    def _tick(self) -> None:
        self.remaining -= 1
        if self.remaining <= 0:
            self._ticker.stop()
            self.status.setText("Kapanıyor…")
            return
        self._update_status()

    def _abort(self) -> None:
        self._ticker.stop()
        if self._shutdown_started:
            winapi.shutdown_abort()
            self._shutdown_started = False
        self.status.setText("Kapatma durduruldu.")
        self._show_buttons()

    def _postpone(self) -> None:
        dlg = PostponeDialog(self.brain, self.brain.clock(), parent=self)
        if dlg.run(self):
            self.result_action = "postponed"
            self.accept()

    def _snooze(self) -> None:
        dlg = SnoozeDialog(self.brain, self.brain.clock(), parent=self)
        if dlg.run(self):
            self.result_action = "snoozed"
            self.accept()

    def _emergency(self) -> None:
        if self.mode == "deadline":
            self._ticker.stop()
        dlg = ReasonDialog("Bu geceyi iptal et",
                           "Uykunu kısaltabilecek bir durum için son çare. Gerekçen kaydedilir; bu gece başka kapanış gelmez.",
                           "İptal et", self.brain.min_reason(), danger=True, parent=self)
        if dlg.run(self):
            try:
                self.brain.emergency_cancel(self.brain.clock(), dlg.reason)
            except ValueError:
                return
            winapi.shutdown_abort()
            self._shutdown_started = False
            self.result_action = "cancelled"
            self.accept()
        elif self.mode == "deadline" and self.remaining > 0:
            self._ticker.start()

    def reject(self) -> None:
        # X/Esc always remains an emergency escape. If a countdown was started,
        # cancel the Windows shutdown request before closing the dialog.
        if self._shutdown_started:
            self._ticker.stop()
            winapi.shutdown_abort()
            self._shutdown_started = False
        super().reject()


class ExitDialog(Sheet):
    """Pera'dan çıkış: her zaman gerekçe + bekleme süresi. Zorunlu kapanış bölgesinde çıkış yok."""

    WAIT_S = 8

    def __init__(self, brain, now: dt.datetime, parent=None, uninstall: bool = False, cleanup: bool = False):
        uninstall = uninstall or cleanup
        super().__init__("Pera'yı temizle" if cleanup else ("Pera'yı kaldır" if uninstall else "Pera'dan çık"), 500, parent=parent)
        self.cleanup = cleanup
        self.brain, self.now, self.uninstall = brain, now, uninstall
        verb = "kaldırmak" if uninstall else "çıkmak"
        self.blocked = brain.exit_locked(now) or (uninstall and brain.hard_zone(now))
        self._wait = self.WAIT_S
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._countdown)
        if self.blocked:
            self.root.addWidget(label("Uyku saati yaklaşıyor ya da başladı. Pera şu an " + ("kaldırılamaz" if uninstall else "kapatılamaz")
                                      + "; gece rutini devrede.", "muted", wrap=True))
            self.keep = button("Tamam", "primary")
            self.keep.clicked.connect(self.reject)
            self.root.addLayout(_buttons(self.keep))
            return
        info = brain.night_info(now)
        if cleanup:
            lines = ["Windows ile başlama kaydı ve gözcü görevi silinir, Pera kapanır; sonra klasörü silebilirsin. Ayarların, günlüğün ve kayıtların silinmez."]
        elif uninstall:
            lines = ["Pera bu bilgisayardan kaldırılır; hatırlatmalar ve gece kapanışı da biter. Ayarların, günlüğün ve kayıtların silinmez."]
        else:
            lines = ["Çıkarsan hatırlatmalar ve gece kapanışı bu oturum boyunca durur. Arka planda çalışmaya devam etmek daha iyi."]
        snooze = brain.store.snooze_active(int(now.timestamp()))
        if snooze:
            lines.append(f"Şu an {fmt_hhmm(dt.datetime.fromtimestamp(snooze['until_ts']))} saatine kadar susturulmuş durumdasın.")
        if info.status == "active":
            lines.append("Gece rutinin başladı; kapanış saatine yakınsın.")
        self.root.addWidget(label(" ".join(lines), "muted", wrap=True))
        self.root.addWidget(label(f"Neden {verb} istiyorsun?", "small"))
        self.box = ReasonBox(EXIT_MIN_REASON_CHARS)
        self.root.addWidget(self.box)
        self.error = label("", "warn", wrap=True)
        self.root.addWidget(self.error)
        self.keep = button("Vazgeç" if uninstall else "Arka planda çalışsın", "primary")
        self._quit_text = "Temizle" if cleanup else ("Kaldır" if uninstall else "Çık")
        self.quit = button(f"{self._quit_text} ({self._wait})", "danger")
        self.quit.setEnabled(False)
        self.keep.clicked.connect(self.reject)
        self.quit.clicked.connect(self._quit)
        self.root.addLayout(_buttons(self.quit, self.keep))
        self._timer.start()

    def _countdown(self) -> None:
        self._wait -= 1
        if self._wait <= 0:
            self._timer.stop()
            self.quit.setEnabled(True)
            self.quit.setText(self._quit_text)
        else:
            self.quit.setText(f"{self._quit_text} ({self._wait})")

    def _quit(self) -> None:
        if self.blocked:
            return
        try:
            self.brain.record_exit(self.brain.clock(), self.box.text())
        except ValueError as exc:
            self.error.setText(str(exc))
            return
        self.accept()


class ForcedShutdownDialog(Sheet):
    """En geç kapanış saati / uyku saatinde açılış. Geri sayım biter, Windows kapanır.

    Tek kaçış: haftalık hak (zorlu gerekçe) ya da hak bittiyse en zorlu gerekçeyle kısa ek süre.
    Gerekçe yazarken süre işlemeye devam eder; geçerli sebep yoksa bilgisayar kapanır.
    """
    granted = Signal(str)
    REASON_WINDOW_S = 300
    MAX_TRIES = 5

    def __init__(self, data: dict, brain=None, parent=None):
        super().__init__("", 520, parent=parent)
        self.setModal(False)
        self.brain = brain
        self.reasoning = False
        self._tries = 0
        self.heading = label(data["title"], "h1")
        self.body = label(data["body"], "muted", wrap=True)
        self.count = label("", "dusk", wrap=True)
        self.root.addWidget(self.heading)
        self.root.addWidget(self.body)
        self.root.addWidget(self.count)
        opts = brain.exception_options(brain.clock()) if brain else {"pass": False, "grace": False}
        self.kind = "pass" if opts["pass"] else ("grace" if opts["grace"] else "")
        self.btn_ex = None
        if self.kind:
            text = "Haftalık hakkımı kullan" if self.kind == "pass" else "Gerekçe sun (zor)"
            self.btn_ex = button(text, "")
            self.btn_ex.clicked.connect(self._open_reason)
            self.root.addLayout(_buttons(self.btn_ex))
        if brain and brain.iron and not self.kind:
            self.root.addWidget(label("Demir kip açık: bu gece hak yok :P", "small", wrap=True))
        self.hint = label("Gerekçeni yaz. Süre işliyor; geçerli bir sebep yoksa bilgisayar kapanır :P", "small", wrap=True)
        self.box = ReasonBox(brain.exception_min_chars(self.kind) if (brain and self.kind) else 1,
                             "Neden uyumuyorsun? Ayrıntılı, kendi cümlelerinle yaz.")
        self.box.edit.setFixedHeight(110)
        self.error = label("", "warn", wrap=True)
        self.send = button("Gönder", "primary")
        self.send.setEnabled(self.box.valid())
        self.box.validity_changed.connect(self.send.setEnabled)
        self.send.clicked.connect(self._submit)
        self._reason_widgets = [self.hint, self.box, self.error, self.send]
        for w in self._reason_widgets:
            self.root.addWidget(w)
            w.hide()
        self.remaining = int(data["countdown_s"])
        self._ticker = QTimer(self)
        self._ticker.setInterval(1000)
        self._ticker.timeout.connect(self._tick)
        self._update()
        self._ticker.start()

    def update_data(self, data: dict) -> None:
        if self.reasoning:
            return
        self.remaining = min(self.remaining, int(data["countdown_s"])) if self.remaining > 0 else int(data["countdown_s"])
        self._update()

    def _update(self) -> None:
        self.count.setText(f"{self.remaining} saniye içinde kapanıyor. Açık işini hemen kaydet."
                           if self.remaining > 0 else "Kapanıyor…")

    def _tick(self) -> None:
        self.remaining = max(0, self.remaining - 1)
        self._update()

    def _open_reason(self) -> None:
        if self.reasoning or not self.btn_ex:
            return
        self.reasoning = True
        # Yazmaya zaman tanı: Windows geri sayımı yeniden kurulur; süre dolarsa yine kapanır.
        winapi.shutdown_abort()
        winapi.shutdown_start(self.REASON_WINDOW_S, "Pera: gerekçe bekleniyor", force=True)
        self.remaining = self.REASON_WINDOW_S
        self.btn_ex.hide()
        for w in self._reason_widgets:
            w.show()
        self._update()
        self.adjustSize()

    def _submit(self) -> None:
        if not self.reasoning or not self.brain:
            return
        try:
            kind = self.brain.request_exception(self.brain.clock(), self.box.text())
        except ValueError as exc:
            self._tries += 1
            self.error.setText(str(exc))
            if self._tries >= self.MAX_TRIES:
                self._give_up()
            return
        winapi.shutdown_abort()
        self._ticker.stop()
        self.hide()
        self.granted.emit(kind)
        self.deleteLater()

    def _give_up(self) -> None:
        self.reasoning = False
        for w in self._reason_widgets:
            w.hide()
        winapi.shutdown_abort()
        winapi.shutdown_start(10, "Pera: uyku saati", force=True)
        self.remaining = 10
        self.error.setText("")
        self._update()
        self.adjustSize()

    def reject(self) -> None:
        pass        # X/Esc yok sayılır

    def closeEvent(self, e) -> None:
        e.ignore()


class WakeDialog(Sheet):
    """Uyanış görevi: güne tek net hedefle başla. Atlanabilir ama atlamak sayılır."""

    def __init__(self, brain, data: dict, parent=None):
        super().__init__(data["title"], 480, parent=parent)
        self.brain = brain
        self.root.addWidget(label(data["body"], "muted", wrap=True))
        self.goal = QLineEdit()
        self.goal.setMaxLength(120)
        self.goal.setPlaceholderText("Bugünün tek net hedefi…")
        self.root.addWidget(self.goal)
        self.error = label("", "warn", wrap=True)
        self.root.addWidget(self.error)
        self.start = button("Başla", "primary")
        self.skip = button("Şimdi değil", "ghost")
        self.start.clicked.connect(self._start)
        self.skip.clicked.connect(self._skip)
        self.goal.returnPressed.connect(self._start)
        self.root.addLayout(_buttons(self.skip, self.start))
        self.skipped = False

    def _start(self) -> None:
        try:
            self.brain.complete_wake(self.brain.clock(), self.goal.text())
        except ValueError as exc:
            self.error.setText(str(exc))
            return
        self.accept()

    def _skip(self) -> None:
        self.skipped = True
        self.brain.skip_wake(self.brain.clock())
        self.reject()


class ShutdownTestDialog(Sheet):
    """Kapanış komutunun gerçekten çalıştığını ve iptal edilebildiğini doğrulayan 60 saniyelik deneme."""

    def __init__(self, parent=None):
        super().__init__("Kapanış testi", 460, parent=parent)
        self.root.addWidget(label("Windows 60 saniye sonra kapanacak şekilde ayarlandı. Bu bir testtir: aşağıdan iptal et. "
                                  "Açık işlerini kaydetmiş olman iyi olur.", "muted", wrap=True))
        self.remaining = 60
        self.cancel_ok: bool | None = None
        self.count = label("", "dusk", wrap=True)
        self.root.addWidget(self.count)
        self.abort = button("Kapanışı iptal et", "primary")
        self.abort.clicked.connect(self._abort)
        self.root.addLayout(_buttons(self.abort))
        self._ticker = QTimer(self)
        self._ticker.setInterval(1000)
        self._ticker.timeout.connect(self._tick)
        self._update()
        self._ticker.start()

    def _update(self) -> None:
        self.count.setText(f"{self.remaining} saniye içinde kapanacak." if self.remaining > 0 else "Kapanıyor…")

    def _tick(self) -> None:
        self.remaining = max(0, self.remaining - 1)
        self._update()

    def _abort(self) -> None:
        if self.cancel_ok is None:
            self.cancel_ok = winapi.shutdown_abort()
        self._ticker.stop()
        self.accept()

    def reject(self) -> None:
        self._abort()           # pencereyi kapatmak da testi iptal eder


class FirstRunWizard(Sheet):
    """İlk açılışta bir kez: uyku saatleri, takip tercihi, maskot."""

    def __init__(self, settings, parent=None):
        super().__init__("", 540, on_top=False, parent=parent)
        self.settings = settings
        self.stack = QStackedWidget()
        self.root.addWidget(self.stack)
        # 1: karşılama
        page1 = QVBoxLayout()
        page1.setSpacing(10)
        page1.addWidget(label(f"{APP_NAME}'ya hoş geldin", "h1"))
        page1.addWidget(label("Bilgisayar başında günü dengeli geçirmene ve geceyi zamanında bitirmene yardım eder. "
                              "Her şey bu bilgisayarda kalır: hesap yok, bulut yok, ekran kaydı yok.", "muted", wrap=True))
        page1.addStretch(1)
        # 2: uyku
        page2 = QVBoxLayout()
        page2.setSpacing(10)
        page2.addWidget(label("Uyku saatlerin", "h1"))
        page2.addWidget(label("Yatmadan önceki son yarım saatte ekranı ve parlak ışığı azaltmak, uykuya hazırlanmayı kolaylaştırabilir; "
                              f"{APP_NAME} bu saatte kapanış önerisini gösterir.", "muted", wrap=True))
        self.bed = TimeBox(settings.get("sleep", "bedtime"))
        self.wake = TimeBox(settings.get("sleep", "wake"))
        page2.addLayout(hbox(label("Yatma saati"), None, self.bed))
        page2.addLayout(hbox(label("Uyanma saati"), None, self.wake))
        self.plan_text = label("", "dusk", wrap=True)
        self.plan_warn = label("", "warn", wrap=True)
        page2.addWidget(self.plan_text)
        page2.addWidget(self.plan_warn)
        self.bed.value_changed.connect(lambda _v: self._plan())
        self.wake.value_changed.connect(lambda _v: self._plan())
        # 3: takip
        page3 = QVBoxLayout()
        page3.setSpacing(10)
        page3.addWidget(label("Kullanım takibi", "h1"))
        page3.addWidget(label("İstediğin zaman değiştirebilir ve verilerini silebilirsin. Pencere başlığı, web adresi "
                              "ve içerik hiçbir durumda kaydedilmez.", "muted", wrap=True))
        self.r_off = QRadioButton("Kapalı. Yalnızca hatırlatmalar çalışsın.")
        self.r_basic = QRadioButton("Yalnızca açık, aktif ve boşta süreleri")
        self.r_apps = QRadioButton("Uygulama bazında (hangi program ne kadar)")
        self.r_apps.setChecked(True)
        for r in (self.r_off, self.r_basic, self.r_apps):
            page3.addWidget(r)
        page3.addWidget(label("ActivityWatch kuruluysa otomatik kullanılır; değilse Pera kendi takipçisine geçer.", "small", wrap=True))
        page3.addStretch(1)
        # 4: maskot
        page4 = QVBoxLayout()
        page4.setSpacing(10)
        page4.addWidget(label("Pera masaüstünde dolaşsın mı?", "h1"))
        page4.addWidget(label("Küçük armut karakteri pencerelerin kenarlarında durur. Odak sırasında sakin kalır, "
                              "ekranın görüntüsünü almaz.", "muted", wrap=True))
        self.mascot = QCheckBox("Maskotu göster")
        self.mascot.setChecked(False)  # ilk kurulumda isteğe bağlı; kaynak tüketimi ve izin kullanıcıda
        page4.addWidget(self.mascot)
        self.autostart = QCheckBox("Windows açılınca Pera da açılsın (gece kilidinin çalışması için gerekli)")
        self.autostart.setChecked(True)
        page4.addWidget(self.autostart)
        page4.addStretch(1)
        for lay in (page1, page2, page3, page4):
            w = QWidget()
            w.setLayout(lay)
            self.stack.addWidget(w)
        self.back = button("Geri", "ghost")
        self.next = button("Devam", "primary")
        self.back.clicked.connect(self._back)
        self.next.clicked.connect(self._next)
        self.root.addLayout(_buttons(self.back, self.next))
        self._update()
        self._plan()

    def _plan(self) -> None:
        bed, wake = parse_hhmm(self.bed.hhmm()), parse_hhmm(self.wake.hhmm())
        notes = sleepplan.sleep_warnings(bed, wake)
        if bed == wake:
            self.plan_text.setText("")
            self.plan_warn.setText(notes[0])
            self.next.setEnabled(self.stack.currentIndex() != 1)
            return
        night = sleepplan.build_night(dt.date(2026, 1, 5), bed, wake)
        hours, minutes = divmod(night.sleep_minutes, 60)
        self.plan_text.setText(f"{APP_NAME} seni {fmt_hhmm(night.shutdown)} civarında kapanışa çağıracak. "
                               f"Uyku süren yaklaşık {hours} sa {minutes:02d} dk.")
        self.plan_warn.setText(" ".join(notes))
        self.next.setEnabled(True)

    def _update(self) -> None:
        i = self.stack.currentIndex()
        self.back.setVisible(i > 0)
        self.next.setText("Başla" if i == self.stack.count() - 1 else "Devam")
        self.adjustSize()

    def _back(self) -> None:
        self.stack.setCurrentIndex(max(0, self.stack.currentIndex() - 1))
        self._update()
        self._plan()

    def _next(self) -> None:
        if self.stack.currentIndex() == self.stack.count() - 1:
            self._finish()
            return
        self.stack.setCurrentIndex(self.stack.currentIndex() + 1)
        self._update()
        self._plan()

    def _finish(self) -> None:
        s = self.settings
        s.update("sleep", bedtime=self.bed.hhmm(), wake=self.wake.hhmm())
        s.update("tracking", enabled=not self.r_off.isChecked(),
                 store_level="none" if self.r_basic.isChecked() else "app")
        s.update("mascot", enabled=self.mascot.isChecked())
        s.update("startup", launch_on_login=self.autostart.isChecked())
        s.data["setup_done"] = True
        s.save()
        self.accept()

    def reject(self) -> None:
        pass  # kurulum atlanamaz; Esc yok sayılır


class FocusReflectionDialog(Sheet):
    """Odak tamamlandığında tek satırlık, isteğe bağlı kapanış notu."""

    def __init__(self, parent=None):
        super().__init__("Odak tamamlandı", 460, parent=parent)
        self.text_value = ""
        self.root.addWidget(label("Ne yaptın? Bir cümle yeter; boş bırakıp geçebilirsin.", "muted", wrap=True))
        self.root.addWidget(label("Kaynağı kapat (kitap, sekme, dosya) ve 2 dakika içinde ne hatırladığını yaz. "
                                  "Bir sonraki odak başlarken \"kaldığın yer\" olarak karşına çıkar.", "small", wrap=True))
        self.entry = QLineEdit()
        self.entry.setMaxLength(140)
        self.entry.setPlaceholderText("Örneğin: 2. bölümün sonundayım; sırada grafik var.")
        self.root.addWidget(self.entry)
        row = _buttons(button("Atla", "ghost", self.reject), button("Kaydet", "primary", self._save))
        self.root.addLayout(row)

    def _save(self) -> None:
        self.text_value = " ".join(self.entry.text().split())[:140]
        self.accept()


class ConfirmDialog(Sheet):
    def __init__(self, title: str, message: str, confirm: str, danger: bool = False, parent=None):
        super().__init__(title, 460, parent=parent)
        self.root.addWidget(label(message, "muted", wrap=True))
        ok = button(confirm, "danger" if danger else "primary")
        cancel = button("Vazgeç", "ghost")
        ok.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        self.root.addLayout(_buttons(cancel, ok))


class PinDialog(Sheet):
    """PIN kutusu. `confirm=False`: tek alan (doğrulama), `confirm=True`: yeni PIN + tekrar.
    Doğrulamayı çağıran yapar (`check` geri çağrısı: pin → (tamam, kalan_bekleme_sn))."""

    def __init__(self, title: str, message: str, check=None, confirm: bool = False, parent=None,
                 forgot=None):
        super().__init__(title, 420, parent=parent)
        self._check, self._confirm = check, confirm
        self.pin = ""
        self.root.addWidget(label(message, "muted", wrap=True))
        self.edit = QLineEdit()
        self.edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.edit.setMaxLength(8)
        self.edit.setPlaceholderText("PIN")
        self.root.addWidget(self.edit)
        self.edit2 = QLineEdit()
        if confirm:
            self.edit2.setEchoMode(QLineEdit.EchoMode.Password)
            self.edit2.setMaxLength(8)
            self.edit2.setPlaceholderText("PIN (tekrar)")
            self.root.addWidget(self.edit2)
        self.error = label("", "warn", wrap=True)
        self.root.addWidget(self.error)
        self.ok = button("Tamam", "primary")
        cancel = button("Vazgeç", "ghost")
        self.ok.clicked.connect(self._submit)
        cancel.clicked.connect(self.reject)
        self.edit.returnPressed.connect(self._submit)
        items = [cancel, self.ok]
        if forgot is not None:
            f = button("PIN'i unuttum", "ghost")
            f.clicked.connect(lambda: (forgot(), self.reject()))
            items.insert(0, f)
        self.root.addLayout(_buttons(*items))

    def _submit(self) -> None:
        text = self.edit.text()
        if self._confirm:
            from ..core import pin as pin_logic
            if not pin_logic.valid_format(text):
                self.error.setText(f"PIN {pin_logic.MIN_LEN}–{pin_logic.MAX_LEN} haneli rakamlardan oluşmalı.")
                return
            if text != self.edit2.text():
                self.error.setText("İki PIN aynı değil.")
                return
        elif self._check is not None:
            ok, wait = self._check(text)
            if wait:
                self.error.setText(f"Çok fazla yanlış deneme. {wait} sn bekle.")
                return
            if not ok:
                self.error.setText("PIN yanlış.")
                self.edit.clear()
                return
        self.pin = text
        self.accept()
