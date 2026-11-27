"""Uygulama kabuğu: Qt'yi başlatır, servisleri ve pencereleri bağlar."""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time
import traceback
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QSystemTrayIcon, QWidget

from . import brand, paths
from . import guard as pera_guard
from .activity import winapi
from .activity.service import ActivityService
from .core import exportdata
from .core.brain import KILL_MAX_GAP_S, Brain, Effect
from .core.weekly import build_weekly_summary
from .core import health, integrity, maintenance
from .core.clock import TrustedClock, day_bounds, fmt_duration, to_epoch
from .core.settings import Settings
from .core.store import Store
from .logs import get_logger, setup_logging
from .ui import dialogs, icons, theme
from .core import chime
from .ui.context import Ctx
from .ui.corner import CornerWindow
from .ui.pet import PetWindow
from .ui.toast import ToastWindow
from .ui.traypanel import TrayPanel
from .hotkey_registry import HotkeyRegistry, default_hotkeys
from .hotkeys import HotkeyFilter
from .ui.window import MainWindow

log = get_logger("app")
PIPE_NAME = "Pera.Activate"


class Controller(QObject):
    settings_changed = Signal()

    def __init__(self, app: QApplication, settings: Settings, store: Store, activity: ActivityService,
                 brain: Brain, ctx: Ctx, background: bool, trusted: TrustedClock | None = None,
                 was_legit_exit: bool = False):
        super().__init__()
        self.trusted = trusted or TrustedClock()
        self.was_legit_exit = was_legit_exit
        self._last_snapshot = ""
        self._start_notes: list[str] = []
        self.app, self.settings, self.store, self.activity, self.brain, self.ctx = app, settings, store, activity, brain, ctx
        self.window: MainWindow | None = None
        self.tray_panel: TrayPanel | None = None
        self.hotkeys: HotkeyRegistry | None = None
        self._hotkey_filter: HotkeyFilter | None = None
        self.pet: PetWindow | None = None
        self.corner: CornerWindow | None = None
        self._night_card_open = False
        self._last_chime_done = None
        self._chime_wav: bytes | None = None
        self._corner_ctx: tuple[float, dict] = (0.0, {})
        self.tray: QSystemTrayIcon | None = None
        self._toast: ToastWindow | None = None
        self._toast_queue: list[dict] = []
        self._dialog_open = False
        self._forced_dlg: dialogs.ForcedShutdownDialog | None = None
        self._toast_nid: int | None = None
        self._native_nid: int | None = None
        self._quitting = False
        self._last_theme = ""
        self._ticks = 0
        self._background = background

    # ---- başlatma -----------------------------------------------------------------------------
    def start(self) -> None:
        self.apply_theme()
        first_run = not self.settings.get("setup_done")
        if first_run:
            wizard = dialogs.FirstRunWizard(self.settings)
            wizard.run()
            self.apply_theme()
        self.ctx.probe = self._make_probe()
        self.ctx.trusted = self.trusted
        self._startup_integrity(first_run)
        self._startup_kill_check()
        self.app.aboutToQuit.connect(lambda: self.store.set_meta("clean_exit", "1"))
        self.window = MainWindow(self.ctx)
        self.window.setWindowIcon(icons.app_icon())
        self.window.close_requested.connect(self.hide_to_tray)
        self._build_tray()
        self.tray_panel = TrayPanel(self)
        self.hotkeys = default_hotkeys(self.toggle_focus_hotkey)
        self.hotkeys.register_all()
        if self.hotkeys.any_registered():
            self._hotkey_filter = HotkeyFilter(self.hotkeys)
            self.app.installNativeEventFilter(self._hotkey_filter)
        self._sync_autostart()
        self._sync_guard()
        self.activity.start()
        for note in self._start_notes:
            self.notify(note)
        self.brain.start(self.trusted.now())
        if self.settings.get("mascot", "enabled"):
            self._set_pet(True)
        self._start_corner()
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._tick)
        self.timer.start()
        quiet = self._background and self.settings.get("startup", "start_minimized") and self.settings.get("setup_done")
        if not quiet:
            self.show_window()

    # ---- tema ---------------------------------------------------------------------------------------
    def apply_theme(self) -> None:
        chosen = theme.resolve(self.settings.get("theme"))
        theme.set_theme(chosen)
        self.app.setStyleSheet(theme.stylesheet())
        self._last_theme = chosen
        if self.window:
            for w in self.window.findChildren(QWidget):
                w.update()
            self.window.update()
        if self.tray:
            self.tray.setIcon(icons.tray_icon(winapi.taskbar_prefers_light()))

    def set_theme(self, value: str) -> None:
        self.settings.set("theme", value)
        self.settings.save()
        self.apply_theme()

    # ---- ayarlar -------------------------------------------------------------------------------------
    def set_setting(self, section: str, key: str, value, save_only: bool = False) -> None:
        if section == "sleep" and key in ("bedtime", "wake", "weekdays") and self.brain.plan_locked():
            self.notify("Gece rutini başladı; uyku planı bu gece değişmez.")
            self.settings_changed.emit()
            return
        if (section, key) in integrity.PROTECTED:
            self._protected_dirty = True
        if section == "discipline" and key == "mode":
            iron_since = self.trusted.now().isoformat(timespec="seconds") if value == "iron" else ""
            self.settings.update("discipline", iron_since=iron_since)
        self.settings.update(section, **{key: value})
        if getattr(self, "_protected_dirty", False):
            self._protected_dirty = False
            self._save_snapshot()
        if not self.settings.save():
            self.notify("Ayarlar kaydedilemedi. Disk dolu ya da dosya salt okunur olabilir.")
        if save_only:
            return
        if section == "startup":
            self._sync_autostart()
        elif section == "guard":
            self._sync_guard()
        elif section == "mascot":
            if key == "enabled":
                self._set_pet(bool(value))
            elif self.pet:
                self.pet.apply_settings()
        elif section == "corner" and self.corner:
            self.corner.apply_settings()
        self.settings_changed.emit()

    def guarded_toggle(self, section: str, key: str, value, title: str) -> bool:
        """Korumayı zayıflatan değişiklikler sıkı kipte gerekçe ister ve kayda geçer."""
        leaving_iron = (section == "discipline" and key == "mode" and self.settings.get("discipline", "mode") == "iron"
                        and value != "iron")
        if leaving_iron and self.brain.iron_locked(self.trusted.now()):
            self.notify("Demir kip ilk 24 saat değişmez.")
            return False
        weakening = value is False or value == "gentle" or leaving_iron
        if weakening and self.brain.hard_zone():
            self.notify("Uyku saati: korumalar şu an kapatılamaz.")
            return False
        if weakening and self.brain.strict:
            dlg = dialogs.ReasonDialog(f"{title} kapatılsın mı?",
                                       "Bu koruma uykunu korumak için var. Kapatma nedenini kısaca yaz; kayda geçer.",
                                       "Kapat", self.brain.min_reason(), parent=self.window)
            if not dlg.run(self.window):
                return False
            try:
                self.brain.guarded_disable(self.trusted.now(), f"{section}.{key}", dlg.reason)
            except ValueError:
                return False
        self.set_setting(section, key, value)
        return True

    def confirm(self, title: str, message: str, confirm_label: str, danger: bool = False) -> bool:
        return dialogs.ConfirmDialog(title, message, confirm_label, danger, parent=self.window).run(self.window)

    # ---- Açıklar: bütünlük, saat, izinsiz kapatma ------------------------------------------------
    def _startup_integrity(self, first_run: bool) -> None:
        stored = integrity.choose(self.store.get_meta(integrity.SNAPSHOT_KEY), self.brain.kv.get(integrity.SNAPSHOT_KEY))
        changed = [] if first_run else integrity.reconcile(self.settings, stored)
        if changed:
            self.settings.save()
            self._start_notes.append("Korunan ayarlar Pera kapalıyken değiştirilmişti; son geçerli değerler geri yüklendi.")
            self.store.log_reminder(to_epoch(self.trusted.now()), "settings_reverted", ",".join(changed))
        self._save_snapshot(force=True)

    def _save_snapshot(self, force: bool = False) -> None:
        text = integrity.dump(integrity.snapshot(self.settings))
        if force or text != self._last_snapshot:
            self.store.set_meta(integrity.SNAPSHOT_KEY, text)
            self.brain.kv.set(integrity.SNAPSHOT_KEY, text)
            self._last_snapshot = text

    def _startup_kill_check(self) -> None:
        clean = self.store.get_meta("clean_exit") == "1"
        self.store.set_meta("clean_exit", "0")
        alive = self.store.get_meta("alive_ts")
        now = self.trusted.now()
        if not alive or clean or self.was_legit_exit:
            return
        try:
            gap = to_epoch(now) - int(alive)
        except ValueError:
            return
        if 0 <= gap <= KILL_MAX_GAP_S:
            self.brain.record_kill(now, gap)

    def _clock_tamper_notice(self, now: dt.datetime) -> None:
        self.store.log_reminder(to_epoch(now), "clock_tamper", "")
        self.notify("Windows saati geri alınmış görünüyor; Pera son bilinen saatten devam ediyor.")

    # ---- Sağlık kontrolü ---------------------------------------------------------------------------
    def _make_probe(self) -> health.Probe:
        controller = self

        class WinProbe(health.Probe):
            is_windows = winapi.IS_WINDOWS
            frozen = bool(getattr(sys, "frozen", False))

            def guard_exists(self) -> bool:
                return winapi.guard_task_exists(pera_guard.GUARD_TASK_NAME)

            def autostart_registered(self) -> bool:
                return winapi.autostart_enabled(brand.RUN_KEY_VALUE)

            def notifications_supported(self) -> bool:
                return bool(controller.tray) and QSystemTrayIcon.supportsMessages()

            def kv_get(self, key: str):
                return controller.brain.kv.get(key)

            def hotkey_status(self) -> dict[str, bool]:
                return controller.hotkeys.status() if controller.hotkeys else {}

        return WinProbe()

    def copy_health_report(self) -> None:
        checks = health.collect(self.brain, self.ctx.probe, self.trusted.now(), self.trusted)
        tail: list[str] = []
        try:
            lines = (paths.log_dir() / "pera.log").read_text(encoding="utf-8", errors="replace").splitlines()[-40:]
            home = str(Path.home())
            tail = [line.replace(home, "~") for line in lines]
        except OSError:
            pass
        QApplication.clipboard().setText(health.report_text(checks, brand.APP_VERSION, tail))
        self.notify("Sağlık raporu panoya kopyalandı.")

    def test_notification(self) -> None:
        if self.tray and QSystemTrayIcon.supportsMessages() and self.settings.get("notifications", "mode") != "card":
            self.tray.showMessage("Pera test bildirimi", "Bu bildirimi gördüysen Windows bildirimleri çalışıyor.",
                                  QSystemTrayIcon.MessageIcon.Information, 8000)
        self.notify("Test bildirimi gönderildi. Windows'ta Rahatsız Etme açıksa Bildirim Merkezi'ne sessizce düşer.")

    def run_shutdown_test(self) -> None:
        if self.brain.hard_zone() or self.brain.exit_locked():
            self.notify("Uyku saati yakın: kapanış testi şu an yapılamaz.")
            return
        started = winapi.shutdown_start(60, "Pera: kapanış testi", force=False)
        result = {"ts": to_epoch(self.trusted.now()), "start_ok": bool(started), "cancel_ok": False}
        if not started:
            self.store.set_meta("shutdown_test", json.dumps(result))
            self.notify("Kapanış komutu çalışmadı (bu ortamda desteklenmiyor ya da engellendi).")
            return
        dlg = dialogs.ShutdownTestDialog(parent=self.window)
        dlg.run(self.window)
        result["cancel_ok"] = bool(dlg.cancel_ok)
        self.store.set_meta("shutdown_test", json.dumps(result))
        self.notify("Test tamam: kapanış komutu çalıştı ve iptal edildi." if dlg.cancel_ok
                    else "Kapanış komutu çalıştı ama iptal doğrulanamadı; Windows'tan `shutdown /a` ile iptal edebilirsin.")

    def reinstall_guard(self) -> None:
        self.store.set_meta("guard_exe", "")          # yeniden kurmaya zorla
        self._sync_guard()
        ok = winapi.guard_task_exists(pera_guard.GUARD_TASK_NAME)
        self.notify("Gözcü görevi kuruldu." if ok else "Gözcü görevi kurulamadı (geliştirme ortamında ya da izin yok).")

    def end_trial_dialog(self) -> None:
        if not self.brain.trial_active(self.trusted.now()):
            self.notify("Deneme haftası zaten bitmiş.")
            return
        dlg = dialogs.ReasonDialog("Denemeyi bitir", "Deneme haftası bitince zorunlu kapanış hemen gerçek olur ve geri alınamaz. Neden bitiriyorsun?",
                                   "Denemeyi bitir", self.brain.min_reason(), danger=True, parent=self.window)
        if dlg.run(self.window):
            try:
                self.brain.end_trial(self.trusted.now(), dlg.reason)
                self.notify("Deneme bitti: zorunlu kapanış artık gerçek.")
            except ValueError as exc:
                self.notify(str(exc))

    def _sync_guard(self) -> None:
        """Gözcü görevini ayara göre kurar/kaldırır (yalnızca paketlenmiş Pera.exe'de)."""
        try:
            exe = sys.executable
            plan = pera_guard.sync_plan(bool(getattr(sys, "frozen", False)), bool(self.settings.get("guard", "enabled")),
                                        winapi.guard_task_exists(pera_guard.GUARD_TASK_NAME),
                                        self.store.get_meta("guard_exe"), exe)
            if plan == "install":
                xml = paths.data_dir() / "guard_task.xml"
                xml.write_text(pera_guard.build_task_xml(exe), encoding="utf-16")
                try:
                    if winapi.guard_task_install(str(xml), pera_guard.GUARD_TASK_NAME):
                        self.store.set_meta("guard_exe", exe)
                finally:
                    xml.unlink(missing_ok=True)
            elif plan == "remove":
                winapi.guard_task_remove(pera_guard.GUARD_TASK_NAME)
                self.store.set_meta("guard_exe", "")
        except Exception as exc:  # gözcü kurulamasa da Pera çalışmaya devam eder
            log.error("gözcü görevi ayarlanamadı (%s)", type(exc).__name__)

    def _sync_autostart(self) -> None:
        if getattr(sys, "frozen", False):
            winapi.set_autostart(brand.RUN_KEY_VALUE, bool(self.settings.get("startup", "launch_on_login")))

    # ---- pencere / tepsi ---------------------------------------------------------------------------------
    def show_window(self) -> None:
        if not self.window:
            return
        self.window.showNormal()
        self.window.raise_()
        self.window.activateWindow()
        self.window.refresh_current(True)

    def hide_to_tray(self) -> None:
        if self.window:
            self.window.hide()
        if self.tray and self.store.get_meta("tray_hint") is None:
            self.store.set_meta("tray_hint", "1")
            self.tray.showMessage(brand.APP_NAME, "Arka planda çalışmaya devam ediyor. Simgeden açabilirsin.",
                                  QSystemTrayIcon.MessageIcon.Information, 4000)

    def go(self, page: str) -> None:
        self.show_window()
        if self.window:
            self.window.show_page(page)

    def _build_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(icons.tray_icon(winapi.taskbar_prefers_light()), self)
        menu = QMenu()
        act_open = QAction(f"{brand.APP_NAME}'yı aç", menu)
        act_open.triggered.connect(self.show_window)
        act_focus = QAction("Odak başlat", menu)
        act_focus.triggered.connect(lambda: self.start_focus(None))
        act_snooze = QAction("Hatırlatmaları sustur…", menu)
        act_snooze.triggered.connect(self.open_snooze)
        self.act_pet = QAction("Maskotu göster", menu, checkable=True)
        self.act_pet.setChecked(bool(self.settings.get("mascot", "enabled")))
        self.act_pet.toggled.connect(lambda on: self.set_setting("mascot", "enabled", on))
        act_quit = QAction("Çık", menu)
        act_quit.triggered.connect(self.request_quit)
        for a in (act_open, act_focus, act_snooze):
            menu.addAction(a)
        menu.addSeparator()
        menu.addAction(self.act_pet)
        menu.addSeparator()
        menu.addAction(act_quit)
        self.tray.setContextMenu(menu)
        self._tray_menu = menu
        self.tray.activated.connect(self._tray_activated)
        self.tray.messageClicked.connect(self._native_clicked)
        self.tray.setToolTip(brand.APP_NAME)
        self.tray.show()

    def _tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            # Tek tık her durumda hızlı paneli açar. Ana pencere görünüyorsa
            # arka plana alınır; panel açıksa tek tıkla kapatılır.
            if self.tray_panel and self.tray_panel.isVisible():
                self.tray_panel.hide()
            elif self.tray_panel:
                if self.window and self.window.isVisible():
                    self.hide_to_tray()
                self.tray_panel.show_near_tray(self.tray)
        elif reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            if self.tray_panel:
                self.tray_panel.hide()
            self.show_window()

    def toggle_focus_hotkey(self) -> None:
        if self.brain.focus.running and self.brain.focus.state.kind == "focus":
            self.stop_focus()
        else:
            self.start_focus(None)
        if self.tray_panel and self.tray_panel.isVisible():
            self.tray_panel.refresh()

    # ---- Odak Köşesi ---------------------------------------------------------------------------------------
    def _start_corner(self) -> None:
        """Köşe penceresi. Hata verirse uygulama etkilenmez: pencere kapanır, kullanıcıya bildirilir, günlüğe yazılır."""
        try:
            self.corner = CornerWindow(self.brain, self.settings, self.store, self.trusted.now,
                                       context_fn=self._corner_context, night_open_fn=self._night_open)
            self.corner.moved_to.connect(self._corner_moved)
            self.corner.start()
        except Exception as exc:
            log.exception("Odak Köşesi başlatılamadı")
            self.corner = None
            self.notify(f"Odak Köşesi başlatılamadı ({type(exc).__name__}). Ayrıntı yerel pera.log dosyasında.")

    def _corner_context(self) -> dict:
        """Tam ekran/sunum bilgisi (Pear'ın bağlamı); 2 sn önbellek."""
        stamp, ctx = self._corner_ctx
        if time.monotonic() - stamp > 2.0:
            ctx = self.brain.mascot_context(self.trusted.now())
            self._corner_ctx = (time.monotonic(), ctx)
        return ctx

    def _night_open(self) -> bool:
        """Gece kapanış kartı ya da zorunlu kapanış penceresi açıkken köşe penceresi gizlenir (gece kilidi her zaman önde)."""
        return self._night_card_open or self._forced_dlg is not None

    def _corner_moved(self, drop: dict) -> None:
        """Sürükleyip bırakma: en yakın köşe ve yeni mesafe kaydedilir."""
        self.settings.update("corner", **drop)
        if not self.settings.save():
            self.notify("Ayarlar kaydedilemedi. Disk dolu ya da dosya salt okunur olabilir.")
        self.settings_changed.emit()

    def _maybe_chime(self, now: dt.datetime) -> None:
        """Odak/mola bitince 528 Hz yumuşak ton. Uyku bölgesinde, sunum/tam ekranda ve kapalıyken çalmaz."""
        done = self.brain.focus.last_done
        if done is None or done == self._last_chime_done:
            return
        self._last_chime_done = done
        cfg = self.settings.get("corner")
        if not (cfg["enabled"] and cfg["sound"]) or self.brain.hard_zone(now):
            return
        ctx = self._corner_context()
        if ctx.get("fullscreen") or ctx.get("quiet"):
            return
        if self._chime_wav is None:
            self._chime_wav = chime.make_wav()
        winapi.play_wav(self._chime_wav)

    # ---- maskot ----------------------------------------------------------------------------------------------
    def _set_pet(self, on: bool) -> None:
        if on:
            try:
                if self.pet is None:
                    self.pet = PetWindow(self.brain, self.settings)
                    self.pet.failed.connect(self._pet_failed)
                self.pet.start()
            except Exception as exc:
                log.exception("maskot başlatılamadı")
                try:
                    if self.pet:
                        self.pet.stop()
                except Exception:
                    pass
                self.pet = None
                self.settings.update("mascot", enabled=False)
                self.settings.save()
                self.notify(f"Pear başlatılamadı ({type(exc).__name__}). Ayrıntılar yerel pera.log dosyasına yazıldı.")
                on = False
        elif self.pet:
            self.pet.stop()
        if getattr(self, "act_pet", None) and self.act_pet.isChecked() != on:
            self.act_pet.blockSignals(True)
            self.act_pet.setChecked(on)
            self.act_pet.blockSignals(False)

    def _pet_failed(self, detail: str) -> None:
        """Maskot çalışma sırasında hata verirse sessizce takılı kalmasın."""
        log.error("maskot çalışırken durdu: %s", detail[:300])
        pet, self.pet = self.pet, None
        if pet:
            pet.stop()
        self.settings.update("mascot", enabled=False)
        self.settings.save()
        if getattr(self, "act_pet", None):
            self.act_pet.blockSignals(True)
            self.act_pet.setChecked(False)
            self.act_pet.blockSignals(False)
        if self.window and "mascot" in self.window.pages:
            page = self.window.pages["mascot"]
            if hasattr(page, "refresh"):
                page.refresh(True)
        self.notify("Pear bir sorunla karşılaştı ve durduruldu. Ayrıntı: Ayarlar > veri klasörü > logs > pera.log")

    # ---- ana döngü --------------------------------------------------------------------------------------------
    def _tick(self) -> None:
        self._ticks += 1
        try:
            now = self.trusted.now()
            effects = self.brain.tick(now)
            if self.trusted.consume_tamper():
                self._clock_tamper_notice(now)
            self.handle(effects)
            self._maybe_chime(now)
            if self.window and self.window.isVisible():
                # Sayfalar kendi ağır grafiklerini 10 sn önbellekler; sayaçlar
                # 1 sn'de tazelenir. Arayüzü yalnızca görünürken güncelle.
                self.window.refresh_current(False)
            if self._ticks % 30 == 0:
                self._housekeeping(now)
        except Exception:
            log.exception("ana döngü adımı başarısız")

    def _housekeeping(self, now: dt.datetime) -> None:
        ts = to_epoch(now)
        self.store.set_meta("alive_ts", str(ts))
        seen = str(int(self.trusted.max_seen))
        self.store.set_meta("max_seen_epoch", seen)
        self.brain.kv.set("max_seen_epoch", seen)
        self._save_snapshot()
        info = self.brain.night_info(now)
        self._refresh_unread()
        if self.window:
            snap = self.activity.snapshot()
            mode = {"aw": "Kaynak: ActivityWatch", "pera": "Kaynak: Pera takipçisi", "none": "Veri toplanmıyor",
                    "off": "Takip kapalı"}.get(snap.mode, "")
            self.window.set_status(mode)
        if self.settings.get("theme") == "system" and theme.resolve("system") != self._last_theme:
            self.apply_theme()
        elif self.tray:
            self.tray.setIcon(icons.tray_icon(winapi.taskbar_prefers_light()))
        if self._ticks % 1800 == 0:
            days = self.settings.get("tracking", "retention_days")
            self.store.purge_older_than(to_epoch(now - dt.timedelta(days=days)))

    # ---- etkiler -----------------------------------------------------------------------------------------------
    def handle(self, effects: list[Effect]) -> None:
        for e in effects:
            if e.kind == "toast":
                self.show_toast(e.data)
                if e.data["kind"] in ("nag", "late", "pre") and self.pet:
                    self.pet.cue("alert")
            elif e.kind == "shutdown_prompt":
                self.show_shutdown(e.data)
            elif e.kind == "forced_shutdown":
                self.force_shutdown(e.data)
            elif e.kind == "wake_prompt":
                self.show_wake(e.data)
            elif e.kind == "mascot_cue" and self.pet:
                self.pet.cue(e.data["cue"])

    # Bilgi amaçlı bildirimler: "Yalnız Windows" kipinde Pera kartı açılmaz (düğmesi gerekenler yine kartla gelir).
    INFO_ONLY_KINDS = frozenset({"eye", "walk", "night_report", "break_done", "awareness_info", "screen", "ifthen"})

    def show_toast(self, data: dict) -> None:
        kind = data.get("kind")
        if kind != "info" and "nid" not in data:
            data = dict(data)
            data["nid"] = self.store.notif_add(int(self.trusted.now().timestamp()), str(kind), str(data.get("title", "")),
                                               str(data.get("body", "")))
            self._send_native(data)
            self._refresh_unread()
        if kind in self.INFO_ONLY_KINDS and self.settings.get("notifications", "mode") == "windows" and self.tray:
            return          # yalnızca Windows bildirimi: kart açılmaz, gelen kutusunda okunmamış kalır
        if self._toast is not None:
            if len(self._toast_queue) < 3:
                self._toast_queue.append(dict(data))
            else:
                log.warning("bildirim kuyruğu dolu; düşük öncelikli kart atlandı")
            return
        toast = ToastWindow(data)
        toast.finished.connect(self._toast_done)
        self._toast = toast
        self._toast_nid = data.get("nid")
        self.brain.toast_visible = True
        toast.present()

    # ---- Windows bildirimi + gelen kutusu ------------------------------------------------------------
    def _send_native(self, data: dict) -> None:
        if not self.tray or self.settings.get("notifications", "mode") == "card":
            return
        if not QSystemTrayIcon.supportsMessages():
            return
        self._native_nid = data.get("nid")
        self.tray.showMessage(str(data.get("title", brand.APP_NAME))[:60], str(data.get("body", ""))[:240],
                              QSystemTrayIcon.MessageIcon.Information, 9000)

    def _native_clicked(self) -> None:
        if self._native_nid:
            self.mark_notifications_read([self._native_nid])
        self.go("notifications")

    def mark_notifications_read(self, ids: list[int] | None) -> None:
        self.store.notif_mark_read(ids, int(self.trusted.now().timestamp()))
        self._refresh_unread()

    def clear_notifications(self) -> None:
        self.store.notif_clear()
        self._refresh_unread()

    def _refresh_unread(self) -> None:
        n = self.store.notif_unread_count()
        if self.window:
            self.window.set_unread(n)
        if self.tray:
            info = self.brain.night_info(self.trusted.now())
            text = f"Kapanışa {fmt_duration(info.remaining_s)}" if info.remaining_s > 0 else "Kapanış vakti"
            tail = f"\n{n} okunmamış bildirim" if n else ""
            self.tray.setToolTip(f"{brand.APP_NAME}\n{text}{tail}")

    def open_windows_notification_settings(self) -> None:
        if not winapi.open_notification_settings():
            self.notify("Windows ayarları açılamadı. Ayarlar > Sistem > Bildirimler'e kendin gidebilirsin.")

    def copy_weekly_summary(self) -> None:
        text = build_weekly_summary(self.brain, self.trusted.now())
        QApplication.clipboard().setText(text)
        self.notify("Haftalık özet panoya kopyalandı. İstediğin yere yapıştırabilirsin.")

    def notify(self, text: str) -> None:
        self.show_toast({"kind": "info", "title": brand.APP_NAME, "body": text, "actions": [("dismiss", "Tamam")],
                         "timeout_s": 8})

    def _toast_done(self, kind: str, action: str) -> None:
        nid, self._toast_nid = self._toast_nid, None
        if nid and action not in ("timeout", "dismiss_auto"):
            self.mark_notifications_read([nid])         # düğmeye basıldı = okundu; süre dolduysa okunmamış kalır
        self._toast = None
        self.brain.toast_visible = False
        recorded = "timeout" if action in ("timeout", "later") else action
        if kind != "info":
            self.brain.toast_result(kind, recorded, self.trusted.now())
        if kind == "focus_done":
            self.open_focus_reflection()
        if action == "shutdown":
            self.show_shutdown_prompt()
        elif action == "postpone":
            self.open_postpone()
        elif action == "snooze":
            self.open_snooze()
        elif action == "break":
            self.start_break()
        elif action == "focus":
            self.start_focus(None)
        if self._toast_queue and not self._dialog_open:
            next_data = self._toast_queue.pop(0)
            QTimer.singleShot(250, lambda payload=next_data: self.show_toast(payload))

    def show_shutdown(self, data: dict) -> None:
        if self._dialog_open:
            return
        self._dialog_open = True
        self._night_card_open = True
        try:
            dlg = dialogs.ShutdownDialog(self.brain, data)
            dlg.run(None)
        finally:
            self._dialog_open = False
            self._night_card_open = False
        self.settings_changed.emit()
        if self.window:
            self.window.refresh_current(True)

    def show_wake(self, data: dict) -> None:
        if self._dialog_open:
            return              # başka pencere açık: görev 2 dk sonra yeniden sorulur
        self._dialog_open = True
        try:
            dlg = dialogs.WakeDialog(self.brain, data)
            accepted = dlg.run(None)
        finally:
            self._dialog_open = False
        if accepted and self.pet:
            self.pet.cue("done")
        self.settings_changed.emit()
        if self.window:
            self.window.refresh_current(True)

    def force_shutdown(self, data: dict) -> None:
        """En geç kapanış: Windows geri sayımı önce kurulur (arayüz açık dialog'a takılamaz), sonra uyarı gösterilir."""
        if self._forced_dlg is not None and self._forced_dlg.reasoning:
            return          # kullanıcı hak gerekçesi yazıyor; Windows geri sayımı zaten kurulu
        winapi.shutdown_start(int(data["countdown_s"]), "Pera: uyku saati", force=True)
        if self.pet:
            self.pet.cue("alert")
        if self._forced_dlg is None:
            dlg = dialogs.ForcedShutdownDialog(data, self.brain)
            dlg.granted.connect(self._exception_granted)
            self._forced_dlg = dlg
            dlg.center(None)
            dlg.show()
            dlg.raise_()
            dlg.activateWindow()
        else:
            self._forced_dlg.update_data(data)
            self._forced_dlg.raise_()

    def _exception_granted(self, kind: str) -> None:
        self._forced_dlg = None
        title, body = self.brain.messages.pick("pass_used" if kind == "pass" else "grace_given", self.trusted.now())
        self.show_toast({"kind": "info", "title": title, "body": body, "actions": [("dismiss", "Tamam")],
                         "timeout_s": 14})
        self.settings_changed.emit()

    def show_shutdown_prompt(self) -> None:
        self.show_shutdown(self.brain.manual_shutdown_prompt(self.trusted.now()).data)

    # ---- kullanıcı eylemleri ------------------------------------------------------------------------------------
    def start_focus(self, minutes: int | None, purpose: str = "") -> None:
        self.brain.focus.start_focus(to_epoch(self.trusted.now()), minutes, purpose)
        if self.window:
            self.window.refresh_current(True)

    def open_focus_reflection(self) -> None:
        session_id = self.brain.focus.last_completed_session_id
        if session_id is None or self._dialog_open:
            return
        self._dialog_open = True
        try:
            dlg = dialogs.FocusReflectionDialog(parent=self.window)
            if dlg.run(self.window) and dlg.text_value:
                self.store.focus_set_reflection(session_id, dlg.text_value)
        finally:
            self._dialog_open = False
        if self.window:
            self.window.refresh_current(True)

    def stop_focus(self) -> None:
        self.brain.focus.stop(to_epoch(self.trusted.now()))
        if self.window:
            self.window.refresh_current(True)

    def start_break(self) -> None:
        self.brain.focus.start_break(to_epoch(self.trusted.now()))
        if self.window:
            self.window.refresh_current(True)

    def open_snooze(self) -> None:
        if self._dialog_open:
            return
        self._dialog_open = True
        try:
            dialogs.SnoozeDialog(self.brain, self.trusted.now(), parent=self.window).run(self.window)
        finally:
            self._dialog_open = False
        if self.window:
            self.window.refresh_current(True)

    def end_snooze(self) -> None:
        self.brain.end_snooze(self.trusted.now())
        if self.window:
            self.window.refresh_current(True)

    def open_postpone(self) -> None:
        if self._dialog_open:
            return
        self._dialog_open = True
        try:
            dialogs.PostponeDialog(self.brain, self.trusted.now(), parent=self.window).run(self.window)
        finally:
            self._dialog_open = False
        if self.window:
            self.window.refresh_current(True)

    def enable_tracking(self) -> None:
        self.set_setting("tracking", "enabled", True)
        if self.window:
            self.window.refresh_current(True)

    def test_aw(self, port: int) -> tuple[bool, str]:
        return self.activity.test_connection(self.settings.get("tracking", "aw_host"), port)

    # ---- veri ------------------------------------------------------------------------------------------------------
    def export_data(self, kind: str) -> None:
        default = os.path.join(os.path.expanduser("~"), f"pera-kullanim.{kind}")
        filt = "JSON (*.json)" if kind == "json" else "CSV (*.csv)"
        path, _ = QFileDialog.getSaveFileName(self.window, "Dışa aktar", default, filt)
        if not path:
            return
        try:
            from pathlib import Path
            days = 30
            today = self.trusted.now().date()
            if kind == "json":
                exportdata.export_json(self.store, Path(path), today, days)
            else:
                exportdata.export_days_csv(self.store, Path(path), today, days)
            self.notify("Son 30 günün özeti kaydedildi. Gerekçe ve görev metinleri dışa aktarılmaz.")
        except OSError as exc:
            log.error("dışa aktarma başarısız (%s)", type(exc).__name__)
            self.notify("Dosya yazılamadı. Başka bir konum dene.")

    def delete_usage(self, scope: str) -> None:
        if scope == "today":
            if self.confirm("Bugünün verisini sil", "Bugüne ait kullanım kayıtları silinecek.", "Sil", True):
                lo, hi = day_bounds(self.trusted.now().date())
                self.store.delete_usage(lo, hi)
                self.notify("Bugünün kullanım verisi silindi.")
        else:
            if self.confirm("Tüm kullanım geçmişini sil", "Tüm kullanım kayıtları silinecek. Görevler ve ayarlar kalır.", "Sil", True):
                self.store.delete_usage()
                self.notify("Kullanım geçmişi silindi.")
        if self.window:
            self.window.refresh_current(True)

    def wipe_everything(self) -> None:
        if self.brain.hard_zone():
            self.notify("Uyku saati: veri sıfırlama şu an kapalı.")
            return
        if self.confirm("Tüm Pera verisini sıfırla",
                        "Kullanım, odak, görev, susturma ve rapor kayıtları silinecek. Ayar dosyası kalır.", "Sıfırla", True):
            self.store.wipe_everything()
            self.notify("Pera'nın yerel verisi sıfırlandı.")
            if self.window:
                self.window.refresh_current(True)

    def open_data_folder(self) -> None:
        folder = str(paths.data_dir())
        try:
            if os.name == "nt":
                os.startfile(folder)  # type: ignore[attr-defined]
            else:
                QDesktopServices.openUrl(QUrl.fromLocalFile(folder))
        except OSError:
            self.notify("Klasör açılamadı.")

    # ---- bakım: kurulum türü ve kaldırma -------------------------------------------------------------------------
    def install_info(self) -> maintenance.InstallInfo:
        frozen = bool(getattr(sys, "frozen", False))
        return maintenance.install_info(sys.executable if frozen else None, os.path.isfile, frozen)

    def uninstall_block_reason(self) -> str:
        now = self.trusted.now()
        return maintenance.uninstall_blocked_reason(exit_locked=self.brain.exit_locked(now), hard_zone=self.brain.hard_zone(now))

    def request_uninstall(self) -> None:
        """Pera'yı kaldır: çıkış kapısından geçer (gerekçe + bekleme + kayıt; kilitli dönemde kapalı), sonra kaldırıcı açılır."""
        if self._quitting or self._dialog_open:
            return
        info = self.install_info()
        if info.kind != maintenance.INSTALLED or not info.uninstaller:
            self.notify("Bu kopya kurulum dosyasıyla kurulmamış; kaldırılacak bir kayıt yok.")
            return
        reason = self.uninstall_block_reason()
        if reason:
            self.notify(reason)
            return
        self._dialog_open = True
        try:
            ok = dialogs.ExitDialog(self.brain, self.trusted.now(), parent=self.window, uninstall=True).run(self.window)
        finally:
            self._dialog_open = False
        if not ok:
            return
        if winapi.launch_uninstaller(info.uninstaller):
            self._legit_exit = True
            self.quit()
        else:
            self.notify("Kaldırıcı başlatılamadı. Ayarlar > Uygulamalar'dan Pera'yı kaldırabilirsin.")

    # ---- çıkış --------------------------------------------------------------------------------------------------------
    def request_quit(self) -> None:
        if self._quitting or self._dialog_open:
            return
        self._dialog_open = True
        try:
            ok = dialogs.ExitDialog(self.brain, self.trusted.now(), parent=self.window).run(self.window)
        finally:
            self._dialog_open = False
        if ok:
            self._legit_exit = True
            self.quit()

    def quit(self) -> None:
        self._quitting = True
        try:
            if getattr(self, "_legit_exit", False):     # gerekçeyle çıkış: gözcü bu oturumda yeniden açmasın
                pera_guard.mark_legit_exit(paths.data_dir(), winapi.tick_count_ms(), int(time.time()))
            self.timer.stop()
            if self.hotkeys:
                if self._hotkey_filter:
                    self.app.removeNativeEventFilter(self._hotkey_filter)
                self.hotkeys.unregister_all()
            if self.tray_panel:
                self.tray_panel.hide()
            self.activity.stop()
            if self.pet:
                self.pet.stop()
            if self.corner:
                self.corner.stop()
            if self.tray:
                self.tray.hide()
            self.settings.save()
            self.store.close()
        finally:
            self.app.quit()


