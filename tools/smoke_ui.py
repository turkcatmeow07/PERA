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
        settings.update("ui", transitions=False)          # ekran görüntüleri geçiş ortasında alınmasın (geçiş davranışı test_nav_motion'da)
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
            tid = store.task_add(text, int(now.timestamp()) + i)
            if i == 0:
                store.task_set_floor(tid, "Yalnızca giriş bölümünü yaz")                       # T8.1 taban hedef
        store.daily_checkin_update(now.date().isoformat(), int(now.timestamp()), plan_focus_min=120)         # T8.3
        store.deadline_add("Elektrik makineleri sınavı", (now.date() + dt.timedelta(days=12)).isoformat(), 1800, int(now.timestamp()))
        store.deadline_add("Proje teslimi", (now.date() + dt.timedelta(days=1)).isoformat(), 240, int(now.timestamp()))     # T8.4
        # Tur 10 (4.24.0): gün tipi, ileri tarihli plan, sabit saatler, enerji, oyunlar
        settings.update("daytype", enabled=True, weekday_plan_min=240, weekday_focus_min=50, weekday_break_min=10, weekend_plan_min=60)
        settings.update("games", apps=["valorant.exe", "cs2.exe"])
        for k, (txt, ahead) in enumerate((("Raporun ilk taslağı", 1), ("Lab föyünü bitir", 3), ("Kitabı iade et", 5))):
            store.task_add(txt, int(now.timestamp()) + 50 + k, plan_day=(now.date() + dt.timedelta(days=ahead)).isoformat())
        for label_, a, b, days in (("Ders", "09:00", "12:00", "1111100"), ("Namaz", "13:10", "13:30", "1111111"), ("Vardiya", "17:00", "21:00", "1111111")):
            store.anchor_add(label_, a, b, days, int(now.timestamp()))
        for back in range(1, 25):
            day = (now.date() - dt.timedelta(days=back)).isoformat()
            if back % 3:
                store.daily_checkin_update(day, int(now.timestamp()), energy=1 + (back * 7) % 5, phone_min=60 + (back * 17) % 180)
            if back % 8 == 0:
                store.set_meta(f"hard_day:{day}", "1")
        settings.update("countdown", caffeine_on=True, screen_on=True, screen_mode="clock", screen_at="22:15")           # T8.5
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
            if key == "daily":                 # uzun sayfa: tüm bölümler tek görüntüde (Tur 8)
                holder = win.pages[key].widget()
                holder.resize(1000, holder.sizeHint().height())
                app.processEvents()
                holder.grab().save(str(out / f"{mode}-daily-full.png"))
            if key in ("focus", "settings", "health", "daily"):      # uzun sayfaların tamamı (kaydırılan kısım dahil)
                old_size = win.size()
                win.resize(1040, 2400)
                app.processEvents()
                win.grab().save(str(out / f"{mode}-{key}-full.png"))
                win.resize(old_size)
                app.processEvents()
        from pera.ui.capture import CaptureBox as _CB                 # Tur 11: yakala kutusu
        cb = _CB(); cb.open_at_center("park", can_purpose=True); cb.edit.setText("Faturayı ödemeyi unutma"); app.processEvents()
        cb.grab().save(str(out / f"{mode}-capture-box.png")); cb.finish()
        win.show_page("usage")                                     # Tur 10: Geçmiş › Gün dokusu ve raporlar
        win.pages["usage"].open_tab("Gün dokusu ve raporlar")
        win.pages["usage"].refresh(True)
        win.resize(1040, 2000)
        app.processEvents()
        win.grab().save(str(out / f"{mode}-usage-texture-full.png"))
        from pera.ui.cardview import render as _render_card
        from pera.core import history_views as _hv
        _render_card(_hv.week_card(brain, now)).save(str(out / f"{mode}-week-card.png"))
        win.pages["usage"].open_tab("Kullanım")
        win.resize(1040, 720)
        brain.set_hard_day(True, now)            # zor gün görünümü: tek küçük hedef, sırada bekleyen açık işler
        win.show_page("daily")
        win.pages["daily"].refresh(True)
        win.resize(1040, 2400)
        app.processEvents()
        win.grab().save(str(out / f"{mode}-daily-harddays-full.png"))
        win.resize(1040, 720)
        brain.set_hard_day(False, now)
        win.pages["daily"].refresh(True)
        # --- Odak ölçümleri (Tur 7): planlama süresi, kesintisiz odak, "Dağıldım" düğmesi, "Kaldığın yer" notu ---
        from pera.core.clock import to_epoch as _ep0
        e0 = _ep0(now)
        sid = store.focus_start("focus", 1500, e0 - 3600, purpose="Rapor giriş", start_delay_s=75)
        store.focus_end(sid, e0 - 3600 + 1500, "completed")
        store.focus_distraction(sid, 600)
        store.focus_set_reflection(sid, "2. bölümün sonundayım; sırada grafik var.")
        win.resize(1040, 1100)
        win.show_page("focus")
        win.pages["focus"].refresh(True)
        app.processEvents()
        win.grab().save(str(out / f"{mode}-focus-measures-idle.png"))
        win.resize(1040, 1500)
        for tab in ("Hareket molası", "Ayarlar"):                                   # 4.23.0: Odak sayfası sekmeleri
            win.pages["focus"].open_tab(tab); app.processEvents()
            win.grab().save(str(out / f"{mode}-focus-tab-{tab.split()[0].lower()}.png"))
        win.pages["focus"].open_tab("Oturum"); app.processEvents()
        from pera.ui.pages import night as _night, settings_page as _settings
        for key, names in (("night", _night.TABS), ("settings", _settings.TABS)):  # 4.23.0: Gece ve Ayarlar sekmeleri
            win.show_page(key)
            for i, tab in enumerate(names):
                win.pages[key].open_tab(tab); app.processEvents()
                win.grab().save(str(out / f"{mode}-{key}-tab{i + 1}.png"))
                if key == "settings" and i == 2:               # 4.27.0: Takip ve gizlilik sekmesi uzun; tarayıcı eşlikçisi/+18/arkadaş bölümleri
                    old_size = win.size()
                    win.resize(1040, 3000)
                    app.processEvents()
                    win.grab().save(str(out / f"{mode}-settings-tab3-full.png"))
                    win.resize(old_size)
                    app.processEvents()
            win.pages[key].open_tab(names[0])
        win.show_page("focus"); win.pages["focus"].open_tab("Hareket molası"); app.processEvents()   # 4.23.0: arama ve ℹ balonu
        win.sidebar.search.setText("hareket"); app.processEvents()
        win.grab().save(str(out / f"{mode}-search-results.png"))
        win.sidebar.search.clear(); app.processEvents()
        from pera.ui.widgets import InfoButton
        info = win.pages["focus"].findChildren(InfoButton)[0]
        info.show_info(); app.processEvents()
        info._popup.grab().save(str(out / f"{mode}-info-popup.png"))
        info._popup.close()
        win.show_page("health"); app.processEvents()
        win.grab().save(str(out / f"{mode}-health-sub.png"))
        win.show_page("focus")
        win.resize(1040, 1100)
        brain.focus.start_focus(e0, minutes=25, purpose="Grafik")
        win.pages["focus"].distract_info.setText("Not aldım (1). Dönmen yeter, devam.")
        win.pages["focus"].refresh(True)
        win.pages["focus"].distract_info.setText("Not aldım (1). Dönmen yeter, devam.")
        app.processEvents()
        win.grab().save(str(out / f"{mode}-focus-measures-running.png"))
        brain.focus.stop(e0)
        win.resize(1040, 720)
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
        longest = max(corner._focus_queue.items, key=lambda x: len(x.text))        # odakta söz: en uzun söz 2 satıra sığar/kesilir
        corner.soz, corner._soz_ts = longest, _ep(clock["t"]); shot("focus-long-quote")
        brain.focus.stop(t0); brain.focus.start_focus(t0, minutes=25)
        shot("focus-no-purpose")                                                     # amaçsız: söz amaç satırının yerine oturur
        settings.update("corner", quotes_focus=False); shot("focus-no-quote")
        settings.update("corner", quotes_focus=True)
        brain.focus.stop(t0); brain.focus.start_focus(t0, minutes=25, purpose="Raporun giriş bölümünü bitir")
        settings.update("corner", size="mini"); shot("mini")
        settings.update("corner", size="auto", hide_time=True); shot("hide-time")
        settings.update("corner", hide_time=False)
        clock["t"] = now + dt.timedelta(minutes=24, seconds=20)
        shot("focus-last-minute")
        brain.focus.stop(t0); brain.focus.start_break(t0, minutes=5)
        clock["t"] = now + dt.timedelta(seconds=40)
        shot("break")
        import time as _time
        settings.update("corner", breath_pattern="4-7-8")                  # nefes düzeni 4-7-8: tut evresi (6 sn)
        corner._break_started = _time.monotonic() - 6; shot("break-478-hold")
        settings.update("corner", breath_pattern="4-6")
        corner.soz = next(s for s in corner._queue.items if s.orig)       # Orijinali gör: ayrı küçük pencere
        corner._open_card(); corner._card.show_for(corner.soz); app.processEvents()
        corner._card.grab().save(str(out / f"{mode}-corner-original-card.png"))
        corner._card.close()
        settings.update("corner", show_parked=0, breath=False, quotes=False); shot("break-minimal")
        settings.update("corner", show_parked=3, breath=True, quotes=True)
        brain.focus.stop(t0)
        brain.focus.start_focus(t0, minutes=90, purpose="Üç blok")           # oturum modu: 30 dk sonra 5 dk hareket molası
        brain.focus.tick(t0 + 30 * 60)
        clock["t"] = now + dt.timedelta(minutes=31); shot("move-break")
        brain.focus.stop(t0)
        brain.focus.start_focus(t0, minutes=90, purpose="Üç blok")           # 4.23.0: ana sayaç net süre, alt satır hareket molasına kalan
        clock["t"] = now + dt.timedelta(seconds=5); shot("session-start")
        clock["t"] = now + dt.timedelta(minutes=25, seconds=30); shot("session-warn5")      # son 5 dk: yumuşak vurgu
        clock["t"] = now + dt.timedelta(minutes=29, seconds=20); shot("session-warn1")      # son 1 dk: belirgin
        settings.update("corner", size="mini"); shot("session-mini")
        settings.update("corner", size="auto")
        brain.focus.stop(t0); brain.focus.start_focus(t0, minutes=90)
        brain.focus.tick(t0 + 30 * 60); brain.focus.tick(t0 + 30 * 60 + 5 * 60)
        brain.focus.tick(t0 + 65 * 60); brain.focus.tick(t0 + 70 * 60)                       # 2. hareket molası, sonra 3. blok başlar
        clock["t"] = now + dt.timedelta(minutes=76); shot("session-last-block")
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
        # Masa sahnesi (T11.6): hareketi azalt ile hazır sahne (odakta masada, hareket molasında masa kalır)
        stage_ctx = {"focus": "focus", "hour": 14, "wake_hour": 7}
        brain.mascot_context = lambda *a, **k: dict(stage_ctx)
        settings.update("ui", reduce_motion=True)
        pet.set_anchor_provider(lambda: None)
        for tag, extra in (("seated", {"focus": "focus"}), ("away", {"focus": "break", "move": True, "move_left_s": 120, "move_elapsed_s": 5})):
            stage_ctx.update(extra)
            pet._ctx_t = -99
            for _ in range(3):
                pet._step()
            assert pet._stage.state == tag, (tag, pet._stage.state)
            pet.grab().save(str(out / f"{mode}-pet-desk-{tag}.png"))
        stage_ctx.update({"focus": "idle", "move": False})
        pet._ctx_t = -99
        for _ in range(3):
            pet._step()
        assert not pet._stage.active
        settings.update("ui", reduce_motion=False)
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
