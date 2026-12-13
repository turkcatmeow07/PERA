"""Pera'nın karar mantığı. Arayüzden bağımsızdır; Qt yalnızca sonuçları gösterir.

tick(now) her saniye çağrılır ve arayüzün göstermesi gereken 'Effect'leri döndürür.
Kullanıcı eylemleri (susturma, erteleme, iptal) ilgili yöntemlerle gelir ve
kurallar burada uygulanır: gerekçe uzunluğu, en geç kapanış sınırı, kayıt tutma.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any, Callable

from . import sleepplan
from .clock import day_bounds, fmt_duration, fmt_hhmm, from_epoch, now_local, parse_hhmm, to_epoch
from . import anchors, bedcount, comeback, daytype, deadlines, garden, ifthen, tasklist
from .focus import FocusManager
from .petlife import PetLife
from .session import plan_session
from . import sessionclock
from .messages import MessageBook, backoff_minutes
from .reminders import AwarenessWatcher, BreakAdvisor, ReminderGate
from .settings import Settings
from .sleepplan import Night
from .snooze import (EXIT_MIN_REASON_CHARS, GRACE_MIN_REASON_CHARS, MIN_REASON_CHARS, PASS_MIN_REASON_CHARS,
                     plan_snooze, validate_reason)
from .store import Store

PRE_TOLERANCE = dt.timedelta(minutes=3)
DUE_TOLERANCE = dt.timedelta(minutes=10)

# Zorunlu kapanış (en geç kapanış saatinden uyanışa kadar): bu aralıkta Pera çalışıyorsa bilgisayar kapanır.
FORCED_COUNTDOWN_S = 60          # saat çalışırken sınıra gelindi: dosyaları kaydetme süresi
INTRUDER_COUNTDOWN_S = 20        # uyku saatinde bilgisayar açıldı
FORCED_RETRY_S = 25              # kapanış iptal edilirse (shutdown /a) yeniden kurulur
FORCED_RETRY_COUNTDOWN_S = 15
FRESH_START_S = 120              # Pera başlayalı bu kadar sürmüşse 'bilgisayar yeni açıldı' sayılır
GRACE_MINUTES = 15               # hak bittikten sonra zorlu gerekçeyle verilen ek süre
MAX_GRACE_PER_NIGHT = 2
LATE_MAX_GAP_S = 90              # gece açık kalma sayımı: bundan uzun boşluk = uyku/kapanık, sayılmaz
LATE_FLUSH_S = 30
REPORT_WINDOW_H = 6              # sabah raporu uyanıştan sonra en fazla bu kadar süre gösterilir
IDLE_BREAK_S = 10                # mola sırasında bu kadar süre girdi yoksa 'hareketsiz' sayılır
VERIFIED_BREAK_RATIO = 0.6       # molanın en az %60'ı hareketsizse mola doğrulanır
WALK_WINDOW_MIN = 45             # yemek sonrası yürüyüş çağrısı bu pencerede bir kez gelir
WALK_RETRY_MIN = 20
REST_MIN_S = 3 * 3600            # bu kadar süre kullanıcı etkinliği yoksa 'dinlenme aralığı' sayılır
RESTS_KEPT = 40
SCREEN_FLUSH_S = 60
KILLED_COUNTDOWN_S = 5           # Pera izinsiz kapatılıp geri açıldıysa uyku bölgesinde geri sayım
KILL_MAX_GAP_S = 30 * 60         # kapanma-açılma aralığı bundan kısaysa bilgisayar açıkken kapatılmış sayılır
EXIT_LOCK_BEFORE_MIN = 30
TRIAL_NIGHTS = 3                 # deneme haftası: zorunlu kapanış ilk bu kadar gece yalnızca uyarır
TRIAL_RECHECK_S = 30
WAKE_WINDOW_H = 4                # uyanış görevi, planlı uyanıştan sonra en fazla bu kadar süre sorulur
WAKE_CHECK_MIN = 10
WAKE_RECHECK_MIN = 5
WAKE_MAX_CHECKS = 3
WAKE_MIN_GOAL = 8
SCREEN_OVER_STEPS_MIN = (30, 60, 90)
IRON_LOCK_H = 24                 # demir kipten ilk 24 saat çıkılamaz
RESUME_GAP_S = 60                # tikler arası bu kadar boşluk = uykudan/askıdan dönüş


@dataclass
class Effect:
    kind: str                       # toast | shutdown_prompt | mascot_cue | open_page
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class NightInfo:
    night: Night
    status: str                     # active | upcoming
    shutdown: dt.datetime           # geçerli (ertelenmiş olabilir)
    latest: dt.datetime
    postponed: bool
    remaining_s: float              # kapanışa kalan (negatifse geçti)
    snooze_until: dt.datetime | None


def _left_text(minutes: int) -> str:
    if minutes >= 60:
        h, m = divmod(minutes, 60)
        return f"{h} saat" + (f" {m} dakika" if m else "")
    return f"{minutes} dakika"


class MemoryKV:
    """Testler ve Windows dışı için bellek içi anahtar/değer deposu (RegistryKV ile aynı arayüz)."""

    def __init__(self) -> None:
        self.data: dict[str, str] = {}

    def get(self, key: str) -> str | None:
        return self.data.get(key)

    def set(self, key: str, value: str) -> None:
        self.data[key] = value


class Brain:
    def __init__(self, settings: Settings, store: Store, activity, *,
                 messages: MessageBook | None = None, clock: Callable[[], dt.datetime] = now_local, kv=None,
                 trial: bool = True):
        self.settings = settings
        self.store = store
        self.activity = activity
        self.messages = messages or MessageBook(store)
        self.messages.soft_when = self.hard_day         # "Bugün zor bir gün": yumuşak mesaj tonu
        self.clock = clock
        self.kv = kv if kv is not None else MemoryKV()
        self._trial_enabled = trial
        self._trial_cache: tuple[int, dict] | None = None
        self._trial_notice = False
        self.gate = ReminderGate()
        self.advisor = BreakAdvisor()
        self.awareness = AwarenessWatcher()
        self.focus = FocusManager(store, self._focus_cfg)
        self.petlife = PetLife(store, lambda: self.settings.get("pet"))      # Pear yaşamı (K-27): ihtiyaçlar, ruh hâli, yeme-içme, küsme, solma
        self.toast_visible = False
        self._next_nag: dt.datetime | None = None
        self._nag_ignored = 0
        self._last_night_anchor: str | None = None
        self._last_eye_water: dict[str, int] = {}
        self._boot: dt.datetime | None = None
        self._last_tick: dt.datetime | None = None
        self._gap_s: float | None = None
        self._forced_mode: str | None = None
        self._forced_next: dt.datetime | None = None
        self._forced_msg: tuple[str, str] | None = None
        self._late_acc: dict | None = None
        self._report_done: str | None = None
        self._walk_fired: set[str] = set()
        self._walk_hold_until: dt.datetime | None = None
        self._walk_last_key: str | None = None
        self._brk_active = False
        self._killed_start = False
        self.safe_mode = False          # çökme döngüsü algılandıysa True (core/crashguard.py)
        self._brk_total = 0
        self._brk_idle = 0
        self._break_verdict: bool | None = None
        self._screen_acc: dict | None = None
        self._woke_ts: int | None = None
        self._last_active_ts: int | None = None
        self._last_active_saved = 0
        self._last_focus_kind: str | None = None
        self._move_alert_key: int | None = None                  # hareket molası uyarıları: süren blok satırı
        self._move_alert_fired: frozenset[int] = frozenset()     # bu blokta işlenen eşikler (300, 60)
        self._ifthen_pending: list[tuple[dict, int]] = []

    # ---- Gün tipi (T10.1) ve sabit saatler (T10.7) -----------------------------------------------
    @staticmethod
    def _special_key(day: dt.date) -> str:
        return f"daytype_special:{day.isoformat()}"

    def special_day(self, now: dt.datetime | None = None) -> bool:
        """Bugün "özel gün" olarak işaretli mi? Yalnızca o güne özel ve yerel."""
        return self.store.get_meta(self._special_key((now or self.clock()).date())) == "1"

    def set_special_day(self, on: bool, now: dt.datetime | None = None) -> None:
        self.store.set_meta(self._special_key((now or self.clock()).date()), "1" if on else "0")

    def day_profile(self, now: dt.datetime | None = None) -> daytype.DayProfile | None:
        """Bugünün gün tipi değerleri; özellik kapalıysa None (hiçbir değer değişmez). Gece kilidine dokunmaz."""
        now = now or self.clock()
        return daytype.profile_for(self.settings.get("daytype"), now.date(), self.special_day(now))

    def _focus_cfg(self) -> dict:
        """Odak ayarları; gün tipi açıksa varsayılan odak süresi ve elle mola süresi o güne göre değişir."""
        return daytype.apply_focus_cfg(self.settings.get("focus"), self.day_profile())

    def plan_for_day(self, day: dt.date, now: dt.datetime | None = None) -> int:
        """Günün odak planı (dk): kullanıcı yazdıysa o, yoksa gün tipinin planı (yalnızca bugün için), yoksa 0."""
        stored = self.store.daily_checkin(day.isoformat()).get("plan_focus_min")
        today = (now or self.clock()).date()
        return daytype.plan_min(stored, self.day_profile(now) if day == today else None)

    def anchor_blocks(self, now: dt.datetime | None = None) -> list[anchors.Block]:
        now = now or self.clock()
        return anchors.day_blocks(self.store.anchor_list(), now.date())

    def effective_focus_min(self) -> int:
        """Odak başlatılınca kullanılacak süre (gün tipi dahil)."""
        return int(self._focus_cfg()["focus_min"])

    def anchor_hint(self, now: dt.datetime | None = None) -> str:
        """Odak sayfası boşta satırı: sabit saat bilgisi ve seçilen süre boşluğa sığmıyorsa nazik uyarı (engel yok)."""
        now = now or self.clock()
        blocks = self.anchor_blocks(now)
        line = anchors.now_line(blocks, now.hour * 60 + now.minute)
        if not line:
            return ""
        minute, mins = now.hour * 60 + now.minute, self.effective_focus_min()
        if not anchors.focus_fits(blocks, minute, mins):
            left = anchors.free_minutes_until_next(blocks, minute)
            line += f"\nSıradaki sabit saate {left} dk var; {mins} dk'lık odak sığmıyor. Süreyi kısaltabilir ya da yine de başlatabilirsin."
        return line

    def anchor_line(self, now: dt.datetime | None = None) -> str:
        now = now or self.clock()
        return anchors.now_line(self.anchor_blocks(now), now.hour * 60 + now.minute)

    # ---- Zor gün (T4.2) -------------------------------------------------------------------
    HARD_DAY_BUDGET_FACTOR = 2          # zor günde mola/farkındalık hatırlatma bütçesi yarıya iner

    @staticmethod
    def _hard_key(day: dt.date) -> str:
        return f"hard_day:{day.isoformat()}"

    def hard_day(self, now: dt.datetime | None = None) -> bool:
        """Bugün "zor gün" işaretli mi? Yalnızca o güne özel ve yerel; mesaj tonu, hatırlatma bütçesi ve bugünün iş sayısı değişir.
        Gece kapanış kuralları, süreleri ve çıkış kilidi değişmez."""
        day = (now or self.clock()).date()
        return self.store.get_meta(self._hard_key(day)) == "1"

    def set_hard_day(self, on: bool, now: dt.datetime | None = None) -> None:
        day = (now or self.clock()).date()
        self.store.set_meta(self._hard_key(day), "1" if on else "0")

    def daily_task_limit(self, now: dt.datetime | None = None) -> int:
        """Bugünün işi sayısı: 3, zor günde 1 ("küçük hedef")."""
        return tasklist.today_limit(self.hard_day(now))

    # ---- Gece bilgisi ---------------------------------------------------------------
    def _night(self, now: dt.datetime) -> tuple[Night, str]:
        sl = self.settings.get("sleep")
        bed, wake = parse_hhmm(sl["bedtime"]), parse_hhmm(sl["wake"])
        lead = max(sl["pre_notices"] + [0])
        return sleepplan.find_night(now, bed, wake, set(sl["weekdays"]), lead_min=lead)

    def night_state(self, night: Night) -> dict:
        data = self.store.night_get(night.anchor.isoformat())
        data.setdefault("fired", [])
        data.setdefault("override", None)
        data.setdefault("deadline_cancelled", False)
        data.setdefault("checked", [])
        data.setdefault("grace_until", None)
        data.setdefault("grace_count", 0)
        try:
            mirrored = int(self.kv.get(f"grace:{night.anchor.isoformat()}") or 0)
        except ValueError:
            mirrored = 0
        data["grace_count"] = max(int(data["grace_count"]), mirrored)
        return data

    def _save_state(self, night: Night, state: dict) -> None:
        self.store.night_set(night.anchor.isoformat(), state)

    def night_info(self, now: dt.datetime | None = None) -> NightInfo:
        now = now or self.clock()
        night, status = self._night(now)
        state = self.night_state(night)
        override = dt.datetime.fromisoformat(state["override"]) if state["override"] else None
        shutdown = override or night.shutdown
        snooze = self.store.snooze_active(to_epoch(now))
        until = dt.datetime.fromtimestamp(snooze["until_ts"]) if snooze else None
        return NightInfo(night, status, shutdown, night.latest_shutdown, override is not None,
                         (shutdown - now).total_seconds(), until)

    def upcoming_events(self, now: dt.datetime | None = None) -> list[tuple[dt.datetime, str]]:
        now = now or self.clock()
        info = self.night_info(now)
        out: list[tuple[dt.datetime, str]] = []
        if not info.postponed:
            for m in self.settings.get("sleep", "pre_notices"):
                t = info.night.shutdown - dt.timedelta(minutes=m)
                if t > now:
                    out.append((t, f"Kapanışa {_left_text(m)} kala hatırlatma"))
        if info.shutdown > now:
            out.append((info.shutdown, "Kapanış önerisi"))
        if info.latest > now and self.settings.get("night", "shutdown_enabled"):
            out.append((info.latest, "Zorunlu kapanış"))
        return sorted(out)

    # ---- Ana döngü ------------------------------------------------------------------------
    def start(self, now: dt.datetime | None = None) -> None:
        self._boot = now or self.clock()
        self.focus.resume(to_epoch(now or self.clock()))

    def tick(self, now: dt.datetime | None = None) -> list[Effect]:
        now = now or self.clock()
        now_ts = to_epoch(now)
        self._gap_s = (now - self._last_tick).total_seconds() if self._last_tick else None
        self._last_tick = now
        snap = self.activity.snapshot()
        effects: list[Effect] = []
        snoozed = self.store.snooze_active(now_ts) is not None
        self.advisor.observe(now_ts, bool(snap.user_active) and snap.ts > 0)
        self.advisor.escalate = bool(self.settings.get("reminders", "escalation"))

        self._track_break(snap)
        self._track_rest(now_ts, snap)
        done = self.focus.tick(now_ts)
        if done == "break_done":
            self._finish_break(now)
        if done:
            effects += self._focus_toast(done, now, now_ts, snap, snoozed)
        effects += self._night_tick(now, now_ts, snap, snoozed)
        effects += self._report_tick(now, now_ts, snap, snoozed)
        effects += self._break_tick(now, now_ts, snap, snoozed)
        effects += self._walk_tick(now, now_ts, snap, snoozed)
        effects += self._screen_tick(now, now_ts, snap, snoozed)
        effects += self._wake_tick(now, now_ts, snap, snoozed)
        effects += self._trial_tick(now, now_ts, snap, snoozed)
        effects += self._awareness_tick(now, now_ts, snap, snoozed)
        effects += self._ifthen_tick(now, now_ts, snap, snoozed, effects)
        effects += self._comeback_tick(now, now_ts, snap, snoozed)
        effects += self._countdown_tick(now, now_ts, snap, snoozed)
        effects += self._pet_tick(now, now_ts)
        effects += self._move_alert_tick(now, now_ts)
        return effects

    # ---- Hareket molası uyarıları (K-40) -----------------------------------------------------------------
    def _move_alert_tick(self, now: dt.datetime, now_ts: int) -> list[Effect]:
        """Hareket molasına son 5 ve 1 dk: kart, bildirim ya da pencere yok; yalnızca sakin bir ses (`move_alert`).

        Köşe penceresindeki alt satırın vurgusu zaten kalan süreden türer. Eşikler blok başına bir kez işlenir; geç kalınmışsa
        (uygulama sonradan açıldı, bilgisayar uyudu) sessizce atlanır. Uyku bölgesinde ses yok."""
        clock = self.focus.clock(now_ts)
        if clock is None or clock.in_move:
            self._move_alert_key = None
            return []
        key = self.focus.state.session_id
        if key != self._move_alert_key:
            self._move_alert_key, self._move_alert_fired = key, frozenset()
        cfg = self.settings.get("focus")
        enabled = tuple(level for level, name in ((300, "move_warn_5"), (60, "move_warn_1")) if cfg[name])
        due, self._move_alert_fired = sessionclock.due_alerts(clock.next_move_in_s, self._move_alert_fired, enabled)
        if not due or not cfg["move_warn_sound"] or self.hard_zone(now):
            return []
        return [Effect("move_alert", {"level": min(due)})]

    # ---- Pear yaşamı (Tur 9b) ----------------------------------------------------------------------
    def _pet_tick(self, now: dt.datetime, now_ts: int) -> list[Effect]:
        """İhtiyaçları ilerletir; Pear'ın kendi yeme-içme/küsme kararları Pear'a tepki olarak gider (kart/bildirim üretmez)."""
        ctx = self.mascot_context(now, with_pet=False)
        cues = self.petlife.tick(now_ts, ctx, now, mascot_on=bool(self.settings.get("mascot", "enabled")))
        return [Effect("mascot_cue", {"cue": c}) for c in cues]

    def pet_interact(self, now: dt.datetime | None = None) -> list[str]:
        """Pear'a dokunuldu (okşama/tıklama): ilgi artar, küsmüşse barışır. Dönüş: Pear'a gönderilecek tepki adları."""
        return self.petlife.interact(to_epoch(now or self.clock()))

    def pet_move_skipped(self) -> None:
        """Hareket molası atlandı: yalnızca art arda atlamalar sayılır (tek atlama hiçbir şey tetiklemez)."""
        self.petlife.move_finished(completed=False)

    # ---- Geri dönüş kartı (T8.2) ve yatış öncesi geri sayım (T8.5) ------------------------------
    def comeback_goal(self, now: dt.datetime) -> str | None:
        """Bugünün taban hedefi: ilk açık işin tabanı (yoksa metni); iş yoksa None."""
        since = to_epoch(now.replace(hour=0, minute=0, second=0, microsecond=0))
        plan = tasklist.plan_day(self.store.task_list(since, now.date().isoformat()), tasklist.today_limit(True))
        first = plan.today_open[0] if plan.today_open else None
        return tasklist.shown_text(first, True) if first else None

    def _comeback_tick(self, now: dt.datetime, now_ts: int, snap, snoozed: bool) -> list[Effect]:
        """Dün aksadıysa günde en çok bir kez, odak dışında, bölgede değilken tek kart. Seri/ceza yok; kapatılabilir ayar."""
        if not self.settings.get("daily", "comeback") or self.focus.state.kind != "idle":
            return []
        day = now.date()
        key = f"comeback:{day.isoformat()}"
        if self.store.get_json(key, False):
            return []
        wake = parse_hhmm(self.settings.get("sleep", "wake")) or dt.time(7, 0)
        if not comeback.due_now(now, wake) or not snap.user_active or self.hard_zone(now):
            return []
        yday = day - dt.timedelta(days=1)
        lo, hi = day_bounds(yday)
        pc_s = sum(max(0, min(e, hi) - max(b, lo)) for b, e in self.store.pc_on_rows(lo, hi))
        needed = comeback.needs_comeback(garden.focus_minutes_for_day(self.store, yday), self.store.tasks_done_between(lo, hi),
                                         pc_s, self.store.has_history_before(lo))
        if not needed:
            self.store.set_json(key, True)                      # bugün için karar verildi; tekrar hesaplanmaz
            return []
        if not self._allowed("comeback", now_ts, snap, snoozed):
            return []                                           # kapı kapalıysa (kart açık vb.) sonra tekrar denenir
        self.store.set_json(key, True)
        title, body = comeback.card_text(self.comeback_goal(now))
        return [self._toast("comeback", title, body, [("dismiss", "Tamam")], now_ts, 25)]

    def _countdown_tick(self, now: dt.datetime, now_ts: int, snap, snoozed: bool) -> list[Effect]:
        """Kullanıcının kendi koyduğu yatış öncesi süre/saatler (varsayılan kapalı). Odakta, uyku bölgesinde ve gece kapanış
        penceresinde susar; saat penceresi kaçarsa eski kart gelmez. Pera ne yaptığını göremez: metin yalnızca saatten söz eder."""
        cfg = self.settings.get("countdown")
        if not any(cfg.get(f"{n}_on") for n in bedcount.ITEMS) or self.focus.state.kind == "focus":
            return []
        night, _status = self._night(now)
        if self._zone_active(now, night) or now >= night.shutdown:
            return []
        key = f"countdown:{night.anchor.isoformat()}"
        fired = {str(x) for x in (self.store.get_json(key, []) or [])}
        due = bedcount.due_items(cfg, now, night.bedtime, fired)
        if not due or not self._allowed("countdown", now_ts, snap, snoozed):
            return []
        item = due[0]
        self.store.set_json(key, sorted(fired | {item}))
        title, body = bedcount.card_text(item, now, night.bedtime)
        return [self._toast("countdown", title, body, [("dismiss", "Tamam")], now_ts, 25)]

    def deadlines_today(self, now: dt.datetime) -> tuple[list[dict], int]:
        """Aktif sınav/teslimler ve bugünün toplam payı (dk). Tarihi geçenleri arşive taşır."""
        today = now.date()
        self.store.deadline_archive_past(today.isoformat(), to_epoch(now))
        rows = self.store.deadline_list()
        return rows, deadlines.today_share_total(rows, today)

    # ---- "Eğer X ise Y" niyet kartları (T4.3) --------------------------------------------------
    def _ifthen_tick(self, now: dt.datetime, now_ts: int, snap, snoozed: bool, effects: list[Effect]) -> list[Effect]:
        """Odak bitişi ve kapanış kartı kuralları o kartın altına eklenir (kartlar üst üste binmesin); mola başlangıcı ve saat
        kuralları kendi kartıyla gelir. Kart gösterilmediyse (susturma vb.) kural da gösterilmez. Metin günlüğe yazılmaz."""
        kind_before, self._last_focus_kind = self._last_focus_kind, self.focus.state.kind
        cfg = self.settings.get("ifthen")
        rules = cfg["rules"] if cfg["enabled"] else []
        if not rules:
            self._ifthen_pending = []
            return []
        day_key = f"ifthen:{now.date().isoformat()}"
        fired = {str(x) for x in (self.store.get_json(day_key, []) or [])}
        before = len(fired)

        def host(kind: str) -> Effect | None:
            if kind == "night_card":         # kapanış önerisi penceresi (ya da geç açılışta "kapanış saati geçti" kartı)
                return next((e for e in effects if (e.kind == "shutdown_prompt" and e.data.get("mode") == "offer")
                             or (e.kind == "toast" and e.data.get("kind") == "late")), None)
            return next((e for e in effects if e.kind == "toast" and e.data.get("kind") == kind), None)

        def attach(target: Effect, picked: list[dict]) -> None:
            target.data["body"] = (str(target.data.get("body", "")) + "\n" + ifthen.host_lines(picked)).strip()

        done_host = host("focus_done")
        if done_host is not None and (picked := ifthen.rules_for(ifthen.FOCUS_END, rules)):
            attach(done_host, picked)
        due_host = host("night_card")
        if due_host is not None:
            picked = [r for r in ifthen.rules_for(ifthen.NIGHT_CARD, rules) if ifthen.rule_key(r) not in fired]
            if picked:
                attach(due_host, picked)
                fired |= {ifthen.rule_key(r) for r in picked}
        if kind_before is not None and kind_before != "break" and self.focus.state.kind == "break":
            picked = ifthen.rules_for(ifthen.BREAK_START, rules)
            if picked and done_host is not None:
                attach(done_host, picked)
            else:
                self._ifthen_pending += [(r, now_ts + 120) for r in picked]
        for r in ifthen.due_time_rules(rules, now, fired):
            self._ifthen_pending.append((r, now_ts + ifthen.TIME_WINDOW_MIN * 60))
            fired.add(ifthen.rule_key(r))
        if len(fired) != before:
            self.store.set_json(day_key, sorted(fired))
        self._ifthen_pending = [(r, exp) for r, exp in self._ifthen_pending if exp > now_ts]
        out: list[Effect] = []
        if (self._ifthen_pending and self.focus.state.kind != "focus" and not self.hard_zone(now)
                and self._allowed("ifthen", now_ts, snap, snoozed)):
            rule, _exp = self._ifthen_pending.pop(0)
            out.append(self._toast("ifthen", ifthen.card_title(rule), rule["text"], [("dismiss", "Tamam")], now_ts, 25))
        return out

    # ---- Bildirim üretimi ------------------------------------------------------------------
    def _allowed(self, kind: str, now_ts: int, snap, snoozed: bool) -> bool:
        allowed = self.gate.allow(kind, now_ts, snoozed=snoozed, notification=snap.notification,
                                  toast_visible=self.toast_visible,
                                  quiet_fullscreen=self.settings.get("reminders", "quiet_fullscreen"))
        if not allowed:
            return False
        # Mola/farkındalık bildirimleri günlük bütçeye girer. Gece kapanışı ve
        # kullanıcının kendi başlattığı odak oturumu asla bu bütçeyle kesilmez.
        budgeted = ("smart_break", "eye", "water", "awareness", "walk")
        if kind in budgeted:
            budget = self.settings.get("reminders", "daily_budget")
            if budget > 0 and self.hard_day():
                budget = max(1, budget // self.HARD_DAY_BUDGET_FACTOR)
            if budget <= 0:
                return False
            today = self.clock().date()
            lo, hi = day_bounds(today)
            if self.store.reminder_count(lo, hi, budgeted) >= budget:
                return False
        return True

    def _toast(self, kind: str, title: str, body: str, actions: list[tuple[str, str]], now_ts: int,
               timeout_s: int | None = 25) -> Effect:
        self.gate.shown(now_ts)
        self.store.log_reminder(now_ts, kind, "shown")
        return Effect("toast", {"kind": kind, "title": title, "body": body, "actions": actions,
                                "timeout_s": timeout_s})

    def _focus_toast(self, done: str, now, now_ts, snap, snoozed) -> list[Effect]:
        if done in ("block_done", "move_done"):
            cue = Effect("mascot_cue", {"cue": "move_start" if done == "block_done" else "block_start"})
            if done == "block_done":
                extra = [Effect("mascot_cue", {"cue": c}) for c in self.petlife.move_started()]     # solma varsa toparlanma başlar
            else:
                self.petlife.move_finished(completed=True)
                extra = []
            return self._session_toast(done, now, now_ts, snap, snoozed) + [cue] + extra
        if not self._allowed(done, now_ts, snap, snoozed):
            return []
        if done == "focus_done":
            fcfg = self.settings.get("focus")
            minutes = self.focus.last_focus_min or fcfg["focus_min"]
            # Kısa (bölünmeyen) oturumda son mola aynı zamanda hareket molasıdır: mesaj "kalk, yürü, su iç" der (K-21).
            move_msg = fcfg["move_break"] and not plan_session(minutes, fcfg).split
            title, body = self.messages.pick("focus_done_move" if move_msg else "focus_done", now, minutes=minutes)
            actions = [("break", "Mola başlat"), ("focus", "Bir tur daha"), ("dismiss", "Kapat")]
            return [self._toast("focus_done", title, body, actions, now_ts, 40),
                    Effect("mascot_cue", {"cue": "done"})]
        verdict, self._break_verdict = self._break_verdict, None
        pool = "break_done" if verdict is None else ("break_done_verified" if verdict else "break_done_busy")
        title, body = self.messages.pick(pool, now)
        return [self._toast("break_done", title, body, [("focus", "Odağı başlat"), ("dismiss", "Kapat")], now_ts, 30)]

    def _session_toast(self, done: str, now, now_ts, snap, snoozed) -> list[Effect]:
        """Oturum modu ara geçişleri: hareket molası başladı / yeni blok başladı. Metin hareketi ölçmez, öneri dilidir."""
        kind = "move_break" if done == "block_done" else "move_done"
        if not self._allowed(kind, now_ts, snap, snoozed):
            return []
        st = self.focus.state
        # block_done: biten bloğun süresi; move_done: yeni başlayan bloğun süresi
        minutes = self.focus.session.blocks[st.block_index] if done == "block_done" and self.focus.session else st.planned_s // 60
        title, body = self.messages.pick(kind, now, minutes=minutes)
        actions = [("skip_move", "Atla"), ("dismiss", "Tamam")] if kind == "move_break" else [("dismiss", "Tamam")]
        return [self._toast(kind, title, body, actions, now_ts, 25)]

    # ---- Gece motoru -------------------------------------------------------------------------
    def _night_tick(self, now: dt.datetime, now_ts: int, snap, snoozed: bool) -> list[Effect]:
        night, status = self._night(now)
        if status != "active":
            self._next_nag, self._nag_ignored = None, 0
            self._reset_forced()
            return []
        anchor = night.anchor.isoformat()
        if anchor != self._last_night_anchor:
            self._last_night_anchor, self._next_nag, self._nag_ignored = anchor, None, 0
        state = self.night_state(night)
        fired: list[str] = state["fired"]
        override = dt.datetime.fromisoformat(state["override"]) if state["override"] else None
        shutdown = override or night.shutdown
        night_cfg = self.settings.get("night")
        effects: list[Effect] = []
        dirty = False

        self._count_late(now, now_ts, night, state, snap)

        # 0) Zorunlu kapanış bölgesi: susturma, sessiz kip ve erteleme bunu değiştirmez.
        if self._zone_active(now, night, state):
            return self._forced_tick(now, night)
        self._reset_forced()

        # 1) Kapanış öncesi bilgilendirmeler (yalnızca ertelenmemiş planda)
        if override is None:
            for m in sorted(self.settings.get("sleep", "pre_notices"), reverse=True):
                key = f"pre{m}"
                trigger = night.shutdown - dt.timedelta(minutes=m)
                if key in fired or now < trigger or now >= night.shutdown:
                    continue
                if now > trigger + PRE_TOLERANCE:
                    fired.append(key); dirty = True            # kaçırıldı; geriye dönük gösterme
                    continue
                if self._allowed("pre", now_ts, snap, snoozed):
                    ctx = "pre_long" if m >= 30 else "pre_short"
                    title, body = self.messages.pick(ctx, now, left=_left_text(m), shutdown=fmt_hhmm(shutdown))
                    effects.append(self._toast("pre", title, body, [("snooze", "Sustur"), ("dismiss", "Tamam")],
                                               now_ts, 20))
                    fired.append(key); dirty = True
                break

        # 2) Kapanış önerisi
        due_key = f"due{shutdown:%H%M}"
        if now >= shutdown and due_key not in fired and now < night.latest_shutdown:
            if self._allowed("due", now_ts, snap, snoozed):
                late = now > shutdown + DUE_TOLERANCE
                if late and not night_cfg["late_nudge"]:
                    pass
                elif late or not night_cfg["shutdown_enabled"]:
                    title, body = self.messages.pick("late", now)
                    actions = [("postpone", "Ertele"), ("snooze", "Sustur"), ("dismiss", "Tamam")]
                    if night_cfg["shutdown_enabled"]:
                        actions.insert(0, ("shutdown", "Şimdi kapat"))
                    effects.append(self._toast("late", title, body, actions, now_ts, 30))
                else:
                    effects.append(self._shutdown_prompt("offer", now, night, shutdown))
                fired.append(due_key); dirty = True
                self._next_nag = None

        # 4) Tekrarlayan yoklama
        if night_cfg["repeat_enabled"] and now >= shutdown and due_key in fired:
            interval = backoff_minutes(night_cfg["repeat_min"], self._nag_ignored,
                                       self.settings.get("reminders", "intensity"))
            if self._next_nag is None:
                self._next_nag = now + dt.timedelta(minutes=interval)
            elif now >= self._next_nag and self._allowed("nag", now_ts, snap, snoozed):
                title, body = self.messages.pick("nag", now)
                actions = [("postpone", "Ertele"), ("snooze", "Sustur"), ("dismiss", "Tamam")]
                if night_cfg["shutdown_enabled"]:
                    actions.insert(0, ("shutdown", "Şimdi kapat"))
                effects.append(self._toast("nag", title, body, actions, now_ts, 25))
                self._next_nag = now + dt.timedelta(minutes=interval)

        if dirty:
            state["fired"] = fired[-40:]
            self._save_state(night, state)
        return effects

    # ---- Gece açık kalma sayımı ve sabah raporu --------------------------------------------------
    def _count_late(self, now: dt.datetime, now_ts: int, night: Night, state: dict, snap) -> None:
        """Yatma saatinden sonra bilgisayarın ne kadar açık kaldığını sayar (yalnızca süre; uygulama/içerik yok)."""
        if not (night.bedtime <= now < night.wake):
            return
        key = night.anchor.isoformat()
        acc = self._late_acc
        if acc is None or acc["anchor"] != key:
            acc = self._late_acc = {"anchor": key, "open_s": int(state.get("open_s", 0)),
                                    "active_s": int(state.get("active_s", 0)), "first_ts": state.get("first_ts"),
                                    "last_ts": state.get("last_ts"), "saved_ts": 0}
        gap = self._gap_s
        inc = int(gap) if gap is not None and 0 < gap <= LATE_MAX_GAP_S else 0
        if inc:
            acc["open_s"] += inc
            if snap.user_active:
                acc["active_s"] += inc
        if acc["first_ts"] is None:
            acc["first_ts"] = now_ts
        acc["last_ts"] = now_ts
        if now_ts - acc["saved_ts"] >= LATE_FLUSH_S:
            state.update(open_s=acc["open_s"], active_s=acc["active_s"], first_ts=acc["first_ts"], last_ts=acc["last_ts"])
            self._save_state(night, state)
            acc["saved_ts"] = now_ts

    def _last_finished_night(self, now: dt.datetime) -> Night | None:
        sl = self.settings.get("sleep")
        bed, wake = parse_hhmm(sl["bedtime"]), parse_hhmm(sl["wake"])
        days = set(sl["weekdays"])
        best: Night | None = None
        for offset in range(0, 3):
            anchor = now.date() - dt.timedelta(days=offset)
            if days and anchor.weekday() not in days:
                continue
            n = sleepplan.build_night(anchor, bed, wake)
            if n.wake <= now and (best is None or n.wake > best.wake):
                best = n
        return best

    def _night_numbers(self, night: Night, state: dict) -> dict:
        acc = self._late_acc if self._late_acc and self._late_acc["anchor"] == night.anchor.isoformat() else None
        src = acc or state
        return {"open_s": int(src.get("open_s", 0) or 0), "active_s": int(src.get("active_s", 0) or 0),
                "last_ts": src.get("last_ts"), "first_ts": src.get("first_ts"), "anchor": night.anchor}

    def last_report(self, now: dt.datetime | None = None) -> dict | None:
        """Son biten gecenin özeti (Gece sayfası için). Veri yoksa None."""
        now = now or self.clock()
        night = self._last_finished_night(now)
        if night is None:
            return None
        state = self.night_state(night)
        numbers = self._night_numbers(night, state)
        if not (numbers["open_s"] or state["fired"]):
            return None
        return numbers

    def _report_tick(self, now, now_ts, snap, snoozed) -> list[Effect]:
        night = self._last_finished_night(now)
        if night is None or not (night.wake <= now < night.wake + dt.timedelta(hours=REPORT_WINDOW_H)):
            return []
        key = night.anchor.isoformat()
        if self._report_done == key or not snap.user_active:
            return []
        state = self.night_state(night)
        if state.get("report_shown"):
            self._report_done = key
            return []
        numbers = self._night_numbers(night, state)
        if numbers["open_s"] >= 60:
            pool = "night_report_late"
        elif state["fired"]:
            pool = "night_report_ok"          # Pera o akşam çalışıyordu ve gece açık kalma görmedi
        else:
            self._report_done = key
            return []
        if not self._allowed("night_report", now_ts, snap, snoozed):
            return []
        last = from_epoch(numbers["last_ts"]) if numbers["last_ts"] else night.bedtime
        title, body = self.messages.pick(pool, now, open=fmt_duration(numbers["open_s"]),
                                         active=fmt_duration(numbers["active_s"]), last=fmt_hhmm(last))
        state["report_shown"] = True
        self._save_state(night, state)
        self._report_done = key
        out = [self._toast("night_report", title, body, [("dismiss", "Tamam")], now_ts, 30)]
        if pool == "night_report_ok":
            out.append(Effect("mascot_cue", {"cue": "done"}))       # temiz gece: bahçeye ay + maskot sevinir
        return out

    # ---- Doğrulanmış mola ----------------------------------------------------------------------
    def _track_break(self, snap) -> None:
        in_break = self.focus.running and self.focus.state.kind == "break"
        if not in_break:
            self._brk_active = False
            return
        if not self._brk_active:
            self._brk_active, self._brk_total, self._brk_idle = True, 0, 0
        inc = min(int(self._gap_s or 0), 5)
        if inc <= 0:
            return
        self._brk_total += inc
        if (not snap.user_active) or (snap.idle_s or 0) >= IDLE_BREAK_S:
            self._brk_idle += inc

    def _finish_break(self, now: dt.datetime) -> None:
        """Mola, süresinin çoğunda klavye/fare hareketsizse 'gerçekten alındı' sayılır."""
        total, idle = self._brk_total, self._brk_idle
        self._brk_active = False
        if total < 30:                                   # çok kısa/ölçülemeyen mola: yargılama
            self._break_verdict = None
            return
        verified = idle / total >= VERIFIED_BREAK_RATIO
        self._break_verdict = verified
        key = f"breaks:{now.date().isoformat()}"
        stats = self.store.get_json(key, {}) or {}
        stats["verified" if verified else "unverified"] = int(stats.get("verified" if verified else "unverified", 0)) + 1
        self.store.set_json(key, stats)

    def break_stats(self, day: dt.date) -> dict[str, int]:
        stats = self.store.get_json(f"breaks:{day.isoformat()}", {}) or {}
        return {"verified": int(stats.get("verified", 0)), "unverified": int(stats.get("unverified", 0))}

    # ---- Günlük ekran bütçesi -----------------------------------------------------------------
    def screen_limit_s(self, now: dt.datetime) -> int:
        cfg = self.settings.get("budget")
        base = int(cfg["weekend_min" if now.weekday() >= 5 else "weekday_min"])
        return daytype.screen_limit_min(base, self.day_profile(now)) * 60

    def screen_today(self, now: dt.datetime | None = None) -> dict:
        now = now or self.clock()
        key = f"screen:{now.date().isoformat()}"
        acc = self._screen_acc if self._screen_acc and self._screen_acc["key"] == key else None
        data = acc or (self.store.get_json(key, {}) or {})
        return {"used_s": int(data.get("active_s", 0)), "limit_s": self.screen_limit_s(now)}

    def _screen_tick(self, now, now_ts, snap, snoozed) -> list[Effect]:
        cfg = self.settings.get("budget")
        if not cfg["enabled"]:
            return []
        key = f"screen:{now.date().isoformat()}"
        acc = self._screen_acc
        if acc is None or acc["key"] != key:
            data = self.store.get_json(key, {}) or {}
            acc = self._screen_acc = {"key": key, "active_s": int(data.get("active_s", 0)),
                                      "alerts": list(data.get("alerts", [])), "saved_ts": 0}
        inc = min(int(self._gap_s or 0), 5)
        if inc > 0 and snap.user_active:
            acc["active_s"] += inc
        out: list[Effect] = []
        limit = self.screen_limit_s(now)
        used = acc["active_s"]
        step = None
        if used >= limit * 0.8 and "p80" not in acc["alerts"]:
            step = ("p80", "screen_80")
        if used >= limit and "p100" not in acc["alerts"]:
            step = ("p100", "screen_100")
        for m in SCREEN_OVER_STEPS_MIN:
            if used >= limit + m * 60 and f"o{m}" not in acc["alerts"]:
                step = (f"o{m}", "screen_over")
        if step and snap.user_active and self._allowed("screen", now_ts, snap, snoozed):
            tag, pool = step
            # atlanan eşikleri birlikte işaretle: tek bildirim yeter
            for t in ("p80", "p100") + tuple(f"o{m}" for m in SCREEN_OVER_STEPS_MIN):
                if t == tag:
                    acc["alerts"].append(t)
                    break
                if t not in acc["alerts"]:
                    acc["alerts"].append(t)
            over = max(0, used - limit)
            title, body = self.messages.pick(pool, now, used=fmt_duration(used), limit=fmt_duration(limit),
                                             over=fmt_duration(over or 60))
            out.append(self._toast("screen", title, body, [("dismiss", "Tamam"), ("later", "Sonra")], now_ts, 20))
            acc["saved_ts"] = 0
        if now_ts - acc["saved_ts"] >= SCREEN_FLUSH_S:
            self.store.set_json(key, {"active_s": acc["active_s"], "alerts": acc["alerts"]})
            acc["saved_ts"] = now_ts
        return out

    # ---- Dinlenme aralıkları, uyku borcu ve temiz geceler -------------------------------------------
    def _track_rest(self, now_ts: int, snap) -> None:
        """Kullanıcı etkinliği arasındaki uzun boşlukları (dinlenme aralığı) saklar; içerik değil yalnızca zaman."""
        if self._last_active_ts is None:
            saved = self.store.get_meta("last_active_ts")
            try:
                self._last_active_ts = int(saved) if saved else None
            except ValueError:
                self._last_active_ts = None
        if not snap.user_active:
            return
        last = self._last_active_ts
        if last is not None and now_ts - last >= REST_MIN_S:
            rests = [r for r in (self.store.get_json("rests", []) or []) if isinstance(r, list) and len(r) == 2]
            rests.append([last, now_ts])
            self.store.set_json("rests", rests[-RESTS_KEPT:])
            self._woke_ts = now_ts                        # uzun bir aradan sonra ilk etkinlik = uyanış
        self._last_active_ts = now_ts
        if now_ts - self._last_active_saved >= 60:
            self.store.set_meta("last_active_ts", str(now_ts))
            self._last_active_saved = now_ts

    def _finished_nights(self, now: dt.datetime, count: int = 7) -> list[Night]:
        sl = self.settings.get("sleep")
        bed, wake = parse_hhmm(sl["bedtime"]), parse_hhmm(sl["wake"])
        days = set(sl["weekdays"])
        out = []
        for back in range(0, count + 2):
            anchor = now.date() - dt.timedelta(days=back)
            if days and anchor.weekday() not in days:
                continue
            n = sleepplan.build_night(anchor, bed, wake)
            if n.wake <= now:
                out.append(n)
            if len(out) >= count:
                break
        return out

    def sleep_debt(self, now: dt.datetime | None = None) -> dict:
        """Son 7 gecenin TAHMİNİ uyku borcu: PC başında olmadığın en uzun aralık, planlı yatma-uyanma ile sınırlanır.
        Gerçek uyku ölçümü değildir; yalnızca bilgisayar kullanımına dayalı bir vekil."""
        now = now or self.clock()
        target = int(self.settings.get("sleep", "target_h")) * 3600
        rests = [r for r in (self.store.get_json("rests", []) or []) if isinstance(r, list) and len(r) == 2]
        nights, debt = [], 0
        for n in self._finished_nights(now):
            window = self.night_window(n, rests)
            if window is None:
                continue
            nights.append((n.anchor, window))
            debt += max(0, target - window)
        return {"debt_s": debt, "nights": nights, "target_s": target}

    def night_window(self, night: Night, rests: list | None = None) -> int | None:
        """Planlı yatma-uyanma içindeki en uzun kullanımsız aralık (sn). Gece için hiç veri yoksa None."""
        if rests is None:
            rests = [r for r in (self.store.get_json("rests", []) or []) if isinstance(r, list) and len(r) == 2]
        lo, hi = to_epoch(night.bedtime), to_epoch(night.wake)
        window = 0
        for a, b in rests:
            window = max(window, min(int(b), hi) - max(int(a), lo))
        if window <= 0 and not self.store.night_get(night.anchor.isoformat()):
            return None
        return max(0, window)

    def night_for_anchor(self, anchor: dt.date) -> Night | None:
        sl = self.settings.get("sleep")
        return sleepplan.build_night(anchor, parse_hhmm(sl["bedtime"]), parse_hhmm(sl["wake"]))

    def clean_nights(self, now: dt.datetime | None = None, days: int = 7) -> dict[dt.date, bool]:
        """Bahçedeki 'ay' ödülü: yatma saatinden sonra bilgisayar açık kalmayan geceler (uyanış gününe yazılır)."""
        now = now or self.clock()
        out: dict[dt.date, bool] = {}
        for n in self._finished_nights(now, days):
            state = self.store.night_get(n.anchor.isoformat())
            if not state:
                continue
            out[n.wake.date()] = int(state.get("open_s", 0) or 0) < 60 and bool(state.get("fired"))
        return out

    # ---- Uyanış görevi + ikinci kontrol ----------------------------------------------------------
    def _wake_tick(self, now, now_ts, snap, snoozed) -> list[Effect]:
        if not self.settings.get("wake", "enabled") or not snap.user_active or self._woke_ts is None:
            return []
        night = self._last_finished_night(now)
        if night is None or not (night.wake <= now < night.wake + dt.timedelta(hours=WAKE_WINDOW_H)):
            return []
        woke = from_epoch(self._woke_ts)
        if not (night.wake - dt.timedelta(hours=1) <= woke < night.wake + dt.timedelta(hours=WAKE_WINDOW_H)):
            return []
        state = self.night_state(night)
        # 1) görev: tek net hedef
        if not state.get("wake_done") and not state.get("wake_skipped"):
            ask_at = state.get("wake_ask_at")
            if ask_at and now < dt.datetime.fromisoformat(ask_at):
                return []
            if self.toast_visible:
                return []
            state["wake_ask_at"] = (now + dt.timedelta(minutes=2)).isoformat(timespec="seconds")   # yanıtsız kalırsa 2 dk sonra yeniden
            self._save_state(night, state)
            title, body = self.messages.pick("wake_prompt", now)
            return [Effect("wake_prompt", {"title": title, "body": body})]
        # 2) ikinci kontrol
        check_at = state.get("check_at")
        if state.get("wake_done") and check_at and not state.get("check_done") and now >= dt.datetime.fromisoformat(check_at):
            if not self._allowed("wake_check", now_ts, snap, snoozed):
                return []
            count = int(state.get("check_count", 0)) + 1
            state["check_count"] = count
            if count >= WAKE_MAX_CHECKS:
                state["check_done"] = True
            else:
                state["check_at"] = (now + dt.timedelta(minutes=WAKE_RECHECK_MIN)).isoformat(timespec="seconds")
            self._save_state(night, state)
            title, body = self.messages.pick("wake_check", now, goal=state.get("goal", "bugünün hedefi"))
            return [self._toast("wake_check", title, body, [("yes", "Evet, kalktım"), ("later", "5 dk daha")], now_ts, 30)]
        return []

    def complete_wake(self, now: dt.datetime, goal: str) -> None:
        goal = " ".join(goal.split())
        if len(goal) < WAKE_MIN_GOAL:
            raise ValueError(f"En az {WAKE_MIN_GOAL} karakter yaz.")
        if len(goal) > 120:
            raise ValueError("En fazla 120 karakter yazabilirsin.")
        night = self._last_finished_night(now)
        if night is None:
            return
        ts = to_epoch(now)
        state = self.night_state(night)
        state.update(wake_done=True, goal=goal, check_count=0, check_done=False,
                     check_at=(now + dt.timedelta(minutes=WAKE_CHECK_MIN)).isoformat(timespec="seconds"))
        self._save_state(night, state)
        self.store.task_add("Hedef: " + goal, ts)
        self.store.daily_checkin_update(now.date().isoformat(), ts, morning_done=True)
        self.store.log_reminder(ts, "wake_task", "done")

    def skip_wake(self, now: dt.datetime) -> None:
        night = self._last_finished_night(now)
        if night is None:
            return
        state = self.night_state(night)
        skips = int(state.get("wake_skips", 0)) + 1
        state["wake_skips"] = skips
        if skips >= 2:
            state["wake_skipped"] = True
        else:
            state["wake_ask_at"] = (now + dt.timedelta(minutes=30)).isoformat(timespec="seconds")
        self._save_state(night, state)
        self.store.log_reminder(to_epoch(now), "wake_task", "skip")

    # ---- Yemek sonrası yürüyüş --------------------------------------------------------------
    def _walk_tick(self, now, now_ts, snap, snoozed) -> list[Effect]:
        f = self.settings.get("focus")
        if not f["walk_after_meal"] or not snap.user_active:
            return []
        if self.focus.running and (self.focus.state.kind == "focus" or self.focus.in_session):
            return []
        if self._walk_hold_until and now < self._walk_hold_until:
            return []
        today = now.date()
        for name in ("meal_1", "meal_2"):
            due = dt.datetime.combine(today, parse_hhmm(f[name])) + dt.timedelta(minutes=f["walk_delay_min"])
            if not (due <= now < due + dt.timedelta(minutes=WALK_WINDOW_MIN)):
                continue
            mark = f"{today.isoformat()}:{name}"
            if mark in self._walk_fired:
                continue
            fired = self.store.get_json(f"walk:{today.isoformat()}", []) or []
            if name in fired:
                self._walk_fired.add(mark)
                continue
            if not self._allowed("walk", now_ts, snap, snoozed):
                return []
            fired.append(name)
            self.store.set_json(f"walk:{today.isoformat()}", fired)
            self._walk_fired.add(mark)
            self._walk_last_key = mark
            title, body = self.messages.pick("walk", now)
            return [self._toast("walk", title, body, [("dismiss", "Yürüyüşe çıkıyorum"), ("later", "Sonra")], now_ts, 30)]
        return []

    # ---- Deneme haftası ------------------------------------------------------------------------
    def _trial_record(self) -> dict | None:
        """İki kopyadan (veritabanı + kayıt defteri) birleştirilir: biri 'bitti' derse bitmiştir; silinen kopya hakkı sıfırlamaz."""
        import json
        recs = []
        for raw in (self.store.get_meta("trial"), self.kv.get("trial")):
            try:
                data = json.loads(raw) if raw else None
            except ValueError:
                data = None
            if isinstance(data, dict) and data.get("start"):
                recs.append(data)
        if not recs:
            return None
        rec = dict(min(recs, key=lambda r: r["start"]))
        if any(r.get("state") == "done" for r in recs):
            rec["state"] = "done"
        return rec

    def _trial_save(self, rec: dict) -> None:
        import json
        text = json.dumps(rec, sort_keys=True)
        self.store.set_meta("trial", text)
        self.kv.set("trial", text)

    def trial_status(self, now: dt.datetime | None = None) -> dict:
        now = now or self.clock()
        now_ts = to_epoch(now)
        if self._trial_cache and 0 <= now_ts - self._trial_cache[0] < TRIAL_RECHECK_S:
            return self._trial_cache[1]
        status = self._trial_compute(now)
        self._trial_cache = (now_ts, status)
        return status

    def _trial_compute(self, now: dt.datetime) -> dict:
        off = {"active": False, "nights_left": 0, "total": TRIAL_NIGHTS}
        if not self._trial_enabled:
            return off
        rec = self._trial_record()
        if rec is None:
            rec = {"state": "active", "start": now.isoformat(timespec="seconds")}
            self._trial_save(rec)
        if rec.get("state") == "done":
            return off
        start = dt.datetime.fromisoformat(rec["start"])
        finished = sum(1 for n in self._finished_nights(now, 14) if n.wake > start)
        if finished >= TRIAL_NIGHTS:
            rec["state"] = "done"
            self._trial_save(rec)
            self._trial_notice = True
            return off
        return {"active": True, "nights_left": TRIAL_NIGHTS - finished, "total": TRIAL_NIGHTS}

    def trial_active(self, now: dt.datetime | None = None) -> bool:
        return bool(self.trial_status(now)["active"])

    def end_trial(self, now: dt.datetime, reason: str) -> None:
        """Denemeyi erken bitirmek gerekçe ister; geri alınamaz (deneme tek seferliktir)."""
        ok, message = validate_reason(reason, min_chars=MIN_REASON_CHARS)
        if not ok:
            raise ValueError(message)
        rec = self._trial_record() or {"start": now.isoformat(timespec="seconds")}
        rec["state"] = "done"
        self._trial_save(rec)
        self._trial_cache = None
        self.store.log_reminder(to_epoch(now), "trial_ended", "manual")

    def _trial_tick(self, now, now_ts, snap, snoozed) -> list[Effect]:
        if self._trial_notice:
            self._trial_notice = False
            title, body = self.messages.pick("trial_done", now)
            return [self._toast("trial", title, body, [("dismiss", "Tamam")], now_ts, 30)]
        if not self.trial_active(now) or not self.settings.get("night", "shutdown_enabled"):
            return []
        night, _status = self._night(now)
        if not sleepplan.zone_valid(night) or not (night.latest_shutdown <= now < night.wake):
            return []
        state = self.night_state(night)
        if state.get("trial_warned") or not self._allowed("trial", now_ts, snap, snoozed):
            return []
        state["trial_warned"] = True
        self._save_state(night, state)
        status = self.trial_status(now)
        title, body = self.messages.pick("trial_zone", now, latest=fmt_hhmm(night.latest_shutdown), left=status["nights_left"])
        return [self._toast("trial", title, body, [("dismiss", "Tamam")], now_ts, 30)]

    # ---- Zorunlu kapanış ---------------------------------------------------------------------
    def _zone_active(self, now: dt.datetime, night: Night, state: dict | None = None) -> bool:
        """En geç kapanış saatinden uyanışa kadar olan bölge: burada bilgisayar açık kalamaz."""
        if not self.settings.get("night", "shutdown_enabled"):
            return False
        if self.trial_active(now):
            return False        # deneme haftası: kapatma yok, yalnızca uyarı
        if not sleepplan.zone_valid(night):
            return False        # anlamsız plan (ör. 30 dk uyku) yüzünden gündüz kapatma olmasın
        state = state or self.night_state(night)
        if state["deadline_cancelled"]:
            return False
        grace = state.get("grace_until")
        if grace and now < dt.datetime.fromisoformat(grace):
            return False
        return night.latest_shutdown <= now < night.wake

    def exit_locked(self, now: dt.datetime | None = None) -> bool:
        """Zorunlu kapanışa 30 dk kala ve bölge boyunca Pera'dan çıkılamaz (hak/ek süre kullanılsa bile)."""
        now = now or self.clock()
        if not self.settings.get("night", "shutdown_enabled") or self.trial_active(now):
            return False
        night, _status = self._night(now)
        if not sleepplan.zone_valid(night):
            return False
        if self.night_state(night)["deadline_cancelled"]:
            return False
        return night.latest_shutdown - dt.timedelta(minutes=EXIT_LOCK_BEFORE_MIN) <= now < night.wake

    def record_kill(self, now: dt.datetime, gap_s: int) -> None:
        """Pera gerekçesiz ve kapanış kaydı bırakmadan kapandı ve kısa sürede geri açıldı."""
        ts = to_epoch(now)
        kills = [k for k in (self.store.get_json("kills", []) or []) if isinstance(k, list) and len(k) == 2]
        kills.append([ts, int(gap_s)])
        self.store.set_json("kills", kills[-60:])
        self.store.log_reminder(ts, "pera_killed", "")
        self._killed_start = True

    def kill_downtime_s(self, lo_ts: int, hi_ts: int) -> int:
        """İzinsiz kapatmalarda Pera'nın kapalı kaldığı toplam süre (son canlı işaretinden yeniden açılışa; yaklaşık)."""
        total = 0
        for k in (self.store.get_json("kills", []) or []):
            if isinstance(k, list) and len(k) == 2 and lo_ts <= int(k[0]) < hi_ts:
                total += max(0, int(k[1]))
        return total

    def kill_count(self, lo_ts: int, hi_ts: int) -> int:
        return sum(1 for k in (self.store.get_json("kills", []) or []) if isinstance(k, list) and lo_ts <= int(k[0]) < hi_ts)

    def hard_zone(self, now: dt.datetime | None = None) -> bool:
        now = now or self.clock()
        night, _status = self._night(now)
        return self._zone_active(now, night)

    def plan_locked(self, now: dt.datetime | None = None) -> bool:
        """Gece rutini başladıysa (hatırlatma penceresi açık) uyku planı o gece değiştirilemez."""
        now = now or self.clock()
        _night, status = self._night(now)
        return status == "active"

    def _reset_forced(self) -> None:
        self._forced_mode = self._forced_next = self._forced_msg = None

    def _forced_tick(self, now: dt.datetime, night: Night) -> list[Effect]:
        if self._forced_mode is None:
            fresh = (self._gap_s is None
                     or self._gap_s > RESUME_GAP_S
                     or (self._boot is not None and (now - self._boot).total_seconds() <= FRESH_START_S))
            self._forced_mode = "intruder" if fresh else "deadline"
            self._forced_msg = self.messages.pick("intruder" if fresh else "forced_deadline", now)
            self._forced_next = now
            self.store.log_reminder(to_epoch(now), "forced_shutdown", self._forced_mode)
            first = True
        else:
            first = False
        if self._forced_next is None or now < self._forced_next:
            return []
        self._forced_next = now + dt.timedelta(seconds=FORCED_RETRY_S)
        if first:
            seconds = INTRUDER_COUNTDOWN_S if self._forced_mode == "intruder" else FORCED_COUNTDOWN_S
            if self._killed_start:
                if not self.safe_mode:          # çökme döngüsünde kısaltma yok (T13.2)
                    seconds = min(seconds, KILLED_COUNTDOWN_S)
                self._killed_start = False
        else:
            seconds = FORCED_RETRY_COUNTDOWN_S
        title, body = self._forced_msg or ("Kapanış", "Uyku saati.")
        return [Effect("forced_shutdown", {"mode": self._forced_mode, "title": title, "body": body,
                                           "countdown_s": seconds, "wake": night.wake})]

    def _shutdown_prompt(self, mode: str, now: dt.datetime, night: Night, at: dt.datetime) -> Effect:
        if mode == "offer":
            title, body = self.messages.pick("due", now)
        else:
            title = "Kapanış saati geldi"
            body = "En geç kapanış saati geldi. Bilgisayarı kapatmak istersen aşağıdaki düğmeye bas. Sen onaylamadan kapanmaz."
        self.gate.shown(to_epoch(now))
        self.store.log_reminder(to_epoch(now), "deadline" if mode == "deadline" else "due", "shown")
        return Effect("shutdown_prompt", {
            "mode": mode, "title": title, "body": body, "at": at, "latest": night.latest_shutdown,
            "options": [] if mode == "deadline" else sleepplan.postpone_options(now, night),
            "checklist": self.settings.get("night", "checklist"),
            "countdown_s": self.settings.get("night", "countdown_s"),
        })

    def manual_shutdown_prompt(self, now: dt.datetime | None = None) -> Effect:
        """Kullanıcı kapanış penceresini kendisi açar; her zaman 'öneri' kipindedir."""
        now = now or self.clock()
        info = self.night_info(now)
        return self._shutdown_prompt("offer", now, info.night, info.shutdown)

    # ---- Mola / su / göz / farkındalık --------------------------------------------------------
    def _break_tick(self, now, now_ts, snap, snoozed) -> list[Effect]:
        f = self.settings.get("focus")
        if self.focus.running and (self.focus.state.kind == "focus" or self.focus.in_session):
            return []                   # odakta ve bölünmüş oturumun hareket molasında Pera kendi hatırlatmalarını susturur
        out: list[Effect] = []
        checks = []
        if f["smart_break"]:
            checks.append(("smart_break", f["smart_break_after_min"] * 60))
        if f["eye_break"]:
            checks.append(("eye", f["eye_every_min"] * 60))
        if f["water"]:
            checks.append(("water", f["water_every_min"] * 60))
        for kind, interval in checks:
            if not snap.user_active or not self.advisor.due(kind, now_ts, interval):
                continue
            if not self._allowed(kind, now_ts, snap, snoozed):
                continue
            minutes = max(1, self.advisor.continuous_s(now_ts) // 60)
            tier = self.advisor.tier(kind)
            pool = kind if tier == 0 else ("smart_break_firm" if tier == 1 else "smart_break_hard")
            title, body = self.messages.pick(pool, now, minutes=minutes)
            actions = {"smart_break": [("break", "Mola ver"), ("later", "Sonra")],
                       "eye": [("dismiss", "Tamam")],
                       "water": [("dismiss", "İçtim"), ("later", "Sonra")]}[kind]
            out.append(self._toast(kind, title, body, actions, now_ts, 20 if kind != "eye" else 25))
            if tier == 2:
                out.append(Effect("mascot_cue", {"cue": "alert"}))
            self.advisor.shown(kind, now_ts)
            break
        return out

    def _awareness_tick(self, now, now_ts, snap, snoozed) -> list[Effect]:
        cfg = self.settings.get("awareness")
        if not cfg["enabled"] or not snap.user_active:
            self.awareness.last_app = snap.app
            return []
        night_active = bool(cfg["night_apps"]) and self._night(now)[1] == "active"
        watched = cfg["apps"] + (cfg["night_apps"] if night_active else [])
        app = self.awareness.observe(now_ts, snap.app, watched, cfg["cooldown_min"])
        if app and self._allowed("awareness", now_ts, snap, snoozed):
            from .categories import display_name
            at_night = night_active and app in cfg["night_apps"]
            pause = cfg["night_pause_s"] if at_night else 5
            title, body = self.messages.pick("awareness_night" if at_night else "awareness", now, app=display_name(app))
            effect = self._toast("awareness", title, body, [("dismiss", "Bilerek açtım"), ("later", "Vazgeçtim")],
                                 now_ts, pause + 25 if at_night else 12)
            effect.data["pause_s"] = pause
            return [effect]
        return []

    # ---- Kullanıcı eylemleri ---------------------------------------------------------------------
    @property
    def strict(self) -> bool:
        return self.settings.get("discipline", "mode") in ("strict", "iron")

    @property
    def iron(self) -> bool:
        return self.settings.get("discipline", "mode") == "iron"

    def iron_locked(self, now: dt.datetime | None = None) -> bool:
        """Demir kipe geçildikten sonraki ilk 24 saat kipten çıkılamaz."""
        now = now or self.clock()
        since = self.settings.get("discipline", "iron_since")
        if not self.iron or not since:
            return False
        try:
            return now - dt.datetime.fromisoformat(since) < dt.timedelta(hours=IRON_LOCK_H)
        except ValueError:
            return False

    def min_reason(self) -> int:
        return MIN_REASON_CHARS if self.strict else 0

    def snooze(self, now: dt.datetime, kind: str, minutes: int | None, reason: str) -> dt.datetime:
        wake = parse_hhmm(self.settings.get("sleep", "wake"))
        plan = plan_snooze(now, kind=kind, minutes=minutes, wake=wake, reason=reason,
                           min_reason_chars=self.min_reason())
        self.store.snooze_add(to_epoch(plan.start), to_epoch(plan.until), plan.kind, plan.reason)
        self.store.log_reminder(to_epoch(now), "snooze", plan.kind)
        return plan.until

    def end_snooze(self, now: dt.datetime) -> None:
        active = self.store.snooze_active(to_epoch(now))
        if active:
            self.store.snooze_end(active["id"], to_epoch(now))

    def postpone_shutdown(self, now: dt.datetime, until: dt.datetime, reason: str) -> None:
        night, status = self._night(now)
        if status != "active":
            raise ValueError("Şu an ertelenecek bir kapanış yok.")
        if until <= now:
            raise ValueError("Geçmiş bir saate erteleyemezsin.")
        if until > night.latest_shutdown:
            raise ValueError(f"Kapanış en geç {fmt_hhmm(night.latest_shutdown)} olabilir.")
        ok, message = validate_reason(reason, min_chars=self.min_reason())
        if not ok:
            raise ValueError(message)
        state = self.night_state(night)
        state["override"] = until.isoformat(timespec="minutes")
        self._save_state(night, state)
        self._next_nag, self._nag_ignored = None, 0
        ts = to_epoch(now)
        sid = self.store.snooze_add(ts, to_epoch(until), "postpone", " ".join(reason.split()) or "-")
        self.store.snooze_end(sid, ts)  # geçmişte görünür ama susturma gibi etki etmez
        self.store.log_reminder(ts, "postpone", fmt_hhmm(until))

    def emergency_cancel(self, now: dt.datetime, reason: str) -> None:
        ok, message = validate_reason(reason, min_chars=self.min_reason())
        if not ok:
            raise ValueError(message)
        night, _ = self._night(now)
        state = self.night_state(night)
        state["deadline_cancelled"] = True
        self._save_state(night, state)
        ts = to_epoch(now)
        sid = self.store.snooze_add(ts, ts, "emergency", " ".join(reason.split()) or "-")
        self.store.snooze_end(sid, ts)
        self.store.log_reminder(ts, "emergency_cancel", "")

    # ---- Gerekçe denetimi: yalnızca alt/üst karakter sınırı ---------------------------------------
    @staticmethod
    def _hard_check(reason: str, chars: int) -> None:
        ok, message = validate_reason(reason, min_chars=chars)
        if not ok:
            raise ValueError(message)

    def validate_exit_reason(self, reason: str) -> None:
        self._hard_check(reason, EXIT_MIN_REASON_CHARS)

    @staticmethod
    def exception_min_chars(kind: str) -> int:
        return PASS_MIN_REASON_CHARS if kind == "pass" else GRACE_MIN_REASON_CHARS

    # ---- Zorlu istisnalar: haftalık hak ve ek süre ------------------------------------------------
    @staticmethod
    def _pass_key(now: dt.datetime) -> str:
        year, week, _ = now.isocalendar()
        return f"pass:{year}-W{week:02d}"

    def pass_available(self, now: dt.datetime | None = None) -> bool:
        now = now or self.clock()
        key = self._pass_key(now)
        return self.store.get_json(key) is None and self.kv.get(key) is None

    def exception_options(self, now: dt.datetime | None = None) -> dict[str, bool]:
        now = now or self.clock()
        night, _ = self._night(now)
        if self.iron:
            return {"pass": False, "grace": False}
        has_pass = self.pass_available(now)
        grace_ok = (not has_pass) and self.night_state(night)["grace_count"] < MAX_GRACE_PER_NIGHT
        return {"pass": has_pass, "grace": grace_ok}

    def request_exception(self, now: dt.datetime, reason: str) -> str:
        """Zorunlu kapanış bölgesinde: haftada bir kez geceyi iptal eder ('pass');
        hak bittiyse çok daha zorlu gerekçeyle 15 dakika ek süre verir ('grace')."""
        night, _status = self._night(now)
        state = self.night_state(night)
        if not self._zone_active(now, night, state):
            raise ValueError("Şu an kullanılacak bir hak yok.")
        if self.iron:
            raise ValueError("Demir kip açık: bu gece hak yok :P")
        opts = self.exception_options(now)
        if opts["pass"]:
            kind, chars = "pass", PASS_MIN_REASON_CHARS
        elif opts["grace"]:
            kind, chars = "grace", GRACE_MIN_REASON_CHARS
        else:
            raise ValueError("Bu gece için hakkın kalmadı :P")
        self._hard_check(reason, chars)
        ts = to_epoch(now)
        if kind == "pass":
            self.store.set_json(self._pass_key(now), {"used": now.isoformat(timespec="seconds"),
                                                       "night": night.anchor.isoformat()})
            self.kv.set(self._pass_key(now), now.isoformat(timespec="seconds"))      # ikinci kopya: veritabanı silinse de hak yenilenmez
            state["deadline_cancelled"] = True
        else:
            state["grace_until"] = (now + dt.timedelta(minutes=GRACE_MINUTES)).isoformat(timespec="seconds")
            state["grace_count"] = int(state.get("grace_count", 0)) + 1
            self.kv.set(f"grace:{night.anchor.isoformat()}", str(state["grace_count"]))
        self._save_state(night, state)
        sid = self.store.snooze_add(ts, ts, kind, " ".join(reason.split()))
        self.store.snooze_end(sid, ts)
        self.store.log_reminder(ts, f"exception_{kind}", "")
        self._reset_forced()
        return kind

    def record_exit(self, now: dt.datetime, reason: str) -> None:
        """Pera'dan çıkış her zaman gerekçe ister (uyarı/sıkı kip ayarından bağımsız) ve kayda geçer."""
        self.validate_exit_reason(reason)
        ts = to_epoch(now)
        sid = self.store.snooze_add(ts, ts, "exit", " ".join(reason.split()))
        self.store.snooze_end(sid, ts)
        self.store.log_reminder(ts, "exit", "")

    def record_shutdown(self, now: dt.datetime) -> None:
        self.store.log_reminder(to_epoch(now), "shutdown", "confirmed")

    def guarded_disable(self, now: dt.datetime, key: str, reason: str) -> None:
        """Gece korumalarından birini kapatmak (sıkı kipte) gerekçe ister ve kayda geçer."""
        ok, message = validate_reason(reason, min_chars=self.min_reason())
        if not ok:
            raise ValueError(message)
        ts = to_epoch(now)
        sid = self.store.snooze_add(ts, ts, f"setting:{key}"[:40], " ".join(reason.split()) or "-")
        self.store.snooze_end(sid, ts)

    def toast_result(self, kind: str, action: str, now: dt.datetime) -> None:
        ts = to_epoch(now)
        self.store.log_reminder(ts, kind, action)
        acted = action not in ("timeout", "dismiss_auto")
        if kind in ("smart_break", "eye", "water"):
            self.advisor.result(kind, acted)
        if kind == "walk" and action == "later" and self._walk_last_key:
            self._walk_fired.discard(self._walk_last_key)          # pencere bitmeden bir kez daha hatırlat
            day, name = self._walk_last_key.rsplit(":", 1)
            fired = [x for x in (self.store.get_json(f"walk:{day}", []) or []) if x != name]
            self.store.set_json(f"walk:{day}", fired)
            self._walk_hold_until = now + dt.timedelta(minutes=WALK_RETRY_MIN)
        if kind == "wake_check" and action == "yes":
            night = self._last_finished_night(now)
            if night is not None:
                state = self.night_state(night)
                state["check_done"] = True
                self._save_state(night, state)
        if kind in ("nag", "late"):
            self._nag_ignored = 0 if acted else self._nag_ignored + 1
            if self.settings.get("night", "repeat_enabled"):
                wait = backoff_minutes(self.settings.get("night", "repeat_min"), self._nag_ignored,
                                       self.settings.get("reminders", "intensity"))
                self._next_nag = now + dt.timedelta(minutes=wait)

    def toggle_checked(self, now: dt.datetime, item: str, checked: bool) -> list[str]:
        night, _ = self._night(now)
        state = self.night_state(night)
        items = [x for x in state["checked"] if x != item]
        if checked:
            items.append(item)
        state["checked"] = items
        self._save_state(night, state)
        return items

    # ---- Maskot bağlamı ------------------------------------------------------------------------
    def mascot_context(self, now: dt.datetime | None = None, with_pet: bool = True) -> dict:
        now = now or self.clock()
        snap = self.activity.snapshot()
        info = self.night_info(now)
        stage = "none"
        if info.status == "active":
            stage = "due" if info.remaining_s <= 0 else ("pre" if info.remaining_s <= 3600 else "evening")
        ts = to_epoch(now)
        st = self.focus.state
        move = bool(self.focus.running and st.kind == "break" and st.move)
        ctx = {
            "hour": now.hour, "wake_hour": parse_hhmm(self.settings.get("sleep", "wake")).hour,
            "focus": st.kind if self.focus.running else "idle",
            "notification": snap.notification,                              # Windows bildirim durumu (busy/fullscreen/presentation/ok ...)
            "move": move,                                                   # oturum modunda hareket molası (Pear egzersiz yapar)
            "move_left_s": self.focus.remaining(ts) if move else 999,
            "move_elapsed_s": max(0, ts - st.start_ts) if move else 0,
            "hard_day": self.hard_day(now),                                 # "Bugün zor bir gün": Pear sakin
            "sleep_zone": self.hard_zone(now),                              # uyku/zorunlu kapanış bölgesi: Pear tepki vermez
            "afk_s": 0 if snap.user_active else snap.idle_s, "night": stage,
            "snoozed": info.snooze_until is not None, "quiet": snap.notification in ("presentation", "busy"),
            "fullscreen": snap.notification == "fullscreen",
            "continuous_min": self.advisor.continuous_s(to_epoch(now)) // 60,
        }
        if with_pet:
            pv = self.petlife.view(ctx, ts)
            ctx.update({"pet_on": pv.on, "pet_mood": pv.mood, "wilt_level": pv.wilt_level, "sulking": pv.sulking,
                        "sulk_left_s": pv.sulk_left_s, "games": pv.games and pv.on})
        return ctx
