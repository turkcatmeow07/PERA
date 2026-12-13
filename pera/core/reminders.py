"""Hatırlatmaların birbirini ezmesini önleyen kapı ve zamanlayıcılar."""
from __future__ import annotations

from dataclasses import dataclass, field

NIGHT_KINDS = frozenset({"pre", "due", "late", "nag", "deadline"})
ALWAYS_KINDS = frozenset({"deadline"})              # susturma ve sessiz kipten etkilenmez
USER_STARTED = frozenset({"focus_done", "break_done", "move_break", "move_done"})  # kullanıcının kendi başlattığı oturumun bildirimi


@dataclass
class ReminderGate:
    """Aynı anda tek bildirim; araya en az 'min_gap_s' koyar; sessiz durumlara saygı gösterir."""
    min_gap_s: int = 90
    last_shown_ts: int = 0

    def allow(self, kind: str, now_ts: int, *, snoozed: bool, notification: str | None,
              toast_visible: bool, quiet_fullscreen: bool = True) -> bool:
        if kind in ALWAYS_KINDS:
            return True
        if snoozed and kind not in USER_STARTED:
            return False
        if toast_visible and kind != "due":
            return False
        if quiet_fullscreen and notification in ("presentation", "busy"):
            return False
        if quiet_fullscreen and notification == "fullscreen" and kind not in NIGHT_KINDS | USER_STARTED:
            return False
        if kind not in NIGHT_KINDS | USER_STARTED and now_ts - self.last_shown_ts < self.min_gap_s:
            return False
        return True

    def shown(self, now_ts: int) -> None:
        self.last_shown_ts = now_ts


@dataclass
class BreakAdvisor:
    """Saate değil, kesintisiz aktif kullanıma göre mola/göz/su zamanlaması."""
    reset_idle_s: int = 180
    active_since: int | None = None
    last_active: int | None = None
    anchors: dict[str, int] = field(default_factory=dict)
    ignored: dict[str, int] = field(default_factory=dict)
    escalate: bool = True           # kapalıysa (Sakin profil) yok sayılan mola uyarısı sertleşmez

    def observe(self, now_ts: int, user_active: bool) -> None:
        if user_active:
            if self.active_since is None or (self.last_active is not None
                                             and now_ts - self.last_active > self.reset_idle_s):
                self.active_since = now_ts
                self.anchors.clear()
                self.ignored.clear()
            self.last_active = now_ts
        elif self.last_active is not None and now_ts - self.last_active > self.reset_idle_s:
            self.active_since = None  # gerçek bir mola verildi

    def continuous_s(self, now_ts: int) -> int:
        return 0 if self.active_since is None else max(0, now_ts - self.active_since)

    def due(self, kind: str, now_ts: int, interval_s: int) -> bool:
        if self.active_since is None:
            return False
        start = max(self.anchors.get(kind, 0), self.active_since)
        tier = self.tier(kind)
        if tier:
            factor = 0.8 if tier == 1 else 0.6      # tırmanış: yok sayıldıkça seyrekleşmez, sıklaşır
        else:
            factor = min(3.0, 1.0 + 0.5 * self.ignored.get(kind, 0))
        return now_ts - start >= interval_s * factor

    def tier(self, kind: str) -> int:
        """Akıllı mola uyarısı art arda yok sayıldıkça sertleşir: 0 normal, 1 kararlı (2+), 2 ısrarcı (4+)."""
        if kind != "smart_break" or not self.escalate:
            return 0
        n = self.ignored.get(kind, 0)
        return 0 if n < 2 else (1 if n < 4 else 2)

    def shown(self, kind: str, now_ts: int) -> None:
        self.anchors[kind] = now_ts

    def result(self, kind: str, acted: bool) -> None:
        self.ignored[kind] = 0 if acted else self.ignored.get(kind, 0) + 1


@dataclass
class AwarenessWatcher:
    """Seçili uygulamalar öne geldiğinde (soğuma süresine uyarak) tek seferlik uyarı."""
    last_app: str | None = None
    last_prompt: dict[str, int] = field(default_factory=dict)

    def observe(self, now_ts: int, app: str | None, watched: list[str], cooldown_min: int) -> str | None:
        previous, self.last_app = self.last_app, app
        if not app or app == previous or app not in watched:
            return None
        if now_ts - self.last_prompt.get(app, -10**9) < cooldown_min * 60:
            return None
        self.last_prompt[app] = now_ts
        return app
