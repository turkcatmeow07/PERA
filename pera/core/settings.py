"""Ayarlar: doğrulanmış, atomik yazılan JSON dosyası.

- Bilinmeyen/bozuk değerler varsayılana düşer; geçerli kullanıcı değerleri korunur.
- Bozuk dosya silinmez, '.corrupt-<zaman>' adıyla kenara alınır.
- Gece Rutini 3.x ayarları ilk açılışta (varsa) içe aktarılır; eski dosya değiştirilmez.
"""
from __future__ import annotations

import copy
import json
import os
import re
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from ..logs import get_logger
from .clock import fmt_hhmm, parse_hhmm
from .bedcount import DEFAULT_AT as _CD_AT, DEFAULT_MIN as _CD_MIN, ITEMS as _CD_ITEMS, MIN_RANGE as _CD_RANGE
from .ifthen import clean_rules

log = get_logger("settings")
SCHEMA = 2
MAX_FILE_BYTES = 1_000_000

# 4.4.0'a kadar varsayılan olan liste: kullanıcı hiç değiştirmediyse yenisine geçirilir.
OLD_DEFAULT_CHECKLIST = [
    "Açık dosyalarını kaydet",
    "Yarın için gerekli eşyaları hazırla",
    "Işıkları azalt, ekranı bırak",
    "Telefonu şarja tak",
    "Dişlerini fırçala",
]
DEFAULT_CHECKLIST = [
    "Açık dosyalarını kaydet",
    "Yarın için gerekli eşyaları hazırla",
    "Işıkları azalt, ekranı bırak",
    "Telefonu şarja tak ve yatağından uzağa koy",
    "Telefonda Rahatsız Etme / yatma modunu aç",
    "Alarmı kur, sabah ilk yapacağın işi kafandan çıkar",
    "Dişlerini fırçala",
]

