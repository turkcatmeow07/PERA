""""Eğer X ise Y" niyet kuralları (T4.3, K-12). Kullanıcı kendi cümlesini yazar; tetikleyiciler sınırlı bir kümedir.

Yalnızca yerel: kural metni günlüğe, dışa aktarmaya ve haftalık özete girmez. Saf mantık; saat dışarıdan gelir.
"""
from __future__ import annotations

import datetime as dt
from typing import Iterable

from .clock import parse_hhmm

TIME, FOCUS_END, BREAK_START, NIGHT_CARD = "time", "focus_end", "break_start", "night_card"
TRIGGERS = (TIME, FOCUS_END, BREAK_START, NIGHT_CARD)
MAX_RULES = 8
MAX_TEXT = 140
TIME_WINDOW_MIN = 10            # saat kuralı, belirlenen andan sonra en çok bu kadar süre geçerlidir
DEFAULT_AT = "09:00"

FORM_LABELS = {TIME: "saat", FOCUS_END: "odak bitince", BREAK_START: "mola başlayınca", NIGHT_CARD: "kapanış kartı gelince"}


def card_title(rule: dict) -> str:
    """Kartın başlığı: "Eğer odak bittiyse"."""
    when = rule.get("when")
    if when == TIME:
        return f"Eğer saat {rule.get('at') or DEFAULT_AT} olduysa"
    return {FOCUS_END: "Eğer odak bittiyse", BREAK_START: "Eğer mola başladıysa",
            NIGHT_CARD: "Eğer kapanış kartı geldiyse"}.get(when, "Niyetin")


def rule_key(rule: dict) -> str:
    return f"{rule.get('when')}|{rule.get('at', '')}|{rule.get('text', '')}"


def clean_rule(raw: object) -> dict | None:
    """Tek bir kuralı doğrular. Geçersizse None. Saat yalnızca `time` tetikleyicisinde anlamlıdır."""
    if not isinstance(raw, dict) or raw.get("when") not in TRIGGERS:
        return None
    text = " ".join(str(raw.get("text", "")).split())[:MAX_TEXT]
    if not text:
        return None
    at = ""
    if raw["when"] == TIME:
        parsed = parse_hhmm(raw.get("at"))
        at = f"{parsed.hour:02d}:{parsed.minute:02d}" if parsed else DEFAULT_AT
    return {"when": raw["when"], "at": at, "text": text}


def clean_rules(raw: object) -> list[dict]:
    if not isinstance(raw, list):
        return []
    out: list[dict] = []
    seen: set[str] = set()
    for item in raw:
        rule = clean_rule(item)
        if rule is None or rule_key(rule) in seen:
            continue
        seen.add(rule_key(rule))
        out.append(rule)
        if len(out) >= MAX_RULES:
            break
    return out


def rules_for(trigger: str, rules: Iterable[dict]) -> list[dict]:
    return [r for r in rules if r.get("when") == trigger]


def time_due(rule: dict, now: dt.datetime) -> bool:
    """Saat kuralı: belirlenen andan sonraki ilk 10 dakika içinde mi?"""
    if rule.get("when") != TIME:
        return False
    at = parse_hhmm(rule.get("at"))
    if not at:
        return False
    start = now.replace(hour=at.hour, minute=at.minute, second=0, microsecond=0)
    return dt.timedelta(0) <= now - start < dt.timedelta(minutes=TIME_WINDOW_MIN)


def due_time_rules(rules: Iterable[dict], now: dt.datetime, fired: set[str]) -> list[dict]:
    """Bugün henüz gösterilmemiş ve zamanı gelmiş saat kuralları."""
    return [r for r in rules if time_due(r, now) and rule_key(r) not in fired]


def host_lines(rules: Iterable[dict]) -> str:
    """Başka bir kartın (odak bitti, kapanış) altına eklenen niyet satırları."""
    return "\n".join(f"Niyetin: {r['text']}" for r in rules)