def _install_excepthook() -> None:
    def hook(exc_type, exc, tb):
        log.error("yakalanmamış hata: %s", "".join(traceback.format_exception(exc_type, exc, tb))[-1500:])
    sys.excepthook = hook


def _notify_running_instance() -> None:
    sock = QLocalSocket()
    sock.connectToServer(PIPE_NAME)
    if sock.waitForConnected(800):
        sock.write(b"show")
        sock.flush()
        sock.waitForBytesWritten(500)
    sock.disconnectFromServer()


def run(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    setup_logging()
    _install_excepthook()
    background = "--background" in argv
    guard = None
    data = paths.data_dir()
    was_legit = (data / pera_guard.LEGIT_EXIT_FILE).exists()
    if "--guard" in argv:
        # Gözcü görevi: Qt'yi açmadan önce karar ver. Pera zaten açıksa ya da gerekçeyle kapatıldıysa hemen çık.
        guard = winapi.acquire_single_instance("Pera.SingleInstance")
        if guard is None:
            return 0
        if pera_guard.legit_exit_active(data, winapi.tick_count_ms(), int(time.time())):
            early, _notes = Settings.load(data / "settings.json")
            if not pera_guard.must_ignore_legit_exit(early, dt.datetime.now()):
                return 0                    # zorunlu kapanışa uzaksa meşru çıkışa saygı duy
        background = True
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(brand.APP_ID)
        except Exception:
            pass
    app = QApplication(argv)
    app.setApplicationName(brand.APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(icons.app_icon())

    if guard is None:
        guard = winapi.acquire_single_instance("Pera.SingleInstance")
        if guard is None:
            _notify_running_instance()
            return 0
    pera_guard.clear_legit_exit(data)       # Pera çalışıyor: önceki meşru çıkış işareti geçersiz

    server = QLocalServer()
    QLocalServer.removeServer(PIPE_NAME)
    server.listen(PIPE_NAME)

    settings, notes = Settings.load(data / "settings.json", legacy_path=paths.legacy_dir() / "settings.json")
    store = Store(data / "pera.db")
    activity = ActivityService(settings, store)
    kv = winapi.RegistryKV()
    seen = max(float(store.get_meta("max_seen_epoch") or 0), float(kv.get("max_seen_epoch") or 0))
    trusted = TrustedClock(max_seen=seen)
    brain = Brain(settings, store, activity, clock=trusted.now, kv=kv)
    ctx = Ctx(settings, store, activity, brain)
    controller = Controller(app, settings, store, activity, brain, ctx, background, trusted=trusted,
                            was_legit_exit=was_legit)
    ctx.controller = controller
    server.newConnection.connect(lambda: (server.nextPendingConnection(), controller.show_window()))
    controller.start()
    if store.recovered_from_corruption:
        controller.notify("Veritabanı bozuktu; eski dosya yedeklendi ve yenisi açıldı.")
    for note in notes:
        controller.notify(note)
    settings.save()
    return app.exec()