DEFAULTS: dict[str, Any] = {
    "schema": SCHEMA,
    "safety_migration": 2,
    "setup_done": False,
    "theme": "dark",                        # dark is the default; light/system are optional
    "sleep": {
        "bedtime": "23:00",
        "wake": "07:00",
        "pre_notices": [60, 15],            # kapanıştan kaç dakika önce
        "weekdays": [0, 1, 2, 3, 4, 5, 6],  # gecenin başladığı gün (0 = Pazartesi)
        "target_h": 8,                      # hedef uyku süresi (uyku borcu hesabı için)
    },
    "night": {
        "shutdown_enabled": True,
        "countdown_s": 5,
        "repeat_enabled": True,
        "repeat_min": 10,
        "late_nudge": True,
        "checklist": DEFAULT_CHECKLIST,
    },
    "notifications": {"mode": "both"},
    "budget": {"enabled": False, "weekday_min": 480, "weekend_min": 600},   # günlük ekran bütçesi (aktif kullanım)        # both | windows | card
    "discipline": {"mode": "strict", "iron_since": ""},   # strict | gentle | iron
    "reminders": {"quiet_fullscreen": True, "intensity": "normal", "daily_budget": 8, "escalation": True},  # low | normal; escalation: yok sayılan mola uyarısı sertleşir
    "corner": {                                   # Odak Köşesi (köşe penceresi); konum = köşe + mesafe
        "enabled": True, "corner": "br", "margin_x": 16, "margin_y": 16, "monitor": None, "size": "auto", "pinned": False,
        "hide_time": False, "fade_idle": True, "sound": True, "quotes": True, "breath": True, "show_parked": 3,
        "quotes_focus": True, "breath_pattern": "4-6", "night_breath": True,          # odakta söz (K-22); nefes düzeni 4-6 | 4-7-8 (T6.2)
    },
    "ifthen": {"enabled": True, "rules": []},     # "Eğer X ise Y" niyet kuralları (yalnızca yerel)
    "daytype": {                                  # gün tipine göre plan (T10.1); varsayılan kapalı, 0 = o alan için değişiklik yok
        "enabled": False,
        **{f"{k}_{f}": 0 for k in ("weekday", "weekend", "special") for f in ("plan_min", "focus_min", "break_min", "screen_min")},
    },
    "games": {"apps": []},                        # oyun süreleri (T10.3): kullanıcının seçtiği exe adları; başlık/URL okunmaz
    "daily": {"comeback": True},                  # geri dönüş kartı (T8.2): dün aksadıysa sabah tek suçlamasız kart
    "countdown": {                                # yatış öncesi geri sayım (T8.5): kullanıcının kendi süre/saatleri; varsayılan kapalı
        **{f"{n}_on": False for n in _CD_ITEMS}, **{f"{n}_mode": "before" for n in _CD_ITEMS},
        **{f"{n}_min": _CD_MIN[n] for n in _CD_ITEMS}, **{f"{n}_at": _CD_AT[n] for n in _CD_ITEMS},
    },
    "tracking": {
        "enabled": False,
        "source": "auto",                   # auto | activitywatch | pera
        "aw_host": "127.0.0.1",
        "aw_port": 5600,
        "store_level": "app",               # app | category | none
        "afk_after_s": 180,
        "retention_days": 90,
        "excluded_apps": [],
    },
    "focus": {
        "focus_min": 25, "short_break_min": 5, "long_break_min": 15, "cycles": 4,
        "auto_break": False,
        "smart_break": True, "smart_break_after_min": 50,
        "eye_break": False, "eye_every_min": 20,
        "water": False, "water_every_min": 90,
        "break_auto_len": True, "walk_after_meal": True, "meal_1": "13:00", "meal_2": "19:00", "walk_delay_min": 15,
        "break_min_lo": 5, "break_min_hi": 15, "break_manual_min": 0,      # mola sınırları (dk); elle değer 0 = otomatik
        "break_plan": {"25": 5, "45": 15, "50": 10, "60": 15, "90": 15},   # odak dk -> mola dk (K-03)
        "move_break": True, "move_block_min": 30, "move_break_min": 0, "move_light_upto_min": 45,   # oturum modu (K-21); 0 = otomatik (2/5 dk)
        "move_warn_5": True, "move_warn_1": True, "move_warn_sound": True,                    # hareket molasına son 5 / 1 dk uyarısı (K-40); ses sakin ve kısa
    },
    "awareness": {"enabled": False, "apps": [], "cooldown_min": 30, "night_apps": [], "night_pause_s": 15},
    "guard": {"enabled": True},                   # gözcü: Pera kapatılırsa Windows görevi yeniden başlatır
    "wake": {"enabled": True},                    # uyanış görevi + ikinci kontrol
    "pet": {"enabled": True, "life": True, "wilt": False, "sulk": True, "culture": True, "peek": True, "desk": True},   # Pear yaşamı (K-27): solma varsayılan KAPALI
    "mascot": {
        "enabled": False, "wander": True, "hide_fullscreen": True, "speed": "normal", "scale": 1.0,
        "x": None, "y": None,
        "fullscreen_mode": "hide",        # hide | show | games_only (Tur 12); eski `hide_fullscreen` yalnızca eski dosyadan göç için okunur
        "keep_on_top": True,              # Pear görünürken üstte kalmayı gerektiğinde yeniden uygula (odak çalmaz)
    },
    "startup": {"launch_on_login": True, "start_minimized": True},
    "security": {"pin_hash": "", "pin_salt": ""},
    "web": {"enabled": False, "port": 47831, "token": "", "adult_level": "off"},
    "friends": {"nick": "", "self_id": "", "share_focus": True, "share_tasks": False},
    "ui": {"reduce_motion": False, "transitions": True, "os_motion_checked": False},   # Hareket: Tam = azaltma kapalı + geçiş açık; Sakin = azaltma açık + geçiş açık; Kapalı = ikisi de kapalı (K-41)
}

_PROC = re.compile(r"^[a-z0-9][a-z0-9._ \-+]{0,62}$")


def _int(value: Any, lo: int, hi: int, default: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, number))


