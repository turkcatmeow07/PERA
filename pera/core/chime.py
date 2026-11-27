"""Mola/odak bitiş sesi: 528 Hz sinüs, 1,5 sn, yumuşak zarf. Bellekte WAV üretilir; yeni bağımlılık yok (K-13)."""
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
