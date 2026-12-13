"""Arkadaş kartı (Tur 14, K-45): hesap ve bulut olmadan, metinle (pano/dosya) eşleşme. Saf mantık.

Kart: `PERA1.<base64url(json)>.<6 hane sağlama>`. Yalnızca takma ad ve kullanıcının seçtiği sayılar girer;
gerekçe, görev metni, uyku saati ve +18 sayısı kartta bulunmaz. Sağlama bozulmayı yakalar, kimlik doğrulaması değildir.
"""
from __future__ import annotations

import base64
import hashlib
import json
import secrets

PREFIX = "PERA1"
FIELDS = ("focus_min_week", "tasks_done_week")
FIELD_LABELS = {"focus_min_week": "haftalık odak", "tasks_done_week": "tamamlanan iş"}
MAX_NICK = 20
MAX_FRIENDS = 5
MAX_CARD_CHARS = 600


class CardError(ValueError):
    """Kullanıcıya gösterilebilir Türkçe mesaj taşır."""


def new_id() -> str:
    return secrets.token_hex(4)


def clean_nick(text: str) -> str:
    return " ".join(str(text).split())[:MAX_NICK]


def _check(body: str) -> str:
    return hashlib.sha256(body.encode("ascii")).hexdigest()[:6]


def make_card(self_id: str, nick: str, values: dict, now_ts: int) -> str:
    """Yalnızca FIELDS içindeki, negatif olmayan tam sayılar yazılır."""
    nick = clean_nick(nick)
    if not nick:
        raise CardError("Önce bir takma ad yaz.")
    data = {"id": self_id, "n": nick, "t": int(now_ts)}
    for key in FIELDS:
        v = values.get(key)
        if isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 100000:
            data[key] = v
    body = base64.urlsafe_b64encode(json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).decode("ascii").rstrip("=")
    return f"{PREFIX}.{body}.{_check(body)}"


def parse_card(text: str) -> dict:
    """Kartı doğrular; {'id','nick','ts', alanlar...} döndürür, geçersizse CardError."""
    text = (text or "").strip()
    if not text or len(text) > MAX_CARD_CHARS:
        raise CardError("Bu bir Pera arkadaş kartı değil.")
    parts = text.split(".")
    if len(parts) != 3 or parts[0] != PREFIX or not parts[1].isascii():
        raise CardError("Bu bir Pera arkadaş kartı değil.")
    body, check = parts[1], parts[2]
    if _check(body) != check:
        raise CardError("Kart bozulmuş görünüyor; yeniden kopyala.")
    try:
        data = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise CardError("Kart okunamadı.")
    if not isinstance(data, dict) or not isinstance(data.get("id"), str) or not isinstance(data.get("n"), str) \
            or not isinstance(data.get("t"), int):
        raise CardError("Kart okunamadı.")
    sid = data["id"]
    if len(sid) != 8 or any(c not in "0123456789abcdef" for c in sid):
        raise CardError("Kart okunamadı.")
    out = {"id": sid, "nick": clean_nick(data["n"]), "ts": data["t"]}
    if not out["nick"]:
        raise CardError("Kartta takma ad yok.")
    for key in FIELDS:
        v = data.get(key)
        if isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 100000:
            out[key] = v
    return out


def add_friend(friends: list[dict], card: dict, self_id: str) -> list[dict]:
    """Aynı kimlik güncellenir; kendi kartın eklenmez; en çok MAX_FRIENDS."""
    if card["id"] == self_id:
        raise CardError("Bu senin kendi kartın.")
    out = [f for f in friends if f.get("id") != card["id"]]
    if len(out) >= MAX_FRIENDS:
        raise CardError(f"En çok {MAX_FRIENDS} arkadaş eklenebilir; birini kaldır.")
    out.append(card)
    return out


def friend_lines(friends: list[dict]) -> list[str]:
    """Her arkadaş için tek satır; sıralama ya da 'kim önde' yok (puan/yarış yok)."""
    lines = []
    for f in friends:
        bits = []
        if "focus_min_week" in f:
            bits.append(f"haftalık odak {f['focus_min_week'] // 60} sa {f['focus_min_week'] % 60} dk")
        if "tasks_done_week" in f:
            bits.append(f"{f['tasks_done_week']} iş tamamlandı")
        lines.append(f"{f['nick']}: " + (", ".join(bits) if bits else "yalnızca ad paylaştı"))
    return lines
