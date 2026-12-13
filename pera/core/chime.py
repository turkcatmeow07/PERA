"""Mola/odak bitiş sesi: 528 Hz sinüs, 1,5 sn, yumuşak zarf. Bellekte WAV üretilir; yeni bağımlılık yok (K-13).

Hareket molası uyarıları (K-40) bitiş sesinden ayrıdır: daha alçak, daha kısa, yarı genlikte; son 5 dk tek ton,
son 1 dk iki kısa ton (bakmadan ayırt edilir). Odağı bölmemesi için hiçbiri sert atak ya da yüksek ton içermez."""
from __future__ import annotations

import io
import math
import struct
import wave

FREQ_HZ = 528.0
DURATION_S = 1.5
PEAK = 0.15                  # tepe genlik (tam ölçeğe göre)
FLOOR = 0.0001
ATTACK_S = 0.05
RELEASE_END_S = 1.4
RATE = 22050


def envelope(t: float) -> float:
    """Üstel zarf: 0,0001 → 0,15 (0,05 sn) → 0,0001 (1,4 sn); sonrası sessizlik."""
    if t < 0 or t >= DURATION_S:
        return 0.0
    if t < ATTACK_S:
        return FLOOR * (PEAK / FLOOR) ** (t / ATTACK_S)
    if t < RELEASE_END_S:
        return PEAK * (FLOOR / PEAK) ** ((t - ATTACK_S) / (RELEASE_END_S - ATTACK_S))
    return FLOOR


def make_wav(rate: int = RATE) -> bytes:
    frames = bytearray()
    for i in range(int(DURATION_S * rate)):
        t = i / rate
        sample = math.sin(2 * math.pi * FREQ_HZ * t) * envelope(t)
        frames += struct.pack("<h", int(max(-1.0, min(1.0, sample)) * 32767))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))
    return buf.getvalue()


# ---- Hareket molası uyarıları (K-40) ------------------------------------------------------------------------
WARN_PEAK = 0.07                         # bitiş sesinin (0,15) yarısından az
WARN_ATTACK_S = 0.08
WARN_TONES = {                           # eşik (sn) -> [(frekans Hz, süre sn)]
    300: [(392.0, 0.9)],                 # son 5 dk: tek yumuşak ton (G4)
    60: [(392.0, 0.45), (493.88, 0.55)], # son 1 dk: iki kısa ton (G4, B4)
}
WARN_GAP_S = 0.12


def warn_envelope(t: float, duration: float) -> float:
    """Yumuşak giriş (0,08 sn) ve üstel sönüm; 0 ile `duration` dışında sessizlik."""
    if t < 0 or t >= duration:
        return 0.0
    if t < WARN_ATTACK_S:
        return WARN_PEAK * (t / WARN_ATTACK_S) ** 2
    return WARN_PEAK * (FLOOR / WARN_PEAK) ** ((t - WARN_ATTACK_S) / max(0.01, duration - WARN_ATTACK_S))


def warn_duration_s(level: int) -> float:
    tones = WARN_TONES.get(level, WARN_TONES[300])
    return sum(d for _f, d in tones) + WARN_GAP_S * (len(tones) - 1)


def make_warn_wav(level: int = 300, rate: int = RATE) -> bytes:
    """Hareket molası uyarısı (300 = son 5 dk, 60 = son 1 dk). Bellekte WAV."""
    tones = WARN_TONES.get(level, WARN_TONES[300])
    frames = bytearray()
    for n, (freq, dur) in enumerate(tones):
        for i in range(int(dur * rate)):
            t = i / rate
            sample = math.sin(2 * math.pi * freq * t) * warn_envelope(t, dur)
            frames += struct.pack("<h", int(max(-1.0, min(1.0, sample)) * 32767))
        if n < len(tones) - 1:
            frames += b"\x00\x00" * int(WARN_GAP_S * rate)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))
    return buf.getvalue()
