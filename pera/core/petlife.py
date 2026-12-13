"""Pear yaşamı (Tur 9b, K-27; `context/10_PEAR_YASAM.md`): ihtiyaçlar, ruh hâli, yeme-içme, somurtma/küsme ve isteğe bağlı solma.

Saf mantık: Qt yok, saat dışarıdan (`now_ts`). Tamamen yerel ve internetsiz; gün saati ve mevsim `now`'dan hesaplanır.
İlkeler: Pear kendi başının çaresine bakar (yer, içer, toparlanır); kullanıcıdan yalnızca ilgi ve hareket ister. Ölmez, kalıcı kayıp,
puan, seri, ceza yoktur. Pear *durumunu* gösterir, kullanıcıyı suçlamaz. Gece kilidine, çıkış kapısına, gözcüye dokunmaz.
Pera kapalıyken (ya da Pear kapalıyken) ihtiyaçlar ilerlemez.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import asdict, dataclass, field

# ---- sayılar (başlangıç Varsayımı; `tests/test_petlife.py` sabitler, ölçümle ayarlanır) -------------------------------------------------
FULLNESS_FULL_S = 5 * 3600          # tokluk 100 → 0: 5 saat
MOVE_FULL_S = 4 * 3600              # hareket 100 → 0: 4 saat bilgisayar aktif süre
ATTENTION_FULL_S = 6 * 3600         # ilgi 100 → 0: 6 saat etkileşimsiz
ENERGY_FULL_S = 16 * 3600           # enerji 100 → 0: 16 saat aktif; boştayken 2 saatte dolar
ENERGY_REST_S = 2 * 3600
MAX_GAP_S = 300                     # iki adım arası bundan uzunsa Pera/Pear kapalıydı: ihtiyaçlar ilerlemez
SAVE_EVERY_S = 300

SNACK_BELOW = 50.0                  # tokluk bunun altına inince Pear yer/içer
SNACK_GAP_S = 90 * 60               # iki yeme-içme arası en az
SHIVER_GAP_S = 60 * 60              # kışın üşüme tepkisi aralığı
AFK_SLEEP_S = 5 * 60                # bu kadar boşta: Pear uyur, yeme/küsme/oyun yok

SULK_MAX_S = 120                    # somurtma en çok 2 dk (sulky süre sınırı)
SULK_GAP_S = 30 * 60                # aynı küsme 30 dk içinde tekrarlanmaz
SULK_DAILY = 3                      # günlük küsme bütçesi
NEGLECT_ATTENTION = 15.0            # ilgi bunun altında ...
NEGLECT_S = 2 * 3600                # ... ve bu kadar süredir etkileşim yoksa küser
SKIPS_FOR_SULK = 3                  # art arda atlanan hareket molası

WILT_START_S = 90 * 60              # hareket molası/egzersiz yapılmadan geçen aktif süre: 90 dk'dan sonra solmaya başlar
WILT_FULL_S = 240 * 60              # 4 saatte tavan
WILT_RECOVER_S = 10 * 60            # toparlanma en çok 10 dk
WILT_LEVELS = (25.0, 50.0, 75.0)    # hafif / orta / ağır eşikleri

MOODS = ("cheerful", "calm", "curious", "sleepy", "grumpy", "sad", "sulky")
# Ruh hâli → boştayken dinlenme animasyonları. "sad" suçluluk yaratmasın diye üzgün çizim yerine sıkılma gösterir (10 §1).
MOOD_REST: dict[str, tuple[str, ...]] = {
    "cheerful": ("idle_hum", "idle", "idle_look"),
    "calm": ("idle", "idle_look", "sit", "idle_hum"),
    "curious": ("curious", "idle_look", "idle"),
    "sleepy": ("sleepy", "idle_yawn", "sit"),
    "grumpy": ("grumpy", "idle_bored", "sit"),
    "sad": ("idle_bored", "sit"),
    "sulky": ("sulk_back", "sulk_cheeks"),
}

# Gün diliminde yeme-içme ritüelleri (10 §4). Yalnızca çizimi olan animasyonlar kullanılır; salep/kestane/karpuz/gazoz çizilince eklenir.
DAYPART_SNACKS: dict[str, tuple[str, ...]] = {
    "sabah": ("drink_tea", "eat_simit"),
    "ogleden_sonra": ("drink_tea", "sip_ayran"),
    "aksam": ("crack_seeds", "drink_tea"),
}
WINTER_MONTHS = (12, 1, 2)


def daypart(hour: int) -> str | None:
    """Sabah 6–11, öğleden sonra 12–17, akşam 18–23; gece 0–5'te Pear yemez."""
    if 6 <= hour < 12:
        return "sabah"
    if 12 <= hour < 18:
        return "ogleden_sonra"
    if 18 <= hour < 24:
        return "aksam"
    return None