def _float(value: Any, lo: float, hi: float, default: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, number))


def _bool(value: Any, default: bool) -> bool:
    return value if isinstance(value, bool) else default


def _choice(value: Any, options: tuple[str, ...], default: str) -> str:
    return value if value in options else default


def _hhmm(value: Any, default: str) -> str:
    parsed = parse_hhmm(value)
    return fmt_hhmm(parsed) if parsed else default


def _break_plan(value: Any, default: dict[str, int]) -> dict[str, int]:
    """Mola tablosu: {"odak dk": mola dk}. Geçersiz girdiler atılır; hiç geçerli kalmazsa varsayılan."""
    if not isinstance(value, dict):
        return dict(default)
    out: dict[str, int] = {}
    for key, minutes in value.items():
        try:
            focus_min, brk = int(key), int(minutes)
        except (TypeError, ValueError):
            continue
        if isinstance(minutes, bool) or not (5 <= focus_min <= 240) or not (1 <= brk <= 60):
            continue
        out[str(focus_min)] = brk
        if len(out) >= 12:
            break
    return out or dict(default)


def _strings(value: Any, *, max_items: int, max_len: int, default: list[str]) -> list[str]:
    if not isinstance(value, list):
        return list(default)
    out: list[str] = []
    for item in value:
        if isinstance(item, str):
            text = " ".join(item.split())[:max_len]
            if text and text not in out:
                out.append(text)
        if len(out) >= max_items:
            break
    return out


def _procs(value: Any) -> list[str]:
    """Süreç adları: küçük harf, yol içermez."""
    if not isinstance(value, list):
        return []
    out: list[str] = []
    for item in value:
        if not isinstance(item, str):
            continue
        name = item.strip().replace("\\", "/").rsplit("/", 1)[-1].casefold()
        if _PROC.match(name) and name not in out:
            out.append(name)
        if len(out) >= 200:
            break
    return out


def _host(value: Any) -> str:
    return value if value in ("127.0.0.1", "localhost", "::1") else "127.0.0.1"


