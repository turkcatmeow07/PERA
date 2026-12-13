"""Bağlama duyarlı Pera durumu: rastgele döngü yerine açık kurallar."""
from __future__ import annotations

from dataclasses import dataclass

from ..core.petlife import MOOD_REST


@dataclass(frozen=True)
class Ambient:
    mode: str                    # settled | free | sleepy | asleep | alert
    rest: tuple[str, ...]        # yüzeyde dururken sırayla oynatılacak animasyonlar
    wander: bool
    speed: float                 # yürüme hızı çarpanı
    rotate_s: int = 180          # `rest` listesinde bir sonraki animasyona geçiş süresi (sn)


CUES: dict[str, tuple[str, ...]] = {
    "done": ("done", "cheer"),
    "alert": ("alert",),
    "wave": ("wave",),
    "hello": ("wake_up", "wave"),
    # Oturum modu (09 §6): hareket molası başlar / blok başlar; kapanış notu kutusu açık
    "move_start": ("wave", "excited"),
    "block_start": ("wave",),
    "writing": ("writing",),
    # Pear'ın kendi olaylarından doğan duygular (09 §10); negatif duygu her zaman toparlanma ile biter
    "scared": ("scared", "calm_breath"),
    "grumpy": ("grumpy", "calm_breath"),           # çok dürtülünce bıkar, sonra kendi nefesiyle toparlanır
    "cry": ("cry", "calm_breath_closed"),
    "giggle": ("giggle",),
    "love": ("love", "happy_hover"),
    "laugh": ("laugh", "happy_hover"),
    "awe": ("awe",),
    # Pear yaşamı (10): kendi başına yer/içer, üşür, toparlanır; küsme barış/bitiş
    "drink_tea": ("drink_tea",),
    "eat_simit": ("eat_simit",),
    "sip_ayran": ("sip_ayran", "giggle"),
    "crack_seeds": ("crack_seeds",),
    "shiver": ("shiver",),
    "recover_perk": ("recover_perk",),
    "sulk_end": ("calm_breath",),                 # küsme süresi doldu: kendi nefesiyle toparlanır
    "sulk_pet": ("happy_hover",),                 # okşanınca küsme hemen biter
}

# Hareket molası: Pear belirgin çıkıp egzersiz yapar, terletmez; bitimine yakın nefes nefese kalır, toparlanır (T9.6)
EXERCISE_ROUTINE = ("ex_jack", "ex_arms", "ex_squat", "ex_bend", "ex_neck", "ex_curl", "ex_tuck", "drink_water")
GAME_ROUTINE = ("play_hopscotch_scene", "play_rope_scene")     # Türk mahalle oyunları (seksek, ip atlama): skorsuz, `pet.culture` açıkken
EXERCISE_ROTATE_S = 20
EXERCISE_COOLDOWN_S = 25          # hareket molasının son saniyeleri: tired_pant, calm_breath
FOCUS_ANIMS = frozenset({"working", "working_glasses", "sit"})      # odakta yalnızca bunlar (K-26: odakta duygu/tepki yok)


