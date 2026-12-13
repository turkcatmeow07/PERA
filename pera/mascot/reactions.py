"""Pear tepkileri: bekleme süresi, günlük bütçe, bağlam kapıları ve dürtme sayacı (saf mantık, Qt yok; `09_PEAR_DUZENLEME.md` §6, §10).

İlkeler: her tepki gerçek bir olaya bağlıdır; aynı duygu 10 dk içinde tekrarlanmaz; günlük duygu bütçesi vardır; odakta, uyku bölgesinde
ve sessiz bağlamda duygu yoktur. Oturum tepkileri (hareket molası/blok başlangıcı) ve kapanış notu `writing` olayın kendisi kadar seyrektir,
bütçeye girmez. Tepki asla puan, utandırma ya da kalıcı etki üretmez.
"""
from __future__ import annotations

from collections import deque

COOLDOWN_S = 600                  # aynı duygu 10 dk içinde tekrarlanmaz (Varsayım, 09 §8)
DAILY_BUDGET = 12                 # günlük duygu tepkisi sayısı (Varsayım, 09 §8)
SESSION_COOLDOWN_S = 60           # oturum tepkileri için çift tetiklenmeyi önleyen kısa bekleme
SESSION_CUES = frozenset({"move_start", "block_start", "writing"})
LIFE_CUES = frozenset({"drink_tea", "eat_simit", "sip_ayran", "crack_seeds", "shiver", "recover_perk", "sulk_end", "sulk_pet"})   # Pear yaşamı (10)
EMOTION_CUES = frozenset({"scared", "cry", "giggle", "love", "laugh", "awe", "grumpy"})
GATED = SESSION_CUES | EMOTION_CUES | LIFE_CUES
TAP_WINDOW_S = 60.0


class ReactionGate:
    """Tepki izni verir ve kullanım kaydını tutur. Bellek içidir (uygulama yeniden açılınca sıfırlanır)."""

    def __init__(self, cooldown_s: int = COOLDOWN_S, daily_budget: int = DAILY_BUDGET) -> None:
        self.cooldown_s, self.daily_budget = cooldown_s, daily_budget
        self._last: dict[str, float] = {}
        self._day: str | None = None
        self._used = 0

    def allow(self, cue: str, now_ts: float, ctx: dict, day: str = "") -> bool:
        """`cue` şimdi oynatılabilir mi? İzin verilirse kayıt tutulur. Kapı dışı (GATED olmayan) tepkiler her zaman serbesttir."""
        if cue not in GATED:
            return True
        if ctx.get("quiet") or ctx.get("night") == "due" or ctx.get("sleep_zone"):
            return False                                   # sunum/rahatsız etme ve uyku bölgesinde Pear sessiz kalır
        if cue in EMOTION_CUES:
            if ctx.get("focus") == "focus" or float(ctx.get("afk_s", 0)) >= 5 * 60:
                return False                               # odakta duygu yok (K-26); uzun boşta uyuyan Pear tepki vermez
            if self._day != day:
                self._day, self._used = day, 0
            if self._used >= self.daily_budget:
                return False
            if now_ts - self._last.get(cue, -1e12) < self.cooldown_s:
                return False
            self._used += 1
        else:
            if now_ts - self._last.get(cue, -1e12) < SESSION_COOLDOWN_S:
                return False
        self._last[cue] = now_ts
        return True

    @property
    def used_today(self) -> int:
        return self._used


class TapTracker:
    """Son 60 sn içindeki dürtme/okşama sayısı. Basit tepki (poke/petted) her zaman oynar; sayı arttıkça duygu eklenir."""

    def __init__(self, window_s: float = TAP_WINDOW_S) -> None:
        self.window_s = window_s
        self._taps: deque[float] = deque()

    def tap(self, now: float) -> int:
        self._taps.append(now)
        while self._taps and now - self._taps[0] > self.window_s:
            self._taps.popleft()
        return len(self._taps)


def cue_for_taps(count: int) -> str | None:
    """Dakikadaki dürtme sayısına göre duygu (Varsayım, K-35 ile mantıklı geçiş): 3–4 kıkırdama, 5–6 sevgi, 7–9 kahkaha (gıdıklanma),
    10–12 huysuzlanma (bıktı), ≥13 ağlama (çok dürtülme). Neşeden doğrudan ağlamaya atlamaz; negatif duygu toparlanmayla biter."""
    if count >= 13:
        return "cry"
    if count >= 10:
        return "grumpy"
    if count >= 7:
        return "laugh"
    if count >= 5:
        return "love"
    if count >= 3:
        return "giggle"
    return None
