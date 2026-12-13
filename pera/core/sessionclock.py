"""Oturum sayacı ve hareket molası uyarıları (K-40, saf mantık: Qt yok, saat yok).

Ana sayaç, kalan **net çalışma süresidir** (90 dk'lık odakta 90:00'dan geriye sayar) ve hareket molasında donar.
Altındaki ikinci sayaç sıradaki hareket molasına kalan süredir. Hareket molasında roller yer değiştirir: büyük sayı
molanın kalan süresi, küçük satır donmuş odak süresidir. Bölme hesabı `session.py`'dedir; burada yalnızca gösterim.
Pera hareketi ölçemez: metinler öneri dilindedir ("yaptın/yürüdün" yok).
"""
from __future__ import annotations

from dataclasses import dataclass

from .session import SessionPlan

ALERT_LEVELS_S = (300, 60)          # hareket molasına son 5 ve 1 dakika
ALERT_LATE_S = 6                    # eşik bu kadar sn'den fazla geçtiyse (uyku, kapanış-açılış) uyarı sessizce atlanır


@dataclass(frozen=True)
class SessionClock:
    in_move: bool                   # şu an hareket molasında mı
    block_index: int                # şu anki blok ya da biten blok (0'dan)
    block_total: int
    net_remaining_s: int            # kalan net çalışma süresi (hareket molasında sabit)
    segment_remaining_s: int        # bloğun ya da hareket molasının kalan süresi
    next_move_in_s: int | None      # odakta: sıradaki hareket molasına kalan; son blokta ve molada None
    focus_end_in_s: int             # odağın bitişine duvar saati süresi (kalan hareket molaları dahil, son mola hariç)
    progress: float                 # tüm oturumun net ilerlemesi 0..1
    marks: tuple[float, ...]        # hareket molası çentikleri (net süreye göre 0..1)

    @property
    def final_block(self) -> bool:
        return not self.in_move and self.block_index >= self.block_total - 1


def session_clock(plan: SessionPlan, *, in_move: bool, block_index: int, segment_remaining_s: int) -> SessionClock:
    """Oturum planı ve süren parçanın kalan süresinden sayaç değerleri.

    `block_index`: odakta süren blok; hareket molasında az önce biten blok (sıradaki blok `block_index + 1`)."""
    blocks = plan.blocks
    total_blocks = len(blocks)
    index = max(0, min(int(block_index), total_blocks - 1))
    total_s = max(1, sum(blocks) * 60)
    move_s = plan.move_break_min * 60
    seg = max(0, int(segment_remaining_s))
    future_s = sum(blocks[index + 1:]) * 60
    if in_move:
        net = future_s
        future_moves = max(0, total_blocks - 2 - index)          # sıradaki bloktan sonraki hareket molaları
        focus_end = seg + future_s + future_moves * move_s
        next_move = None
    else:
        net = seg + future_s
        future_moves = max(0, total_blocks - 1 - index)
        focus_end = net + future_moves * move_s
        next_move = seg if index < total_blocks - 1 else None
    acc, marks = 0, []
    for b in blocks[:-1]:
        acc += b * 60
        marks.append(acc / total_s)
    return SessionClock(bool(in_move), index, total_blocks, net, seg, next_move, focus_end,
                        max(0.0, min(1.0, 1.0 - net / total_s)), tuple(marks))


def due_alerts(next_move_in_s: int | None, fired: frozenset[int] | set[int],
               enabled: tuple[int, ...] = ALERT_LEVELS_S) -> tuple[list[int], frozenset[int]]:
    """Hareket molasına kalan süreye göre çalınacak uyarılar ve güncel \"işlendi\" kümesi.

    Her eşik (300 sn, 60 sn) blok başına bir kez işlenir. Eşik zamanında yakalandıysa (`ALERT_LATE_S` içinde) uyarı verilir;
    geç kalındıysa (uygulama sonradan açıldı, bilgisayar uyudu) sessizce işlenmiş sayılır, böylece geç ses çalmaz.
    `enabled`: ayarla açık bırakılan eşikler; kapalı eşik sessizce işlenmiş sayılır."""
    done = set(fired)
    if next_move_in_s is None or next_move_in_s <= 0:
        return [], frozenset(done)
    due: list[int] = []
    for level in ALERT_LEVELS_S:
        if level in done or next_move_in_s > level:
            continue
        done.add(level)
        if level in enabled and next_move_in_s > level - ALERT_LATE_S:
            due.append(level)
    return due, frozenset(done)


def sub_line(clock: SessionClock, fmt) -> str:
    """İkinci satır metni. Odakta: \"Hareket molasına 24:10\"; son blokta: \"Son blok\"; molada: \"Odak 60:00 · bekliyor\".

    `fmt`: saniyeyi MM:SS yapan fonksiyon (`cornerview.format_clock`)."""
    if clock.in_move:
        return f"Odak {fmt(clock.net_remaining_s)} · bekliyor"
    if clock.next_move_in_s is None:
        return "Son blok"
    return f"Hareket molasına {fmt(clock.next_move_in_s)}"


def alert_level(clock: SessionClock | None, enabled: tuple[int, ...] = ALERT_LEVELS_S) -> int:
    """Alt satırın görsel vurgusu: 0 yok, 1 son 5 dk (yumuşak), 2 son 1 dk (belirgin). Yalnızca açık eşikler sayılır."""
    if clock is None or clock.next_move_in_s is None or clock.next_move_in_s <= 0:
        return 0
    if 60 in enabled and clock.next_move_in_s <= 60:
        return 2
    if 300 in enabled and clock.next_move_in_s <= 300:
        return 1
    return 0