def season(month: int) -> str:
    """Takvim mevsimi (ağ yok, hava durumu çekilmez)."""
    return {12: "kis", 1: "kis", 2: "kis", 3: "ilkbahar", 4: "ilkbahar", 5: "ilkbahar", 6: "yaz", 7: "yaz", 8: "yaz"}.get(month, "sonbahar")


@dataclass
class PetState:
    energy: float = 100.0
    fullness: float = 70.0
    move: float = 100.0
    attention: float = 80.0
    wilt: float = 0.0                 # 0–100 (yalnızca `pet.wilt` açıkken ilerler)
    since_move_s: float = 0.0         # hareket molasından beri geçen bilgisayar aktif süre
    recovering: bool = False          # solma toparlanıyor (≤ 10 dk)
    last_ts: int | None = None
    last_interact_ts: int = 0
    last_snack_ts: int = 0
    last_shiver_ts: int = 0
    snack_count: int = 0
    sulk_until: int = 0
    last_sulk_ts: int = 0
    sulk_day: str = ""
    sulk_today: int = 0
    skips_in_row: int = 0

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(data) -> "PetState":
        """Bozuk/eksik kayıt güvenli varsayılana düşer; sayılar sınırlanır."""
        base = PetState()
        if not isinstance(data, dict):
            return base
        for f, default in asdict(base).items():
            value = data.get(f, default)
            try:
                if isinstance(default, bool):
                    value = bool(value)
                elif isinstance(default, str):
                    value = str(value)[:12]
                elif default is None:
                    value = None if value is None else int(value)
                elif isinstance(default, int):
                    value = int(value)
                else:
                    value = float(value)
            except (TypeError, ValueError):
                value = default
            setattr(base, f, value)
        for need in ("energy", "fullness", "move", "attention", "wilt"):
            setattr(base, need, max(0.0, min(100.0, float(getattr(base, need)))))
        base.since_move_s = max(0.0, base.since_move_s)
        return base


def wilt_level(wilt: float) -> int:
    """0 = yok, 1 hafif, 2 orta, 3 ağır."""
    return sum(1 for edge in WILT_LEVELS if wilt >= edge)


def calm_context(ctx: dict) -> bool:
    """Pear'ın kendi başına bir şey yapabileceği sakin bağlam: odak, hareket molası, sessiz, uyku bölgesi, uzun boşta değil."""
    return not (ctx.get("focus") in ("focus", "break") or ctx.get("quiet") or ctx.get("sleep_zone") or ctx.get("night") == "due"
                or float(ctx.get("afk_s", 0)) >= AFK_SLEEP_S)


def mood(state: PetState, ctx: dict, now_ts: int) -> str:
    """İhtiyaçlardan ve bağlamdan ruh hâli (saf; aynı girdi aynı çıktı). Öncelik: küs > uykulu > huysuz > üzgün > neşeli > meraklı > sakin."""
    if state.sulk_until > now_ts:
        return "sulky"
    if state.energy < 25 or ctx.get("night") in ("pre", "due"):
        return "sleepy"
    if state.fullness < 20 or state.move < 15:
        return "grumpy"
    if state.attention < 25:
        return "sad"
    if state.attention > 70 and state.energy > 50 and state.fullness > 40:
        return "cheerful"
    if 40 <= state.attention <= 70 and state.energy > 40:
        return "curious"
    return "calm"


def advance(state: PetState, now_ts: int, ctx: dict, *, wilt_on: bool = False) -> None:
    """Zamanı ilerletir. İki adım arası `MAX_GAP_S`'den uzunsa (Pera kapalıydı, bilgisayar uyudu) ya da saat geri alındıysa ilerlemez."""
    last, state.last_ts = state.last_ts, int(now_ts)
    if last is None:
        return
    dt_s = now_ts - last
    if dt_s <= 0 or dt_s > MAX_GAP_S:
        return
    active = float(ctx.get("afk_s", 0)) < 60
    state.fullness = max(0.0, state.fullness - 100.0 * dt_s / FULLNESS_FULL_S)
    state.attention = max(0.0, state.attention - 100.0 * dt_s / ATTENTION_FULL_S)
    if active:
        state.energy = max(0.0, state.energy - 100.0 * dt_s / ENERGY_FULL_S)
        state.move = max(0.0, state.move - 100.0 * dt_s / MOVE_FULL_S)
    else:
        state.energy = min(100.0, state.energy + 100.0 * dt_s / ENERGY_REST_S)
    if wilt_on:
        _advance_wilt(state, dt_s, ctx, active)