def normalize(raw: Any) -> dict[str, Any]:
    """Herhangi bir girdiyi geçerli bir ayar sözlüğüne çevirir."""
    src = raw if isinstance(raw, dict) else {}
    d = copy.deepcopy(DEFAULTS)

    def sect(name: str) -> dict:
        value = src.get(name)
        return value if isinstance(value, dict) else {}

    d["setup_done"] = _bool(src.get("setup_done"), False)
    d["theme"] = _choice(src.get("theme"), ("system", "light", "dark"), "dark")

    s = sect("sleep")
    d["sleep"]["bedtime"] = _hhmm(s.get("bedtime"), DEFAULTS["sleep"]["bedtime"])
    d["sleep"]["wake"] = _hhmm(s.get("wake"), DEFAULTS["sleep"]["wake"])
    notices = s.get("pre_notices")
    if isinstance(notices, list):
        clean = sorted({_int(x, 1, 240, 0) for x in notices if isinstance(x, (int, float)) and not isinstance(x, bool)} - {0},
                       reverse=True)[:4]
        d["sleep"]["pre_notices"] = clean
    d["sleep"]["target_h"] = _int(s.get("target_h"), 5, 10, 8)
    days = s.get("weekdays")
    if isinstance(days, list):
        clean_days = sorted({int(x) for x in days if isinstance(x, int) and not isinstance(x, bool) and 0 <= x <= 6})
        d["sleep"]["weekdays"] = clean_days or list(range(7))

    n = sect("night")
    d["night"]["shutdown_enabled"] = _bool(n.get("shutdown_enabled"), True)
    d["night"]["countdown_s"] = _int(n.get("countdown_s"), 3, 60, 5)
    d["night"]["repeat_enabled"] = _bool(n.get("repeat_enabled"), True)
    d["night"]["repeat_min"] = _int(n.get("repeat_min"), 2, 120, 10)
    d["night"]["late_nudge"] = _bool(n.get("late_nudge"), True)
    d["night"]["checklist"] = _strings(n.get("checklist"), max_items=12, max_len=90, default=DEFAULT_CHECKLIST)
    if d["night"]["checklist"] == OLD_DEFAULT_CHECKLIST:
        d["night"]["checklist"] = list(DEFAULT_CHECKLIST)

    b = sect("budget")
    d["budget"]["enabled"] = _bool(b.get("enabled"), False)
    d["budget"]["weekday_min"] = _int(b.get("weekday_min"), 60, 1200, 480)
    d["budget"]["weekend_min"] = _int(b.get("weekend_min"), 60, 1200, 600)
    d["notifications"]["mode"] = _choice(sect("notifications").get("mode"), ("both", "windows", "card"), "both")
    d["discipline"]["mode"] = _choice(sect("discipline").get("mode"), ("strict", "gentle", "iron"), "strict")
    since = sect("discipline").get("iron_since")
    d["discipline"]["iron_since"] = since if isinstance(since, str) and len(since) <= 40 and d["discipline"]["mode"] == "iron" else ""

    r = sect("reminders")
    d["reminders"]["quiet_fullscreen"] = _bool(r.get("quiet_fullscreen"), True)
    d["reminders"]["intensity"] = _choice(r.get("intensity"), ("low", "normal"), "normal")
    d["reminders"]["daily_budget"] = _int(r.get("daily_budget"), 0, 30, 8)
    d["reminders"]["escalation"] = _bool(r.get("escalation"), True)

    c = sect("corner")
    d["corner"]["enabled"] = _bool(c.get("enabled"), True)
    d["corner"]["corner"] = _choice(c.get("corner"), ("br", "bl", "tr", "tl"), "br")
    d["corner"]["margin_x"] = _int(c.get("margin_x"), 0, 200, 16)
    d["corner"]["margin_y"] = _int(c.get("margin_y"), 0, 200, 16)
    monitor = c.get("monitor")
    d["corner"]["monitor"] = monitor[:120] if isinstance(monitor, str) and monitor.strip() else None
    d["corner"]["size"] = _choice(c.get("size"), ("auto", "mini", "normal"), "auto")
    for key, default in (("pinned", False), ("hide_time", False), ("fade_idle", True), ("sound", True), ("quotes", True), ("breath", True), ("quotes_focus", True), ("night_breath", True)):
        d["corner"][key] = _bool(c.get(key), default)
    d["corner"]["breath_pattern"] = _choice(c.get("breath_pattern"), ("4-6", "4-7-8"), "4-6")
    d["corner"]["show_parked"] = _int(c.get("show_parked"), 0, 5, 3)

    i = sect("ifthen")
    d["ifthen"]["enabled"] = _bool(i.get("enabled"), True)
    d["ifthen"]["rules"] = clean_rules(i.get("rules"))

    dtc = sect("daytype")
    d["daytype"]["enabled"] = _bool(dtc.get("enabled"), False)
    for kind in ("weekday", "weekend", "special"):
        for f, hi in (("plan_min", 1440), ("focus_min", 180), ("break_min", 60), ("screen_min", 1440)):
            d["daytype"][f"{kind}_{f}"] = _int(dtc.get(f"{kind}_{f}"), 0, hi, 0)
    from . import gamestats
    d["games"]["apps"] = gamestats.clean_list(sect("games").get("apps") if isinstance(sect("games").get("apps"), list) else [])
    dl = sect("daily")
    d["daily"]["comeback"] = _bool(dl.get("comeback"), True)
    cd = sect("countdown")
    for n in _CD_ITEMS:
        d["countdown"][f"{n}_on"] = _bool(cd.get(f"{n}_on"), False)
        d["countdown"][f"{n}_mode"] = _choice(cd.get(f"{n}_mode"), ("before", "clock"), "before")
        d["countdown"][f"{n}_min"] = _int(cd.get(f"{n}_min"), _CD_RANGE[0], _CD_RANGE[1], _CD_MIN[n])
        d["countdown"][f"{n}_at"] = _hhmm(cd.get(f"{n}_at"), _CD_AT[n])

    t = sect("tracking")
    d["tracking"]["enabled"] = _bool(t.get("enabled"), False)
    d["tracking"]["source"] = _choice(t.get("source"), ("auto", "activitywatch", "pera"), "auto")
    d["tracking"]["aw_host"] = _host(t.get("aw_host"))
    d["tracking"]["aw_port"] = _int(t.get("aw_port"), 1, 65535, 5600)
    d["tracking"]["store_level"] = _choice(t.get("store_level"), ("app", "category", "none"), "app")
    d["tracking"]["afk_after_s"] = _int(t.get("afk_after_s"), 30, 1800, 180)
    d["tracking"]["retention_days"] = _int(t.get("retention_days"), 7, 3650, 90)
    d["tracking"]["excluded_apps"] = _procs(t.get("excluded_apps"))

    f = sect("focus")
    for key, lo, hi, default in (("focus_min", 5, 180, 25), ("short_break_min", 1, 60, 5),
                                 ("long_break_min", 5, 120, 15), ("cycles", 2, 8, 4),
                                 ("smart_break_after_min", 20, 180, 50),
                                 ("eye_every_min", 10, 60, 20), ("water_every_min", 20, 240, 90)):
        d["focus"][key] = _int(f.get(key), lo, hi, default)
    for key, default in (("auto_break", False), ("smart_break", True), ("eye_break", False), ("water", False),
                         ("walk_after_meal", True), ("break_auto_len", True)):
        d["focus"][key] = _bool(f.get(key), default)
    d["focus"]["meal_1"] = _hhmm(f.get("meal_1"), "13:00")
    d["focus"]["meal_2"] = _hhmm(f.get("meal_2"), "19:00")
    d["focus"]["walk_delay_min"] = _int(f.get("walk_delay_min"), 5, 60, 15)
    lo = _int(f.get("break_min_lo"), 1, 60, 5)
    hi = _int(f.get("break_min_hi"), 1, 60, 15)
    d["focus"]["break_min_lo"], d["focus"]["break_min_hi"] = lo, max(lo, hi)     # alt > üst ise alt esas, üst yükselir
    d["focus"]["break_manual_min"] = _int(f.get("break_manual_min"), 0, 60, 0)
    d["focus"]["break_plan"] = _break_plan(f.get("break_plan"), DEFAULTS["focus"]["break_plan"])
    d["focus"]["move_break"] = _bool(f.get("move_break"), True)
    d["focus"]["move_block_min"] = _int(f.get("move_block_min"), 15, 45, 30)
    d["focus"]["move_break_min"] = _int(f.get("move_break_min"), 0, 10, 0)
    d["focus"]["move_light_upto_min"] = _int(f.get("move_light_upto_min"), 15, 120, 45)
    for key in ("move_warn_5", "move_warn_1", "move_warn_sound"):
        d["focus"][key] = _bool(f.get(key), True)

    a = sect("awareness")
    d["awareness"]["enabled"] = _bool(a.get("enabled"), False)
    d["awareness"]["apps"] = _procs(a.get("apps"))
    d["awareness"]["cooldown_min"] = _int(a.get("cooldown_min"), 5, 240, 30)
    d["awareness"]["night_apps"] = _procs(a.get("night_apps"))
    d["awareness"]["night_pause_s"] = _int(a.get("night_pause_s"), 5, 60, 15)
    d["wake"]["enabled"] = _bool(sect("wake").get("enabled"), True)
    d["guard"]["enabled"] = _bool(sect("guard").get("enabled"), True)

    pt = sect("pet")
    for key, default in (("enabled", True), ("life", True), ("wilt", False), ("sulk", True), ("culture", True), ("peek", True), ("desk", True)):
        d["pet"][key] = _bool(pt.get(key), default)

    m = sect("mascot")
    d["mascot"]["enabled"] = _bool(m.get("enabled"), False)
    d["mascot"]["wander"] = _bool(m.get("wander"), True)
    d["mascot"]["hide_fullscreen"] = _bool(m.get("hide_fullscreen"), True)
    legacy_mode = "hide" if d["mascot"]["hide_fullscreen"] else "show"            # eski ayar dosyası: aç/kapa -> üç seçenek
    d["mascot"]["fullscreen_mode"] = _choice(m.get("fullscreen_mode"), ("hide", "show", "games_only"), legacy_mode)
    d["mascot"]["keep_on_top"] = _bool(m.get("keep_on_top"), True)
    d["mascot"]["speed"] = _choice(m.get("speed"), ("slow", "normal", "fast"), "normal")
    d["mascot"]["scale"] = _float(m.get("scale"), 0.65, 1.5, 1.0)
    for axis in ("x", "y"):
        v = m.get(axis)
        d["mascot"][axis] = int(v) if isinstance(v, int) and not isinstance(v, bool) and -20000 <= v <= 20000 else None

    st = sect("startup")
    d["startup"]["launch_on_login"] = _bool(st.get("launch_on_login"), True)
    d["startup"]["start_minimized"] = _bool(st.get("start_minimized"), True)
    sec = sect("security")
    ph, ps = sec.get("pin_hash"), sec.get("pin_salt")
    hexok = lambda v, n: isinstance(v, str) and len(v) == n and all(c in "0123456789abcdef" for c in v)
    if hexok(ph, 64) and hexok(ps, 32):
        d["security"]["pin_hash"], d["security"]["pin_salt"] = ph, ps
    w = sect("web")
    d["web"]["enabled"] = _bool(w.get("enabled"), False)
    d["web"]["port"] = _int(w.get("port"), 1024, 65535, 47831)
    d["web"]["adult_level"] = _choice(w.get("adult_level"), ("off", "count"), "off")
    tok = w.get("token")
    d["web"]["token"] = tok if hexok(tok, 32) else ""
    fr = sect("friends")
    nick = fr.get("nick")
    d["friends"]["nick"] = " ".join(nick.split())[:20] if isinstance(nick, str) else ""
    sid = fr.get("self_id")
    d["friends"]["self_id"] = sid if hexok(sid, 8) else ""
    d["friends"]["share_focus"] = _bool(fr.get("share_focus"), True)
    d["friends"]["share_tasks"] = _bool(fr.get("share_tasks"), False)

    d["ui"]["reduce_motion"] = _bool(sect("ui").get("reduce_motion"), False)
    d["ui"]["transitions"] = _bool(sect("ui").get("transitions"), True)
    d["ui"]["os_motion_checked"] = _bool(sect("ui").get("os_motion_checked"), False)
    return d


