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
from .activity.webbridge import WebBridge
from .core.webtrack import WebTracker
from .core import exportdata
from .core.brain import KILL_MAX_GAP_S, Brain, Effect
from .core.weekly import build_weekly_summary
from .core import backup, crashguard, friendcode, pin as pin_logic, webcat, health, integrity, maintenance
from .core.clock import TrustedClock, day_bounds, fmt_duration, to_epoch
from .core.settings import Settings
from .core.store import SCHEMA_VERSION, Store
from .logs import get_logger, setup_logging
from .ui import dialogs, icons, theme
from .core import chime, focusstats
from .ui.context import Ctx
from .ui.corner import CornerWindow
from .ui.pet import PetWindow
from .ui.toast import ToastWindow
from .ui.capture import CaptureBox
from .core import capture as capture_logic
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
        self._warn_wavs: dict[int, bytes] = {}
        self._corner_ctx: tuple[float, dict] = (0.0, {})
        self.tray: QSystemTrayIcon | None = None
        self._toast: ToastWindow | None = None
        self.capture_box: CaptureBox | None = None
        self._capture_prev: int | None = None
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
    def _apply_os_motion(self) -> None:
        """Windows'ta pencere animasyonları kapalıysa Pera de bir kez \"Sakin\" başlar (K-41). Kullanıcı sonradan değiştirebilir;
        işaret konduktan sonra bir daha dokunulmaz."""
        ui = self.settings.get("ui")
        if ui.get("os_motion_checked"):
            return
        self.settings.update("ui", os_motion_checked=True, **({} if winapi.animations_enabled() else {"reduce_motion": True}))

    def start(self) -> None:
        self.apply_theme()
        first_run = not self.settings.get("setup_done")
        if first_run:
            wizard = dialogs.FirstRunWizard(self.settings)
            wizard.run()
            self.apply_theme()
        self.ctx.probe = self._make_probe()
        self.ctx.trusted = self.trusted
        self._apply_os_motion()
        self._startup_integrity(first_run)
        self._startup_kill_check()
        self._startup_crash_check()
        self._web_init()
        self.app.aboutToQuit.connect(self._mark_clean_exit)
        self.window = MainWindow(self.ctx)
        self.window.setWindowIcon(icons.app_icon())
        self.window.close_requested.connect(self.hide_to_tray)
        self._build_tray()
        self.tray_panel = TrayPanel(self)
        self.hotkeys = default_hotkeys(self.toggle_focus_hotkey, self.open_capture, self.toggle_corner_hotkey)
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
        elif section in ("web", "friends"):
            self.apply_web()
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

    # ---- tarayıcı eklentisi köprüsü ve arkadaş kartı (Tur 14, K-45; hepsi varsayılan kapalı) ---------------------
    def _web_init(self) -> None:
        self.web = WebTracker(self.store, winapi.dpapi_protect, winapi.dpapi_unprotect)
        self._web_bridge: WebBridge | None = None
        self.apply_web()

    def apply_web(self) -> None:
        """Ayara göre köprüyü başlatır/durdurur; +18 kapalıysa şifreli kayıtları siler."""
        cfg = self.settings.get("web")
        self.web.adult_enabled = bool(cfg["enabled"] and cfg["adult_level"] == "count")
        if not self.web.adult_enabled:
            self.web.clear_adult()
        bridge = self._web_bridge
        if bridge is not None and (not cfg["enabled"] or bridge.port != cfg["port"] or bridge.token != cfg["token"]):
            bridge.stop()
            self._web_bridge = bridge = None
        if cfg["enabled"] and bridge is None:
            if not cfg["token"]:
                import secrets
                self.settings.update("web", token=secrets.token_hex(16))
                self.settings.save()
                cfg = self.settings.get("web")
            bridge = WebBridge(cfg["port"], cfg["token"], lambda cat: self.web.push(cat, int(time.time())),
                               lambda ev: self.web.push_event(ev, int(time.time())))
            if bridge.start():
                self._web_bridge = bridge
            else:
                self.notify("Tarayıcı köprüsü başlatılamadı (bağlantı noktası dolu olabilir). Ayarlar › Takip ve gizlilik'ten başka bir numara dene.")

    def _web_step(self, now: dt.datetime) -> None:
        """Köprüden gelen türleri işler; en çok 15 sn'de bir kaydeder, günde bir eski kayıtları siler."""
        if self._ticks % 15:
            return
        day = now.date().isoformat()
        self.web.drain(day)
        self.web.save()
        if self._ticks % 3600 == 0:
            self.web.purge_old(day)

    def web_today_text(self) -> str:
        day = self.trusted.now().date().isoformat()
        secs = self.web.today(day)
        text = webcat.summary_text(secs, include_adult=self.web.adult_enabled)
        if self.web.adult_enabled:
            extra = webcat.adult_events_text(self.web.events["redirect"], self.web.events["proceed"])
            if extra:
                text = (text + "; " if text else "") + extra
        return text

    def friend_values(self) -> dict:
        """Kartta paylaşılacak sayılar (yalnızca seçilenler)."""
        fr = self.settings.get("friends")
        now = self.trusted.now()
        out: dict = {}
        lo, _ = day_bounds(now.date() - dt.timedelta(days=6))
        hi = to_epoch(now) + 1
        if fr["share_focus"]:
            rows = [r for r in self.store.focus_rows(lo, hi) if r.get("status") != "running"]
            out["focus_min_week"] = int(sum(max(0, (r.get("end_ts") or 0) - r["start_ts"]) for r in rows
                                            if r.get("kind") in ("focus", "focus_part")) // 60)
        if fr["share_tasks"]:
            out["tasks_done_week"] = int(self.store.tasks_done_between(lo, hi))
        return out

    def friend_card_text(self) -> str:
        fr = self.settings.get("friends")
        if not fr["self_id"]:
            self.settings.update("friends", self_id=friendcode.new_id())
            self.settings.save()
            fr = self.settings.get("friends")
        return friendcode.make_card(fr["self_id"], fr["nick"], self.friend_values(), to_epoch(self.trusted.now()))

    def copy_friend_card(self) -> None:
        try:
            text = self.friend_card_text()
        except friendcode.CardError as exc:
            self.notify(str(exc))
            return
        QApplication.clipboard().setText(text)
        self.notify("Kartın panoya kopyalandı. Arkadaşına gönder; yalnızca seçtiğin sayılar içinde.")

    def add_friend_from_clipboard(self) -> None:
        try:
            card = friendcode.parse_card(QApplication.clipboard().text())
            friends = friendcode.add_friend(self.friends_list(), card, self.settings.get("friends")["self_id"])
        except friendcode.CardError as exc:
            self.notify(str(exc))
            return
        self.store.set_json("friends", friends)
        self.settings_changed.emit()
        self.notify(f"{card['nick']} eklendi.")

    def friends_list(self) -> list[dict]:
        items = self.store.get_json("friends", []) or []
        return [f for f in items if isinstance(f, dict) and isinstance(f.get("id"), str) and isinstance(f.get("nick"), str)]

    def remove_friend(self, friend_id: str) -> None:
        self.store.set_json("friends", [f for f in self.friends_list() if f["id"] != friend_id])
        self.settings_changed.emit()

    def regenerate_web_token(self) -> None:
        import secrets
        self.settings.update("web", token=secrets.token_hex(16))
        self.settings.save()
        self.apply_web()
        self.settings_changed.emit()
        self.notify("Yeni anahtar üretildi; eklenti ayarlarına yeniden yapıştır.")

    def copy_web_token(self) -> None:
        tok = self.settings.get("web")["token"]
        if not tok:
            self.notify("Önce tarayıcı eklentisini aç.")
            return
        QApplication.clipboard().setText(tok)
        self.notify("Anahtar panoya kopyalandı; eklenti ayarlarına yapıştır.")

    def _startup_crash_check(self) -> None:
        """Çökme döngüsü (T13.2): üst üste beklenmedik kapanmalar varsa güvenli mod; dosya veritabanından ayrıdır."""
        path = paths.data_dir() / "starts.json"
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            text = None
        now_ts = to_epoch(self.trusted.now())
        entries = crashguard.record_start(crashguard.parse(text), now_ts)
        self._crash_entries = entries
        self.brain.safe_mode = crashguard.loop_detected(entries, now_ts)
        self._write_starts()
        if self.brain.safe_mode:
            log.error("çökme döngüsü algılandı; güvenli mod")
            self._start_notes.append("Pera üst üste beklenmedik kapandı. Güvenli moddayım: kapanış geri sayımı kısaltılmayacak. "
                                     "Sorun sürerse Sistem sağlığından hata raporunu gönder.")

    def _write_starts(self) -> None:
        try:
            (paths.data_dir() / "starts.json").write_text(crashguard.dump(self._crash_entries), encoding="utf-8")
        except OSError:
            pass

    def _mark_clean_exit(self) -> None:
        self.store.set_meta("clean_exit", "1")
        self._crash_entries = crashguard.record_clean_exit(getattr(self, "_crash_entries", []))
        self._write_starts()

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

    def copy_pear_report(self) -> None:
        """Pear görünürlük raporu (T12.1): tam ekran uygulamada Pear görünmüyorsa nedenini bulmak için. Yalnızca durum kodları ve pencere
        SINIF adı; başlık/içerik yok."""
        if self.pet is None:
            text = ("Pear görünürlük raporu\nPear şu anda kapalı. Pear sayfasından açıp bir uygulamayı tam ekran yaptıktan sonra raporu yeniden kopyala.")
        else:
            text = self.pet.visibility_report(brand.APP_VERSION)
        QApplication.clipboard().setText(text)
        self.notify("Pear raporu panoya kopyalandı.")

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
                                        self.store.get_meta("guard_exe"), exe, pera_guard.GUARD_INTERVAL_MIN)
            if plan == "install":
                xml = paths.data_dir() / "guard_task.xml"
                xml.write_text(pera_guard.build_task_xml(exe, pera_guard.GUARD_INTERVAL_MIN), encoding="utf-16")
                try:
                    if winapi.guard_task_install(str(xml), pera_guard.GUARD_TASK_NAME):
                        self.store.set_meta("guard_exe", pera_guard.stored_key(exe))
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

    def go(self, page: str, tab: str | None = None) -> None:
        """Sayfayı (ve isteğe bağlı sekmeyi) açar: derin bağlantı."""
        self.show_window()
        if self.window:
            self.window.show_page(page, tab)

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
        fm = self.brain.focus
        if fm.running and fm.state.kind == "break" and fm.state.move:
            self.skip_move_break()            # hareket molasında kısayol: sıradaki bloğa geç
        elif fm.running and fm.state.kind == "focus":
            self.stop_focus()
        else:
            self.start_focus(None)
        if self.tray_panel and self.tray_panel.isVisible():
            self.tray_panel.refresh()

    # ---- Yakala kutusu ve köşe kısayolları (Tur 11) ------------------------------------------------------
    def open_capture(self, mode: str = "park") -> None:
        """`Ctrl+Alt+N`: küçük, odak alan kutu; Enter kaydeder, Esc vazgeçer; kapanınca odak önceki pencereye döner."""
        if self.capture_box is None:
            self.capture_box = CaptureBox()
            self.capture_box.submitted.connect(self._capture_submitted)
            self.capture_box.closed.connect(self._capture_closed)
        if self.capture_box.isVisible():
            self.capture_box.finish()
            return
        self._capture_prev = winapi.foreground_handle()          # yalnızca tutamaç sayısı; başlık/içerik okunmaz
        self.capture_box.open_at_center(mode, can_purpose=self.brain.focus.running and self.brain.focus.state.kind == "focus")

    def _capture_submitted(self, mode: str, text: str) -> None:
        fm = self.brain.focus
        ok, why = capture_logic.can_save(text, mode, fm.running and fm.state.kind == "focus")
        if not ok:
            self.capture_box.show_note(why)
            return
        try:
            if mode == "park":
                self.store.parked_add(text, to_epoch(self.trusted.now()))
            else:
                self.store.focus_set_purpose(fm.state.session_id, text)
                if self.corner:
                    self.corner.reset_purpose()
        except ValueError as exc:                                  # ParkedFull (en çok 50): kullanıcıya söylenir, kayıt silinmez
            self.capture_box.show_note(str(exc) or "Liste dolu.")
            return
        if self.corner:
            self.corner.flash(capture_logic.ack(mode))
            self.corner.refresh()
        if self.window:
            self.window.refresh_current(True)
        self.capture_box.finish()

    def _capture_closed(self) -> None:
        winapi.restore_foreground(self._capture_prev)
        self._capture_prev = None

    def toggle_corner_hotkey(self) -> None:
        """`Ctrl+Alt+K`: Odak Köşesi'ni göster/gizle (ayarı değiştirir; kapalıyken odak başlasa da çıkmaz)."""
        on = bool(self.settings.get("corner", "enabled"))
        self.set_setting("corner", "enabled", not on)
        self.notify("Odak Köşesi gizlendi (Ctrl+Alt+K ile geri gelir)." if on else "Odak Köşesi açıldı.")

    def _corner_distract(self) -> None:
        count = self.record_distraction()
        if self.corner:
            self.corner.flash("Not aldım" if count else "Not aldım")

    # ---- Odak Köşesi ---------------------------------------------------------------------------------------
    def _start_corner(self) -> None:
        """Köşe penceresi. Hata verirse uygulama etkilenmez: pencere kapanır, kullanıcıya bildirilir, günlüğe yazılır."""
        try:
            self.corner = CornerWindow(self.brain, self.settings, self.store, self.trusted.now,
                                       context_fn=self._corner_context, night_open_fn=self._night_open)
            self.corner.moved_to.connect(self._corner_moved)
            self.corner.distract_requested.connect(self._corner_distract)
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

    def preview_move_alert(self, level: int) -> None:
        """Ayarlardaki \"Dinle\" düğmesi: uyarı sesini önizler. Kullanıcının kendi isteğidir; bağlam kuralları uygulanmaz."""
        wav = self._warn_wavs.get(level)
        if wav is None:
            wav = self._warn_wavs[level] = chime.make_warn_wav(level)
        winapi.play_wav(wav)

    def _play_move_alert(self, level: int) -> None:
        """Hareket molasına son 5/1 dk: sakin kısa ses (K-40). Sunumda ve tam ekran oyunda çalmaz; kart/bildirim açılmaz."""
        ctx = self._corner_context()
        if ctx.get("fullscreen") or ctx.get("quiet"):
            return
        wav = self._warn_wavs.get(level)
        if wav is None:
            wav = self._warn_wavs[level] = chime.make_warn_wav(level)
        winapi.play_wav(wav)

    # ---- maskot ----------------------------------------------------------------------------------------------
    def _set_pet(self, on: bool) -> None:
        if on:
            try:
                if self.pet is None:
                    self.pet = PetWindow(self.brain, self.settings)
                    self.pet.failed.connect(self._pet_failed)
                    self.pet.set_anchor_provider(self._pet_anchor)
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

    def _pet_anchor(self):
        """Pear'ın masa sahnesi için Odak Köşesi konumu ((sol, üst, sağ, alt) fiziksel px, köşe) ya da None."""
        return self.corner.stage_anchor() if self.corner else None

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
            self._web_step(now)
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
            elif e.kind == "move_alert":
                self._play_move_alert(int(e.data.get("level", 300)))

    # Bilgi amaçlı bildirimler: "Yalnız Windows" kipinde Pera kartı açılmaz (düğmesi gerekenler yine kartla gelir).
    INFO_ONLY_KINDS = frozenset({"eye", "walk", "night_report", "break_done", "awareness_info", "screen", "ifthen", "move_done", "comeback", "countdown"})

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
        toast.present(self._toast_pos(toast))

    def _toast_pos(self, toast) -> tuple[int, int] | None:
        """Kart Odak Köşesi açıkken onun ekran ortasına bakan yanına, Pear'a binmeden yerleşir (T11.1); yoksa eski sağ alt."""
        if self.corner is None:
            return None
        try:
            toast.adjustSize()
            reserve = None
            if self.pet is not None and self.pet.isVisible():
                g = self.pet.frameGeometry()
                reserve = (g.x(), g.y(), g.x() + g.width(), g.y() + g.height())
            return self.corner.toast_rect((toast.width(), toast.height()), reserve)
        except Exception:
            log.exception("bildirim konumu hesaplanamadı")
            return None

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
        elif action == "skip_move":
            self.skip_move_break()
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
    def start_focus(self, minutes: int | None, purpose: str = "", start_delay_s: int | None = None) -> None:
        ts = to_epoch(self.trusted.now())
        note = self._resume_note_to_show(ts)
        self.brain.focus.start_focus(ts, minutes, purpose, start_delay_s)
        if note:
            self.show_toast({"kind": "info", "title": "Kaldığın yer", "body": note[1], "actions": [("dismiss", "Tamam")],
                             "timeout_s": 10})
            self.store.set_meta("resume_note_shown", str(note[0]))
        if self.window:
            self.window.refresh_current(True)

    def _resume_note_to_show(self, ts: int) -> tuple[int, str] | None:
        """Yeni odak başlarken, Pera penceresi kapalıysa son oturumdan "kaldığın yer" notunu bir kez göster (Tur 7, T7.3).
        Pencere açıksa Odak sayfasında zaten görünür. Not metni günlüğe yazılmaz."""
        if self.window is not None and self.window.isVisible():
            return None
        latest = self.store.latest_reflection(ts - focusstats.RESUME_NOTE_MAX_AGE_S)
        if latest is None or self.store.get_meta("resume_note_shown") == str(latest["id"]):
            return None
        text = focusstats.resume_note(latest, ts, self.store.focus_rows(latest["ts"], ts + 1))
        return (latest["id"], text) if text else None

    def record_distraction(self) -> int | None:
        """"Dağıldım" dokunuşu (kullanıcının beyanı). Yeni sayı ya da None (odakta değil / çift dokunuş)."""
        count = self.brain.focus.record_distraction(to_epoch(self.trusted.now()))
        if self.window:
            self.window.refresh_current(True)
        return count

    def open_focus_reflection(self) -> None:
        session_id = self.brain.focus.last_completed_session_id
        if session_id is None or self._dialog_open:
            return
        self._dialog_open = True
        if self.pet:
            self.pet.cue("writing")                  # kapanış notu kutusu açık: Pear de yazar (09 §6)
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

    def skip_move_break(self) -> None:
        """Hareket molasını atla: sıradaki blok hemen başlar (tuş/fare hiçbir zaman engellenmez)."""
        if self.brain.focus.skip_move_break(to_epoch(self.trusted.now())):
            self.brain.pet_move_skipped()               # yalnızca art arda atlamalar sayılır (Pear küsmesi, 10 §7)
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

    def open_extension_folder(self) -> None:
        folder = str(paths.resource_path("extension"))
        try:
            if os.name == "nt":
                os.startfile(folder)  # type: ignore[attr-defined]
            else:
                QDesktopServices.openUrl(QUrl.fromLocalFile(folder))
        except OSError:
            self.notify("Klasör açılamadı.")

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

    # ---- PIN (T13.6): ek sürtünme, güvenlik sınırı değil ------------------------------------------------------
    def pin_enabled(self) -> bool:
        sec = self.settings.get("security")
        return pin_logic.is_set(sec["pin_hash"], sec["pin_salt"])

    def require_pin(self, title: str) -> bool:
        """PIN açıksa sorar; kapalıysa True. Gece kapıları ayrıdır, buradan geçmek onları atlatmaz."""
        if not self.pin_enabled():
            return True
        sec = self.settings.get("security")
        attempts = getattr(self, "_pin_attempts", None)
        if attempts is None:
            attempts = self._pin_attempts = pin_logic.Attempts()
        check = lambda text: attempts.check(text, sec["pin_hash"], sec["pin_salt"], int(time.time()))
        dlg = dialogs.PinDialog(title, "Devam etmek için PIN'ini gir.", check=check, parent=self.window,
                                forgot=self.forgot_pin)
        return bool(dlg.run(self.window))

    def set_pin(self) -> None:
        if self.pin_enabled() and not self.require_pin("PIN'i değiştir"):
            return
        dlg = dialogs.PinDialog("Yeni PIN", "4–8 haneli bir PIN seç. Çıkış, kaldırma ve yedekten geri yükleme öncesi sorulur. "
                                "Bu bir güvenlik sınırı değil, ek bir duraklamadır.", confirm=True, parent=self.window)
        if not dlg.run(self.window):
            return
        h, salt = pin_logic.make(dlg.pin)
        self.settings.update("security", pin_hash=h, pin_salt=salt)
        self.settings.save()
        self.settings_changed.emit()
        self.notify("PIN kaydedildi.")

    def clear_pin(self) -> None:
        if not self.pin_enabled() or not self.require_pin("PIN'i kaldır"):
            return
        self.settings.update("security", pin_hash="", pin_salt="")
        self.settings.save()
        self.settings_changed.emit()
        self.notify("PIN kaldırıldı.")

    def forgot_pin(self) -> None:
        """PIN'i unuttum: gerekçe yazılır (kayda geçer), PIN silinir. PIN bir güvenlik sınırı değildir."""
        dlg = dialogs.ReasonDialog("PIN'i unuttum", "PIN silinir ve yeniden kurabilirsin. Neden silmek istediğini yaz.",
                                   "PIN'i sil", self.brain.min_reason(), danger=True, parent=self.window)
        if dlg.run(self.window):
            self.store.log_reminder(to_epoch(self.trusted.now()), "pin_reset", "")
            self.settings.update("security", pin_hash="", pin_salt="")
            self.settings.save()
            self.settings_changed.emit()
            self.notify("PIN silindi.")

    # ---- yedekleme (T13.1) ----------------------------------------------------------------------------------------
    def backup_data(self) -> None:
        from pathlib import Path
        now = self.trusted.now()
        default = os.path.join(os.path.expanduser("~"), f"pera-yedek-{now.strftime('%Y-%m-%d')}.zip")
        path, _ = QFileDialog.getSaveFileName(self.window, "Yedek al", default, "Pera yedeği (*.zip)")
        if not path:
            return
        try:
            self.settings.save()
            backup.create_backup(paths.data_dir(), Path(path), to_epoch(now), brand.APP_VERSION, SCHEMA_VERSION)
            self.notify("Yedek kaydedildi. Gerekçeler ve görev metinleri de içindedir; güvenli bir yerde sakla.")
        except (OSError, backup.BackupError) as exc:
            log.error("yedek alınamadı (%s)", type(exc).__name__)
            self.notify(str(exc) if isinstance(exc, backup.BackupError) else "Yedek yazılamadı. Başka bir konum dene.")

    def restore_data(self) -> None:
        from pathlib import Path
        if self._quitting or self._dialog_open:
            return
        path, _ = QFileDialog.getOpenFileName(self.window, "Yedekten geri yükle", os.path.expanduser("~"), "Pera yedeği (*.zip)")
        if not path:
            return
        try:
            manifest = backup.read_manifest(Path(path), SCHEMA_VERSION)
        except backup.BackupError as exc:
            self.notify(str(exc))
            return
        if not self.require_pin("Yedekten geri yükle"):
            return
        if not self.confirm("Yedekten geri yükle",
                            f"Verilerin bu yedekle (Pera {manifest.get('app_version', '?')}) değiştirilir ve Pera yeniden açılmanı ister. "
                            "Uyku kuralların, haftalık hakkın ve deneme kaydın sıfırlanmaz. Şimdiki verin yan dosyaya saklanır.",
                            "Geri yükle", True):
            return
        try:
            backup.stage_restore(Path(path), paths.data_dir(), SCHEMA_VERSION)
        except (OSError, backup.BackupError) as exc:
            self.notify(str(exc) if isinstance(exc, backup.BackupError) else "Yedek kopyalanamadı.")
            return
        self.notify("Yedek hazır. Pera'yı kapatıp yeniden aç; geri yükleme açılışta uygulanır.")

    # ---- taşınabilir kopya temizliği (T13.5) -----------------------------------------------------------------------
    def request_cleanup(self) -> None:
        """Pera'yı temizle: çıkış kapısından geçer; Windows ile başlama kaydı ve gözcü görevi silinir, Pera kapanır."""
        if self._quitting or self._dialog_open:
            return
        if not maintenance.cleanup_available(self.install_info().kind):
            self.notify("Temizleme yalnızca kurulmamış (taşınabilir) kopya için.")
            return
        reason = self.uninstall_block_reason()
        if reason:
            self.notify(reason.replace("kaldırılamaz", "temizlenemez"))
            return
        if not self.require_pin("Pera'yı temizle"):
            return
        self._dialog_open = True
        try:
            ok = dialogs.ExitDialog(self.brain, self.trusted.now(), parent=self.window, cleanup=True).run(self.window)
        finally:
            self._dialog_open = False
        if not ok:
            return
        winapi.set_autostart(brand.RUN_KEY_VALUE, False)
        winapi.guard_task_remove(pera_guard.GUARD_TASK_NAME)
        self.store.set_meta("guard_exe", "")
        self.settings.update("startup", launch_on_login=False)
        self.settings.save()
        self._legit_exit = True
        self.quit()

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
        if not self.require_pin("Pera'yı kaldır"):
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
        if not self.brain.exit_locked(self.trusted.now()) and not self.require_pin("Pera'dan çık"):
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
            try:
                self.web.drain(self.trusted.now().date().isoformat())
                self.web.save()
                if self._web_bridge:
                    self._web_bridge.stop()
            except Exception:
                pass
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

    restore_notes = backup.apply_pending(data, SCHEMA_VERSION)      # Store açılmadan önce (T13.1)
    settings, notes = Settings.load(data / "settings.json", legacy_path=paths.legacy_dir() / "settings.json")
    notes = list(restore_notes) + list(notes)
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
