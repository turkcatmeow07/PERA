"""Gerçek PySide6 ile arayüz duman testi (ekransız). Derleme sırasında çalışır.

Tüm sayfaları ve açılır kutuları oluşturur, maskotu bir kaç adım çalıştırır ve
pencerenin ekran görüntülerini build/smoke/ altına kaydeder. Hata olursa 1 ile çıkar.
"""
from __future__ import annotations

import datetime as dt
import os
import sys
import tempfile
import traceback
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["PERA_BLOCK_OS_SHUTDOWN"] = "1"  # duman testi bilgisayarı asla kapatmaz
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
tmp = tempfile.mkdtemp(prefix="pera-smoke-")
os.environ["PERA_DATA_DIR"] = tmp


def main() -> int:
    from PySide6.QtWidgets import QApplication

    from pera.activity.service import ActivityService
    from pera.core.brain import Brain
    from pera.core.settings import Settings
    from pera.core.store import Store
    from pera.ui import dialogs, icons, theme
    from pera.ui.context import Ctx
    from pera.ui.pet import PetWindow
    from pera.ui.toast import ToastWindow
    from pera.ui.window import MainWindow
    from pera.ui.traypanel import TrayPanel

    app = QApplication([])
    out = ROOT / "build" / "smoke"
    out.mkdir(parents=True, exist_ok=True)
    now = dt.datetime(2026, 11, 6, 22, 10)
    for mode in ("light", "dark"):
        theme.set_theme(mode)
        app.setStyleSheet(theme.stylesheet())
        settings, _ = Settings.load(None)
        settings.update("tracking", enabled=True)
        store = Store(":memory:")
        activity = ActivityService(settings, store)
        brain = Brain(settings, store, activity, clock=lambda: now)
        ctx = Ctx(settings, store, activity, brain)

        from pera.core import maintenance as _mt

        class Ctl:
            def install_info(self):      # koyu tema: kurulu (Kaldır düğmesi görünür), gündüz: taşınabilir
                if mode == "dark":
                    return _mt.InstallInfo(_mt.INSTALLED, "C:\\Pera\\unins000.exe")
                return _mt.InstallInfo(_mt.PORTABLE)

            def uninstall_block_reason(self):
                return ""

            def __getattr__(self, name):
                return lambda *a, **k: (True if name in ("guarded_toggle", "confirm") else (True, "ok") if name == "test_aw" else None)

        ctx.controller = Ctl()
        base = int(now.timestamp()) - 6 * 3600
        for i in range(0, 6 * 3600, 600):
            store.add_pc_on(base + i, base + i + 600)
            store.add_activity("pera", "active" if (i // 600) % 5 else "idle", "code.exe" if i % 1200 else "chrome.exe",
                               base + i, base + i + 540)
        for i, text in enumerate(("Raporu bitir", "Faturayı öde", "Anneyi ara", "Dolabı topla", "Kitabın son bölümünü oku")):
            store.task_add(text, int(now.timestamp()) + i)
        settings.update("ifthen", rules=[{"when": "focus_end", "text": "Pencereden dışarı bakacağım"},
                                         {"when": "time", "at": "21:30", "text": "Telefonu şarja takacağım"},
                                         {"when": "night_card", "text": "Yarının ilk işini bir satıra yazacağım"}])
        if mode == "dark":                  # koyu tema: "Sakin" profili seçili görünüm
            from pera.core import profiles as _pf
            for _s, _k, _v in _pf.values_for("calm"):
                settings.update(_s, **{_k: _v})
        for i, (kind, title, body) in enumerate([("eye", "Yavaş yavaş göz kır", "Kapakların tam kapanacak şekilde on kez yavaşça göz kır."),
                                                  ("walk", "Yemekten sonra kısa yürüyüş", "Beş dakikalık hafif bir yürüyüş genelde iyi gelir."),
                                                  ("night_report", "Dün gece", "Yatma saatinden sonra bilgisayar 40 dk açık kaldı.")]):
            nid = store.notif_add(1_800_000_000 + i * 60, kind, title, body)
        store.notif_mark_read([nid], 1_800_000_500)
        win = MainWindow(ctx)
        win.set_unread(store.notif_unread_count())
        win.show()
        for key in ("overview", "daily", "usage", "focus", "night", "notifications", "health", "mascot", "settings"):
            win.show_page(key)
            app.processEvents()
            win.pages[key].refresh(True)
            win.grab().save(str(out / f"{mode}-{key}.png"))
            if key in ("focus", "settings", "health", "daily"):      # uzun sayfaların tamamı (kaydırılan kısım dahil)
                old_size = win.size()
                win.resize(1040, 2400)
                app.processEvents()
                win.grab().save(str(out / f"{mode}-{key}-full.png"))
                win.resize(old_size)
                app.processEvents()
        brain.set_hard_day(True, now)            # zor gün görünümü: tek küçük hedef, sırada bekleyen açık işler
        win.show_page("daily")
        win.pages["daily"].refresh(True)
        win.resize(1040, 2400)
        app.processEvents()
        win.grab().save(str(out / f"{mode}-daily-harddays-full.png"))
        win.resize(1040, 720)
        brain.set_hard_day(False, now)
        win.pages["daily"].refresh(True)
        # --- Odak Köşesi: odak, mini, mola (nefes + söz + aklıma takılanlar), tamamlandı, boşta, süre gizli, orijinal kartı ---
        from pera.core.clock import to_epoch as _ep
        from pera.ui.corner import CornerWindow
        t0 = _ep(now)
        for text in ("Faturayı öde", "Anneye mesaj at", "Yeni mikrofon fiyatlarına bak", "Dördüncü not (gösterilmez)"):
            store.parked_add(text, t0)
        clock = {"t": now + dt.timedelta(seconds=95)}
        corner = CornerWindow(brain, settings, store, lambda: clock["t"], rng=__import__("random").Random(4))
        corner.areas = lambda: [__import__("pera.core.corner", fromlist=["Area"]).Area("smoke", (0, 0, 1920, 1040), True)]

        def shot(name):
            corner.refresh(); app.processEvents(); corner.refresh()
            corner.grab().save(str(out / f"{mode}-corner-{name}.png"))
        brain.focus.start_focus(t0, minutes=25, purpose="Raporun giriş bölümünü bitir")
        shot("focus")
        settings.update("corner", size="mini"); shot("mini")
        settings.update("corner", size="auto", hide_time=True); shot("hide-time")
        settings.update("corner", hide_time=False)
        clock["t"] = now + dt.timedelta(minutes=24, seconds=20)
        shot("focus-last-minute")
        brain.focus.stop(t0); brain.focus.start_break(t0, minutes=5)
        clock["t"] = now + dt.timedelta(seconds=40)
        shot("break")
        corner.soz = next(s for s in corner._queue.items if s.orig)       # Orijinali gör: ayrı küçük pencere
        corner._open_card(); corner._card.show_for(corner.soz); app.processEvents()
        corner._card.grab().save(str(out / f"{mode}-corner-original-card.png"))
        corner._card.close()
        settings.update("corner", show_parked=0, breath=False, quotes=False); shot("break-minimal")
        settings.update("corner", show_parked=3, breath=True, quotes=True)
        brain.focus.stop(t0)
        brain.focus.last_done = ("focus_done", t0)
        clock["t"] = now + dt.timedelta(seconds=3); shot("done")
        clock["t"] = now + dt.timedelta(seconds=60)
        settings.update("corner", pinned=True); shot("pinned-idle")
        settings.update("corner", pinned=False)
        corner.stop()
        panel = TrayPanel(type("TrayController", (), {
            "settings": settings, "store": store, "brain": brain, "window": win,
            "start_focus": lambda *_: None, "open_snooze": lambda: None,
            "end_snooze": lambda: None, "show_window": lambda: None,
        })())
        panel.refresh()
        panel.grab().save(str(out / f"{mode}-tray-panel.png"))
        data = brain.manual_shutdown_prompt(now).data
        for dlg in (dialogs.SnoozeDialog(brain, now), dialogs.PostponeDialog(brain, now),
                    dialogs.ExitDialog(brain, now), dialogs.ShutdownDialog(brain, data),
                    dialogs.FocusReflectionDialog(), dialogs.ReasonDialog("Başlık", "Mesaj", "Tamam", 20),
                    dialogs.FirstRunWizard(settings),
                    dialogs.ForcedShutdownDialog({"title": "Ne işin var burada?", "body": "Bilgisayarı neden açtın ki, geri kapatıcam ben?", "countdown_s": 20}),
                    dialogs.ExitDialog(brain, dt.datetime(2026, 11, 6, 15, 0)),
                    dialogs.ExitDialog(brain, dt.datetime(2026, 11, 7, 3, 0))):
            dlg.adjustSize()
            dlg.grab().save(str(out / f"{mode}-{type(dlg).__name__}.png"))
        night = dt.datetime(2026, 11, 7, 3, 0)         # uyku bölgesi; deneme haftası kapalı Brain'de çıkış kilidi gerçekten kilitli
        lock_brain = Brain(settings, store, activity, clock=lambda: night, trial=False)
        assert lock_brain.exit_locked(night), "çıkış kilidi 03:00'te kilitli olmalı"
        for tag, dlg in (("uninstall", dialogs.ExitDialog(brain, now, uninstall=True)),
                         ("uninstall-blocked", dialogs.ExitDialog(lock_brain, night, uninstall=True))):
            dlg.adjustSize()
            dlg.grab().save(str(out / f"{mode}-ExitDialog-{tag}.png"))
        toast = ToastWindow({"kind": "pre", "title": "Kapanışa 15 dakika", "body": "Açık dosyalarını kaydet.",
                             "actions": [("snooze", "Sustur"), ("dismiss", "Tamam")], "timeout_s": 5})
        toast.adjustSize()
        toast.grab().save(str(out / f"{mode}-toast.png"))
        pet = PetWindow(brain, settings)
        pet._setup()
        for _ in range(40):
            pet._step()
        pet.cue("done")
        for _ in range(10):
            pet._step()
        icons.tray_icon(True).pixmap(32, 32).save(str(out / "tray-light.png"))
        icons.tray_icon(False).pixmap(32, 32).save(str(out / "tray-dark.png"))
        win.close_requested.connect(lambda: None)
        win.hide()
        store.close()
    print("UI duman testi geçti. Ekran görüntüleri:", out)
    return 0


if __name__ == "__main__":
    import sys
    try:
        code = main()
    except Exception:
        traceback.print_exc()
        sys.stdout.flush(); sys.stderr.flush()
        os._exit(1)
    # Qt nesneleri yorumlayıcı kapanırken bazen çöker; test sonucu zaten belli, bu yüzden doğrudan çık.
    sys.stdout.flush(); sys.stderr.flush()
    os._exit(int(code or 0))