# ---- Gece Rutini 3.x içe aktarma -------------------------------------------

def read_legacy(path: Path) -> dict[str, Any]:
    """Eski settings.json'dan yalnızca güvenle eşlenebilen alanları okur."""
    try:
        if not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
            return {}
        old = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(old, dict):
        return {}
    times = old.get("times") if isinstance(old.get("times"), dict) else {}
    out: dict[str, Any] = {"sleep": {}, "night": {}, "mascot": {}, "startup": {}}
    if parse_hhmm(times.get("bedtime")):
        out["sleep"]["bedtime"] = times["bedtime"]
    wake = old.get("wake_time") if parse_hhmm(old.get("wake_time")) else times.get("night_end")
    if parse_hhmm(wake):
        out["sleep"]["wake"] = wake
    if isinstance(old.get("schedule_days"), list):
        out["sleep"]["weekdays"] = old["schedule_days"]
    if isinstance(old.get("wind_down_tasks"), list):
        out["night"]["checklist"] = old["wind_down_tasks"]
    for src_key, dst_key in (("repeat_enabled", "repeat_enabled"), ("repeat_interval", "repeat_min"),
                             ("auto_shutdown_at_bedtime", "shutdown_enabled"),
                             ("shutdown_countdown", "countdown_s")):
        if src_key in old:
            out["night"][dst_key] = old[src_key]
    if old.get("theme") in ("system", "light", "dark"):
        out["theme"] = old["theme"]
    for key in ("enabled", "wander", "speed", "scale", "x", "y"):
        if f"pear_{key}" in old:
            out["mascot"][key] = old[f"pear_{key}"]
    if "launch_on_startup" in old:
        out["startup"]["launch_on_login"] = old["launch_on_startup"]
    if "start_minimized" in old:
        out["startup"]["start_minimized"] = old["start_minimized"]
    return out