def choose_ambient(ctx: dict) -> Ambient:
    """Öncelik sırası: sessiz > gece vakti > odak > mola > boşta > akşam > sabah > gün."""
    hour = int(ctx.get("hour", 12))
    wake = int(ctx.get("wake_hour", 7))
    afk_s = float(ctx.get("afk_s", 0))
    focus = ctx.get("focus", "idle")
    night = ctx.get("night", "none")
    hard = bool(ctx.get("hard_day"))         # "Bugün zor bir gün": sakin; idle_dance ve koşma yok

    if ctx.get("quiet"):
        return Ambient("settled", ("sit",), False, 0.0)
    if night == "due":
        return Ambient("alert", ("sleepy", "idle_yawn"), False, 0.5)
    if focus == "focus":
        return Ambient("settled", ("working", "sit"), False, 0.0)
    if focus == "break" and ctx.get("move"):
        if ctx.get("reduce_motion"):                                   # hareketi azalt: egzersiz yok, sakin esneme
            return Ambient("exercise", ("idle_stretch",), False, 0.0, 600)
        if float(ctx.get("move_left_s", 999)) <= EXERCISE_COOLDOWN_S:
            return Ambient("exercise", ("tired_pant", "calm_breath"), False, 0.0, EXERCISE_COOLDOWN_S // 2 + 1)   # 13 sn + 13 sn: son 25 sn tam örtülür
        routine = EXERCISE_ROUTINE + GAME_ROUTINE if ctx.get("games") else EXERCISE_ROUTINE
        return Ambient("exercise", routine, False, 0.0, EXERCISE_ROTATE_S)
    wilt = int(ctx.get("wilt_level", 0))
    if focus == "break":
        if wilt:                                                       # solmuş Pear molada da oturur (toparlanma yalnızca hareket molasıyla)
            return Ambient("settled", (f"wilt_{wilt}",), False, 0.0)
        if hard:
            return Ambient("free", ("idle_stretch", "idle_hum", "sit"), True, 0.8)
        return Ambient("free", ("idle_stretch", "idle_hum", "idle_dance"), True, 1.2)
    if ctx.get("sulking") and afk_s < 5 * 60:                          # somurtma/küsme: en çok 2 dk, odakta/uyku bölgesinde yok
        return Ambient("sulk", ("sulk_back", "sulk_cheeks"), False, 0.0, 20)
    if afk_s >= 15 * 60:
        return Ambient("asleep", ("sleep",), False, 0.0)
    if afk_s >= 5 * 60:
        return Ambient("sleepy", ("sleepy", "sit"), False, 0.0)
    if night in ("pre", "evening"):
        return Ambient("sleepy", ("idle_yawn", "sleepy", "sit"), True, 0.6)
    speed = 0.6 if hard else 1.0
    if wilt:                                                           # isteğe bağlı solma (`pet.wilt`): oturur, görünümü soluk
        return Ambient("settled", (f"wilt_{wilt}",), False, 0.0)
    mood_rest = MOOD_REST.get(str(ctx.get("pet_mood"))) if ctx.get("pet_on") else None
    if mood_rest and ctx.get("pet_mood") not in ("calm", "sulky"):                # somurtma yalnızca `sulking` bayrağıyla (süre sınırlı)                    # ruh hâli (10 §2): uykulu, huysuz, meraklı, neşeli ...
        return Ambient("free", tuple(a for a in mood_rest if not (hard and a == "idle_hum")) or ("sit",), True, speed)
    if (hour - wake) % 24 < 3:
        return Ambient("free", ("idle_stretch", "idle_hum", "idle"), True, speed)
    return Ambient("free", ("idle", "idle_look", "sit", "idle_hum"), True, speed)


def rest_animation(ambient: Ambient, minute_of_day: int, seconds: float | None = None) -> str:
    """`rotate_s` saniyede bir sıradaki animasyona geçer (varsayılan 3 dk); rastgelelik yoktur.

    `seconds`: bağlama özgü kronometre (hareket molasında molanın başından geçen süre); yoksa günün dakikası kullanılır."""
    t = float(seconds) if seconds is not None else minute_of_day * 60.0
    return ambient.rest[int(t // max(1, ambient.rotate_s)) % len(ambient.rest)]


def step_interval_ms(hidden: bool, mode: str, dragging: bool) -> int:
    """Pear zamanlayıcı aralığı (09 §3): gizliyken seyrek, uykuda orta, sürüklerken ve diğerlerinde 80 ms."""
    if dragging:
        return 80
    if hidden:
        return 500
    return 160 if mode == "asleep" else 80


def transition(prev_mode: str | None, mode: str) -> str | None:
    if mode == "asleep" and prev_mode != "asleep":
        return "fall_asleep"
    if prev_mode == "asleep" and mode != "asleep":
        return "wake_up"
    return None
