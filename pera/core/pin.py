"""PIN (T13.6, K-11): çıkış, kaldırma/temizleme, yedekten geri yükleme ve PIN değişikliği için ek sürtünme.

Bu bir güvenlik sınırı değildir (bilgisayarın sahibi ayar dosyasını düzenleyebilir) ve gece kilidini
zayıflatmaz: PIN yalnızca bu eylemlerin ÖNÜNE eklenir, mevcut gerekçe/bekleme kapıları aynen durur.
Varsayılan kapalı. Saf mantık; rastgele tuz dışarıdan (`new_salt`) üretilir ve saat `now_ts` ile gelir.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets

ITERATIONS = 120_000
MIN_LEN, MAX_LEN = 4, 8
MAX_WRONG = 3
LOCK_S = 30


def valid_format(pin: str) -> bool:
    return isinstance(pin, str) and pin.isascii() and pin.isdigit() and MIN_LEN <= len(pin) <= MAX_LEN


def new_salt() -> str:
    return secrets.token_hex(16)


def hash_pin(pin: str, salt_hex: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), bytes.fromhex(salt_hex), ITERATIONS).hex()


def make(pin: str, salt_hex: str | None = None) -> tuple[str, str]:
    """(hash, tuz) çifti üretir. Biçim geçersizse ValueError."""
    if not valid_format(pin):
        raise ValueError(f"PIN {MIN_LEN}–{MAX_LEN} haneli rakamlardan oluşmalı.")
    salt = salt_hex or new_salt()
    return hash_pin(pin, salt), salt


def is_set(pin_hash: str, pin_salt: str) -> bool:
    return len(pin_hash) == 64 and len(pin_salt) == 32


def verify(pin: str, pin_hash: str, pin_salt: str) -> bool:
    if not is_set(pin_hash, pin_salt) or not valid_format(pin):
        return False
    try:
        return hmac.compare_digest(hash_pin(pin, pin_salt), pin_hash)
    except ValueError:
        return False


class Attempts:
    """Yanlış denemeleri sayar: 3 yanlıştan sonra 30 sn beklenir (bellekte; yeniden açılışta sıfırlanır)."""

    def __init__(self) -> None:
        self.wrong = 0
        self.locked_until = 0

    def wait_s(self, now_ts: int) -> int:
        return max(0, int(self.locked_until - now_ts))

    def check(self, pin: str, pin_hash: str, pin_salt: str, now_ts: int) -> tuple[bool, int]:
        """(doğru mu, kalan bekleme sn). Bekleme sürerken deneme sayılmaz ve doğru girilse de kabul edilmez."""
        wait = self.wait_s(now_ts)
        if wait:
            return False, wait
        if verify(pin, pin_hash, pin_salt):
            self.wrong = 0
            return True, 0
        self.wrong += 1
        if self.wrong >= MAX_WRONG:
            self.wrong = 0
            self.locked_until = now_ts + LOCK_S
            return False, LOCK_S
        return False, 0