# ---- Dosya arayüzü ------------------------------------------------------------

class Settings:
    def __init__(self, path: Path | None, data: dict[str, Any]):
        self.path = path
        self.data = data
        self._lock = threading.RLock()

    @classmethod
    def load(cls, path: Path | None, legacy_path: Path | None = None) -> tuple["Settings", list[str]]:
        notes: list[str] = []
        if path is None:
            return cls(None, normalize({})), notes
        raw: Any = None
        if path.is_file():
            try:
                if path.stat().st_size > MAX_FILE_BYTES:
                    raise ValueError("dosya çok büyük")
                raw = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(raw, dict):
                    raise ValueError("beklenmeyen biçim")
            except (OSError, ValueError) as exc:
                stamp = time.strftime("%Y%m%d-%H%M%S")
                try:
                    path.replace(path.with_name(f"{path.stem}.corrupt-{stamp}{path.suffix}"))
                except OSError:
                    pass
                log.warning("ayar dosyası okunamadı (%s); varsayılanlar kullanılıyor", type(exc).__name__)
                notes.append("Ayar dosyası okunamadı; eski dosya yedeklendi, varsayılanlar yüklendi.")
                raw = None
        elif legacy_path is not None:
            legacy = read_legacy(legacy_path)
            if legacy:
                raw = legacy
                notes.append("Gece Rutini ayarların içe aktarıldı.")
        # Sürüm 4.2.0 geçişi: gece kilidi (uyku saatinde açılan bilgisayarı kapatma) Pera'nın Windows
        # ile başlamasını gerektirir. 4.1.3 bunu kapatmıştı; 4.2.0'da bir kez yeniden açılır,
        # ayarlardan istenirse yine kapatılabilir. Diğer tercihler korunur.
        safety_changed = False
        if isinstance(raw, dict):
            try:
                migration = int(raw.get("safety_migration", 0))
            except (TypeError, ValueError):
                migration = 0
            if migration < 2:
                startup = raw.get("startup")
                if not isinstance(startup, dict):
                    startup = {}
                startup["launch_on_login"] = True
                raw["startup"] = startup
                raw["safety_migration"] = 2
                safety_changed = True
                notes.append("Gece kilidi için Pera'nın Windows ile otomatik başlaması açıldı (Ayarlar'dan değiştirilebilir).")
        settings = cls(path, normalize(raw))
        if safety_changed:
            settings.save()
        return settings, notes

    def get(self, *keys: str) -> Any:
        with self._lock:
            node: Any = self.data
            for key in keys:
                node = node[key]
            return copy.deepcopy(node)

    def set(self, *keys_and_value: Any) -> None:
        *keys, value = keys_and_value
        with self._lock:
            node = self.data
            for key in keys[:-1]:
                node = node[key]
            node[keys[-1]] = value
            self.data = normalize(self.data)

    def update(self, section: str, **values: Any) -> None:
        with self._lock:
            self.data[section].update(values)
            self.data = normalize(self.data)

    def save(self) -> bool:
        if self.path is None:
            return True
        with self._lock:
            payload = json.dumps(self.data, ensure_ascii=False, indent=2)
        tmp_name = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(prefix=".settings-", suffix=".tmp", dir=str(self.path.parent))
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, self.path)
            return True
        except OSError as exc:
            log.error("ayarlar kaydedilemedi (%s)", type(exc).__name__)
            if tmp_name:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
            return False