def _advance_wilt(state: PetState, dt_s: float, ctx: dict, active: bool) -> None:
    """Solma korkulukları (10 §3): ölmez; uyku bölgesinde, zor günde, odakta (oturum dahil), sunumda ilerlemez; toparlanma ≤ 10 dk."""
    if state.recovering:
        state.wilt = max(0.0, state.wilt - 100.0 * dt_s / WILT_RECOVER_S)
        if state.wilt <= 0.0:
            state.recovering = False
        return
    frozen = (ctx.get("sleep_zone") or ctx.get("night") == "due" or ctx.get("hard_day") or ctx.get("quiet")
              or ctx.get("focus") == "focus" or ctx.get("focus") == "break")
    if frozen or not active:
        return
    state.since_move_s += dt_s
    if state.since_move_s > WILT_START_S:
        state.wilt = min(100.0, state.wilt + 100.0 * dt_s / (WILT_FULL_S - WILT_START_S))


def note_move_started(state: PetState) -> bool:
    """Hareket molası başladı: aktif süre sayacı sıfırlanır, solma hemen toparlanmaya başlar (≤ 10 dk). Dönüş: toparlanma başladı mı."""
    state.since_move_s = 0.0
    started = state.wilt > 0.0 and not state.recovering
    if state.wilt > 0.0:
        state.recovering = True
    return started


def note_move_finished(state: PetState, *, completed: bool) -> None:
    """Hareket molası bitti (`completed`) ya da atlandı: hareket ihtiyacı yenilenir; yalnızca *art arda* atlamalar sayılır
    (tek atlama hiçbir şey tetiklemez)."""
    state.move = 100.0 if completed else min(100.0, state.move + 20.0)
    state.skips_in_row = 0 if completed else state.skips_in_row + 1


def note_interaction(state: PetState, now_ts: int) -> bool:
    """Okşama/tıklama/oyun ilgi ihtiyacını artırır. Pear küsmüşse küsme hemen biter; dönüş: küsme bitti mi."""
    state.attention = min(100.0, state.attention + 15.0)
    state.last_interact_ts = int(now_ts)
    if state.sulk_until > now_ts:
        state.sulk_until = 0
        return True
    return False


def maybe_sulk(state: PetState, ctx: dict, now_ts: int, day: str, *, hard_day: bool = False) -> bool:
    """Küsme tetikleyicileri (10 §7): uzun ilgisizlik ya da art arda 3 mola atlama. Pear'ın kendi olayı sayılır, sahibin disiplini değil.

    Odakta, uyku bölgesinde, 'zor gün'de, sessizde ve hareket molasında tetiklenmez; en çok 2 dk sürer; 30 dk içinde tekrarlanmaz."""
    if state.sulk_until > now_ts or hard_day or not calm_context(ctx):
        return False
    if now_ts - state.last_sulk_ts < SULK_GAP_S:
        return False
    if state.sulk_day != day:
        state.sulk_day, state.sulk_today = day, 0
    if state.sulk_today >= SULK_DAILY:
        return False
    neglect = state.attention < NEGLECT_ATTENTION and state.last_interact_ts and now_ts - state.last_interact_ts >= NEGLECT_S
    if not (neglect or state.skips_in_row >= SKIPS_FOR_SULK):
        return False
    state.sulk_until = now_ts + SULK_MAX_S
    state.last_sulk_ts = now_ts
    state.sulk_today += 1
    state.skips_in_row = 0
    return True


def pick_snack(state: PetState, ctx: dict, now_ts: int, local: dt.datetime, *, culture: bool = True) -> str | None:
    """Gün dilimine/mevsime göre Pear'ın kendi yeme-içme ya da kış üşüme tepkisi (cue adı) ya da None. Odakta, sessizde,
    uyku bölgesinde, hareket molasında, küskünken ve uzun boştayken yok. Seçim deterministiktir (gün sayısına göre sıralı)."""
    if not culture or not calm_context(ctx) or state.sulk_until > now_ts:
        return None
    part = daypart(local.hour)
    if part is not None and state.fullness <= SNACK_BELOW and now_ts - state.last_snack_ts >= SNACK_GAP_S:
        options = DAYPART_SNACKS[part]
        return options[(local.timetuple().tm_yday + state.snack_count) % len(options)]
    if local.month in WINTER_MONTHS and part is not None and now_ts - state.last_shiver_ts >= SHIVER_GAP_S:
        return "shiver"
    return None


def apply_snack(state: PetState, cue: str, now_ts: int) -> None:
    if cue == "shiver":
        state.last_shiver_ts = int(now_ts)
        return
    state.fullness = 100.0
    state.last_snack_ts = int(now_ts)
    state.snack_count += 1


