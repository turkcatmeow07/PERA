"""Odak ölçümleri (Tur 7): başlama gecikmesi ("planlama süresi"), "Dağıldım" beyanı, kaldığın yer notu.

Saf mantık: Qt yok, saat dışarıdan. Hepsi kullanıcının kendi, yerel verisidir; metinler suçlamaz.
"Dağıldım" kullanıcının beyanıdır: Pera dağılmayı ölçemez. Haftalık özete ve dışa aktarmaya yalnızca sayılar girer.
"""
from __future__ import annotations

from .clock import fmt_duration

MAX_START_DELAY_S = 3600          # bundan uzun "yazdım ama başlatmadım" ölçülmez (yarım kalmış yazı)
DISTRACT_DEBOUNCE_S = 5           # yanlışlıkla çift dokunuş tek sayılır
RESUME_NOTE_MAX_AGE_S = 48 * 3600  # "kaldığın yer" notu en çok 48 saat eski olabilir
FOCUS_KINDS = ("focus", "focus_part")
_DONE = ("completed", "stopped")


class StartTimer:
    """Amaç alanına ilk yazma ile Başlat arasındaki süreyi ölçer. Amaç boşsa ölçülmez."""

    def __init__(self) -> None:
        self._first_ts: int | None = None

    def text_changed(self, now_ts: int, text: str) -> None:
        if not text.strip():
            self._first_ts = None             # alan boşaldı: ölçüm sıfırlanır
        elif self._first_ts is None:
            self._first_ts = int(now_ts)

    def started(self, now_ts: int, text: str) -> int | None:
        """Başlat'a basıldı: gecikme (sn) ya da ölçülemediyse None. Ölçüm her durumda sıfırlanır."""
        first, self._first_ts = self._first_ts, None
        if first is None or not text.strip():
            return None
        delay = int(now_ts) - first
        return delay if 0 <= delay <= MAX_START_DELAY_S else None


def planning_avg_s(rows: list[dict]) -> int | None:
    """Ölçülen başlama gecikmelerinin ortalaması (sn); hiç ölçüm yoksa None."""
    values = [int(r["start_delay_s"]) for r in rows if r.get("start_delay_s") is not None]
    return round(sum(values) / len(values)) if values else None


def uninterrupted_summary(rows: list[dict]) -> dict:
    """Blok başına kesintisiz odak: ilk "Dağıldım" anına kadar, hiç beyan yoksa bloğun tamamı.

    Bölünmüş oturumda her blok ayrı sayılır (hareket molası zaten araya girer). Dönüş: `avg_s` (None = veri yok),
    `taps` (toplam beyan), `blocks` (değerlendirilen blok), `with_taps` (en az bir beyan olan blok)."""
    spans: list[int] = []
    taps = with_taps = 0
    for r in rows:
        if r.get("kind") not in FOCUS_KINDS or r.get("status") not in _DONE:
            continue
        actual = max(0, int(r.get("actual_s") or 0))
        if actual <= 0:
            continue
        count = int(r.get("distract_count") or 0)
        first = r.get("first_distract_s")
        span = min(actual, int(first)) if (count and first is not None) else actual
        spans.append(span)
        taps += count
        with_taps += 1 if count else 0
    return {"avg_s": round(sum(spans) / len(spans)) if spans else None, "taps": taps, "blocks": len(spans), "with_taps": with_taps}


def distract_ack(count: int) -> str:
    """Düğmeye basınca gösterilen sakin, suçlamayan geri bildirim."""
    return f"Not aldım ({count}). Dönmen yeter, devam."


def planning_line(avg_s: int | None) -> str:
    if avg_s is None:
        return ""
    return f"Planlama süresi: amacı yazıp başlatma arası ortalama {fmt_duration(avg_s)}."


def uninterrupted_line(summary: dict) -> str:
    if summary["avg_s"] is None:
        return ""
    base = f"Ortalama kesintisiz odak: {fmt_duration(summary['avg_s'])}"
    if summary["taps"]:
        return base + f" ({summary['taps']} kez \"dağıldım\" dedin)."
    return base + "."


def resume_note(latest: dict | None, now_ts: int, later_rows: list[dict] | tuple = ()) -> str | None:
    """"Kaldığın yer": son odak kapanış notu; yeterince yeniyse (48 sa) ve ondan sonra yeni bir odak başlamadıysa.

    `later_rows`: `latest`ten sonraki odak satırları (store.focus_rows); içinde odak bloğu varsa not kullanılmış sayılır."""
    if not latest or not str(latest.get("text") or "").strip():
        return None
    if now_ts - int(latest.get("ts") or 0) > RESUME_NOTE_MAX_AGE_S:
        return None
    if any(r.get("kind") in FOCUS_KINDS and int(r.get("id") or 0) > int(latest.get("id") or 0) for r in later_rows):
        return None
    return str(latest["text"]).strip()
