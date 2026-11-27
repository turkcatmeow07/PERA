"""Korunan ayarların bütünlüğü: Pera kapalıyken ayar dosyası elle düzenlenirse değişiklik geri alınır.

Pera, korunan ayarların son geçerli değerlerini iki ayrı yere yazar (veritabanı ve Windows kayıt defteri).
Açılışta ayar dosyasındaki değer bunlardan farklıysa uygulamanın bildiği son değer geri yüklenir.
Bu bir kilit değil, hız kesicidir: bilgisayarın sahibi her şeyi silebilir; amaç tek dosya düzenleyerek
uyku planını ya da zorunlu kapanışı sessizce kapatmayı engellemektir.
"""
from __future__ import annotations

import json
from typing import Any

PROTECTED: tuple[tuple[str, str], ...] = (
    ("sleep", "bedtime"), ("sleep", "wake"), ("sleep", "weekdays"),
    ("night", "shutdown_enabled"), ("discipline", "mode"), ("guard", "enabled"),
)
SNAPSHOT_KEY = "protected_snapshot"


def snapshot(settings) -> dict[str, Any]:
    return {f"{s}.{k}": settings.get(s, k) for s, k in PROTECTED}


def dump(snap: dict[str, Any]) -> str:
    return json.dumps(snap, sort_keys=True, ensure_ascii=False)


def load(text: str | None) -> dict[str, Any] | None:
    if not text:
        return None
    try:
        data = json.loads(text)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _same(a: Any, b: Any) -> bool:
    if isinstance(a, list) and isinstance(b, list):
        return sorted(a) == sorted(b)
    return a == b


def reconcile(settings, stored: dict[str, Any] | None) -> list[str]:
    """Ayar dosyasındaki korunan değerler kayıtlı son değerlerden farklıysa geri yükler; değişenlerin adını döndürür."""
    if not stored:
        return []
    changed: list[str] = []
    for section, key in PROTECTED:
        name = f"{section}.{key}"
        if name not in stored:
            continue
        if not _same(settings.get(section, key), stored[name]):
            settings.update(section, **{key: stored[name]})
            changed.append(name)
    return changed


def choose(db_text: str | None, kv_text: str | None) -> dict[str, Any] | None:
    """İki kayıt yerinden biri silinmişse diğeri geçerli olur; ikisi de varsa veritabanındaki esas alınır."""
    return load(db_text) or load(kv_text)
