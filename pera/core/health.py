"""Sağlık kontrolü: Pera'nın kritik parçaları çalışıyor mu? Windows'a özgü sorgular `probe` üzerinden gelir
(testlerde sahtesi yazılır). Hiçbir kişisel içerik toplanmaz; yalnızca durum ve sayılar."""
from __future__ import annotations

import datetime as dt
import platform
from dataclasses import dataclass

from . import sleepplan
from .clock import fmt_hhmm, parse_hhmm, to_epoch

OK, WARN, FAIL, INFO = "ok", "warn", "fail", "info"


@dataclass
class Check:
    name: str
    status: str
    detail: str


class Probe:
    """Gerçek ortam sorguları. Windows dışında güvenli varsayılanlar döner."""
    is_windows = False
    frozen = False

    def guard_exists(self) -> bool: return False
    def autostart_registered(self) -> bool: return False
    def notifications_supported(self) -> bool: return False
    def kv_get(self, key: str) -> str | None: return None
    def hotkey_status(self) -> dict[str, bool]: return {}          # tuş etiketi -> kayıtlı mı (Ctrl+Alt+<tuş>)


def collect(brain, probe: Probe, now: dt.datetime, trusted=None) -> list[Check]:
    s, store = brain.settings, brain.store
    out: list[Check] = []

    # 1) Gözcü görevi
    if not probe.frozen:
        out.append(Check("Gözcü görevi", INFO, "Geliştirme ortamında görev kurulmaz; paketlenmiş Pera.exe'de kontrol edilir."))
    elif not s.get("guard", "enabled"):
        out.append(Check("Gözcü görevi", WARN, "Ayarlardan kapalı: Pera kapatılırsa kendiliğinden geri açılmaz."))
    elif probe.guard_exists():
        out.append(Check("Gözcü görevi", OK, "Görev Zamanlayıcı'da 'Pera Guard' kurulu (5 dakikada bir kontrol)."))
    else:
        out.append(Check("Gözcü görevi", FAIL, "Kurulu değil. 'Gözcüyü yeniden kur' düğmesini dene."))

    # 2) Otomatik başlatma
    if not s.get("startup", "launch_on_login"):
        out.append(Check("Windows ile başlatma", WARN, "Kapalı: bilgisayar açılınca Pera kendiliğinden başlamaz, uyku bölgesindeki açılışı yakalayamaz."))
    elif not probe.frozen:
        out.append(Check("Windows ile başlatma", INFO, "Geliştirme ortamında kayıt yapılmaz."))
    elif probe.autostart_registered():
        out.append(Check("Windows ile başlatma", OK, "Açılış kaydı var."))
    else:
        out.append(Check("Windows ile başlatma", FAIL, "Ayar açık ama Windows kaydı bulunamadı. Pera'yı yeniden başlat."))

    # 3) Bildirimler
    mode = s.get("notifications", "mode")
    if mode == "card":
        out.append(Check("Windows bildirimleri", INFO, "Yalnız Pera kartı seçili; Windows bildirimi gönderilmez."))
    elif probe.notifications_supported():
        out.append(Check("Windows bildirimleri", OK, "Tepsi bildirimi destekleniyor. Test bildirimi gönderip gelip gelmediğine bak; "
                                                       "Rahatsız Etme açıksa Bildirim Merkezi'ne sessizce düşer."))
    else:
        out.append(Check("Windows bildirimleri", WARN, "Tepsi bildirimi desteklenmiyor görünüyor; Pera kartı kullanılır."))

    # 3b) Global kısayollar
    keys = probe.hotkey_status()
    if not keys:
        out.append(Check("Kısayollar", INFO, "Kısayol kaydı yok (Windows dışında ya da henüz kaydedilmedi)."))
    else:
        row = " · ".join(f"{label} {'✔' if ok else '✖'}" for label, ok in keys.items())
        if all(keys.values()):
            out.append(Check("Kısayollar", OK, f"Ctrl+Alt+… {row}"))
        else:
            out.append(Check("Kısayollar", WARN, f"Ctrl+Alt+… {row}. ✖ olan kısayolu başka bir program tutuyor olabilir; "
                                                  "o kısayol çalışmaz, Pera'nın geri kalanı etkilenmez."))

    # 4) Plan
    sl = s.get("sleep")
    bed, wake = parse_hhmm(sl["bedtime"]), parse_hhmm(sl["wake"])
    night, _status = sleepplan.find_night(now, bed, wake, set(sl["weekdays"]))
    schedule = (f"Kapanış önerisi {fmt_hhmm(night.shutdown)}; zorunlu kapanış bölgesi {fmt_hhmm(night.latest_shutdown)}–{fmt_hhmm(night.wake)}.")
    if not s.get("night", "shutdown_enabled"):
        out.append(Check("Zorunlu kapanış", WARN, "Ayardan kapalı. " + schedule))
    elif not sleepplan.zone_valid(night):
        out.append(Check("Zorunlu kapanış", FAIL, "Plan anlamsız görünüyor (yatma saatinden çok önce başlıyor), bu yüzden uygulanmaz. " + schedule))
    else:
        out.append(Check("Zorunlu kapanış", OK, schedule))

    # 5) Deneme haftası
    trial = brain.trial_status(now)
    if trial["active"]:
        out.append(Check("Deneme haftası", INFO, f"Sürüyor: {trial['nights_left']} gece kaldı; bu sürede Pera kapatmaz, yalnızca uyarır."))
    else:
        out.append(Check("Deneme haftası", OK, "Bitti: zorunlu kapanış gerçek modda."))

    # 6) Saat
    if trusted is not None and trusted.tampered:
        out.append(Check("Windows saati", WARN, "Saat geri alınmış görünüyor; Pera son bilinen saatten devam ediyor."))
    else:
        out.append(Check("Windows saati", OK, "Saat tutarlı."))

    # 7) Korunan ayar kopyaları
    from . import integrity
    in_db = integrity.load(store.get_meta(integrity.SNAPSHOT_KEY)) is not None
    in_kv = integrity.load(probe.kv_get(integrity.SNAPSHOT_KEY)) is not None
    if in_db and (in_kv or not probe.is_windows):
        out.append(Check("Korunan ayarların kopyası", OK, "Veritabanında" + (" ve kayıt defterinde" if probe.is_windows else "") + " kayıtlı."))
    elif in_db or in_kv:
        out.append(Check("Korunan ayarların kopyası", WARN, "Yalnızca bir yerde kayıtlı; Pera yeniden başlayınca ikisi de yazılır."))
    else:
        out.append(Check("Korunan ayarların kopyası", WARN, "Henüz kayıtlı değil."))

    # 8) İzinsiz kapatma
    lo = to_epoch(dt.datetime.combine(now.date() - dt.timedelta(days=6), dt.time()))
    kills = brain.kill_count(lo, to_epoch(now) + 1)
    out.append(Check("İzinsiz kapatma (7 gün)", WARN if kills else OK,
                     f"Pera {kills} kez gerekçesiz kapatıldı." if kills else "Kayıt yok."))

    # 9) Kapanış komutu testi
    import json
    raw = store.get_meta("shutdown_test")
    if raw:
        try:
            data = json.loads(raw)
            when = dt.datetime.fromtimestamp(int(data["ts"]))
            if data.get("start_ok") and data.get("cancel_ok"):
                out.append(Check("Kapanış komutu testi", OK, f"{when:%d.%m %H:%M}: komut çalıştı ve iptal edilebildi."))
            elif data.get("start_ok"):
                out.append(Check("Kapanış komutu testi", WARN, f"{when:%d.%m %H:%M}: komut çalıştı ama iptal doğrulanamadı."))
            else:
                out.append(Check("Kapanış komutu testi", FAIL, f"{when:%d.%m %H:%M}: kapanış komutu çalışmadı."))
        except (ValueError, KeyError, TypeError):
            out.append(Check("Kapanış komutu testi", WARN, "Kayıt okunamadı; testi yeniden çalıştır."))
    else:
        out.append(Check("Kapanış komutu testi", INFO, "Hiç denenmedi. 'Kapanış testi' düğmesi 60 saniyelik, iptal edilebilir bir deneme yapar."))
    return out


def report_text(checks: list[Check], version: str, log_tail: list[str]) -> str:
    sym = {OK: "[tamam]", WARN: "[dikkat]", FAIL: "[HATA]", INFO: "[bilgi]"}
    lines = [f"Pera {version} sağlık raporu", f"Sistem: {platform.system()} {platform.release()}, Python {platform.python_version()}", ""]
    lines += [f"{sym[c.status]} {c.name}: {c.detail}" for c in checks]
    if log_tail:
        lines += ["", "Günlük (son satırlar):"] + log_tail
    return "\n".join(lines)