@dataclass
class PetView:
    """Köprü: `Brain.mascot_context` ve Pear penceresi için ruh hâli ve görünüm bilgisi."""
    on: bool = False
    mood: str = "calm"
    wilt_level: int = 0
    sulking: bool = False
    sulk_left_s: int = 0
    games: bool = False
    rest: tuple[str, ...] = field(default_factory=tuple)


class PetLife:
    """Çalışma zamanı sarmalayıcı: durumu yerel kayda (`meta` → `pet_state`) yazar, her adımda ilerletir. Qt yok."""

    META_KEY = "pet_state"

    def __init__(self, store, cfg_getter) -> None:
        self.store, self._cfg = store, cfg_getter
        data = None
        try:
            data = store.get_json(self.META_KEY)
        except Exception:                       # bozuk kayıt: varsayılan (günlüğe içerik yazılmaz)
            data = None
        self.state = PetState.from_dict(data)
        self.state.last_ts = None               # açılışta zaman farkı hesaplanmaz (Pera kapalıyken ilerlemez)
        self.state.wilt *= 0.5                  # Pera açılınca eski solma yarıya iner: günler arası birikmez
        self.state.recovering = self.state.recovering and self.state.wilt > 0
        self._saved_at = 0

    def _cfg_on(self) -> dict:
        cfg = dict(self._cfg() or {})
        cfg.setdefault("enabled", True)
        return cfg

    def tick(self, now_ts: int, ctx: dict, local: dt.datetime, *, mascot_on: bool = True) -> list[str]:
        """Adım: ihtiyaçları ilerletir, küsme/yeme-içme kararlarını verir. Dönüş: Pear'a gönderilecek tepki (cue) adları."""
        cfg = self._cfg_on()
        st = self.state
        if not (cfg["enabled"] and cfg.get("life", True)) or not mascot_on:
            st.last_ts = None                   # Pear kapalı/yaşam kapalı: zaman akmaz
            return []
        cues: list[str] = []
        sulk_pending = st.sulk_until != 0          # süren ya da yeni süresi dolan küsme
        advance(st, now_ts, ctx, wilt_on=bool(cfg.get("wilt", False)))
        day = local.date().isoformat()
        if cfg.get("sulk", True):
            maybe_sulk(st, ctx, now_ts, day, hard_day=bool(ctx.get("hard_day")))
        if sulk_pending and 0 < st.sulk_until <= now_ts:
            st.sulk_until = 0
            cues.append("sulk_end")             # süre doldu: kendi nefesiyle toparlanır
        snack = pick_snack(st, ctx, now_ts, local, culture=bool(cfg.get("culture", True)))
        if snack:
            apply_snack(st, snack, now_ts)
            cues.append(snack)
        if now_ts - self._saved_at >= SAVE_EVERY_S or cues:
            self.save(now_ts)
        return cues

    def save(self, now_ts: int) -> None:
        try:
            self.store.set_json(self.META_KEY, self.state.to_dict())
            self._saved_at = int(now_ts)
        except Exception:
            pass                                # kayıt başarısızsa Pear yaşamı bellekte sürer

    # ---- olaylar -----------------------------------------------------------------------------------
    def interact(self, now_ts: int) -> list[str]:
        """Pear'a dokunuldu: ilgi artar; küsmüşse hemen barışır (cue: happy_hover)."""
        if not self._enabled():
            return []
        soothed = note_interaction(self.state, now_ts)
        return ["sulk_pet"] if soothed else []

    def move_started(self) -> list[str]:
        """Hareket molası başladı: solma varsa toparlanma başlar ve toparlanma tepkisi döner."""
        if not self._enabled():
            return []
        started = note_move_started(self.state)
        return ["recover_perk"] if started and self._cfg_on().get("wilt", False) else []

    def move_finished(self, *, completed: bool) -> None:
        if self._enabled():
            note_move_finished(self.state, completed=completed)

    def _enabled(self) -> bool:
        cfg = self._cfg_on()
        return bool(cfg["enabled"] and cfg.get("life", True))

    def view(self, ctx: dict, now_ts: int) -> PetView:
        cfg = self._cfg_on()
        if not (cfg["enabled"] and cfg.get("life", True)):
            return PetView(on=False)
        st = self.state
        m = mood(st, ctx, now_ts)
        level = wilt_level(st.wilt) if cfg.get("wilt", False) else 0
        return PetView(True, m, level, st.sulk_until > now_ts, max(0, st.sulk_until - now_ts), bool(cfg.get("culture", True)),
                       MOOD_REST[m])
