"""Gözcü: Pera kapatılırsa (ör. Görev Yöneticisi) Windows Görev Zamanlayıcı onu yeniden başlatır.

Ayrı bir bekçi süreci yoktur: "Pera Guard" görevi her dakika `Pera.exe --guard` çalıştırır.
Pera zaten açıksa tek-örnek kilidi yüzünden hemen çıkar; kapalıysa başlatır. Tepsiden gerekçeyle
çıkıldığında Pera bir "meşru çıkış" işareti bırakır ve gözcü aynı oturumda onu yeniden açmaz.
Bu bir güvenlik sınırı değildir: Görev Zamanlayıcı'dan görevi silmek mümkündür.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from xml.sax.saxutils import escape

GUARD_TASK_NAME = "Pera Guard"
GUARD_INTERVAL_MIN = 1
LEGIT_EXIT_FILE = "legit_exit.json"
LEGIT_EXIT_MAX_AGE_S = 12 * 3600


def build_task_xml(exe_path: str, interval_min: int = GUARD_INTERVAL_MIN, start: dt.datetime | None = None) -> str:
    """Görev Zamanlayıcı XML'i: her N dakikada bir Pera.exe --guard; pilde de çalışır, süre sınırı yok."""
    start = start or dt.datetime(2026, 1, 1, 0, 0, 0)
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>Pera kapatılırsa yeniden başlatır (gece kilidinin devamlılığı için).</Description>
  </RegistrationInfo>
  <Triggers>
    <TimeTrigger>
      <Repetition>
        <Interval>PT{int(interval_min)}M</Interval>
        <StopAtDurationEnd>false</StopAtDurationEnd>
      </Repetition>
      <StartBoundary>{start.isoformat(timespec="seconds")}</StartBoundary>
      <Enabled>true</Enabled>
    </TimeTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <IdleSettings>
      <StopOnIdleEnd>false</StopOnIdleEnd>
      <RestartOnIdle>false</RestartOnIdle>
    </IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{escape(exe_path)}</Command>
      <Arguments>--guard</Arguments>
    </Exec>
  </Actions>
</Task>
"""


# ---- Meşru çıkış işareti ---------------------------------------------------------------------------
def mark_legit_exit(directory: Path, tick_ms: int, now_ts: int) -> None:
    try:
        (directory / LEGIT_EXIT_FILE).write_text(json.dumps({"tick_ms": int(tick_ms), "ts": int(now_ts)}), encoding="utf-8")
    except OSError:
        pass


def clear_legit_exit(directory: Path) -> None:
    try:
        (directory / LEGIT_EXIT_FILE).unlink()
    except OSError:
        pass


def legit_exit_active(directory: Path, tick_ms: int, now_ts: int) -> bool:
    """İşaret yalnızca aynı açılış oturumunda (tick sayacı geriye gitmediyse) ve 12 saat içinde geçerlidir."""
    try:
        data = json.loads((directory / LEGIT_EXIT_FILE).read_text(encoding="utf-8"))
        marked_tick, marked_ts = int(data["tick_ms"]), int(data["ts"])
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return now_ts - marked_ts <= LEGIT_EXIT_MAX_AGE_S and tick_ms >= marked_tick


def must_ignore_legit_exit(settings, now: dt.datetime, minutes: int = 15) -> bool:
    """Zorunlu kapanış bölgesine `minutes` dakika kala (ve bölge içinde) meşru çıkış işareti yok sayılır:
    Pera gerekçeyle kapatılmış olsa bile gözcü onu geri açar."""
    from .core import sleepplan
    from .core.clock import parse_hhmm
    if not settings.get("night", "shutdown_enabled"):
        return False
    sl = settings.get("sleep")
    night, _status = sleepplan.find_night(now, parse_hhmm(sl["bedtime"]), parse_hhmm(sl["wake"]), set(sl["weekdays"]))
    if not sleepplan.zone_valid(night):
        return False
    return night.latest_shutdown - dt.timedelta(minutes=minutes) <= now < night.wake


def stored_key(exe: str, interval_min: int = GUARD_INTERVAL_MIN) -> str:
    """Kurulu görevin kimliği: exe yolu + aralık. Aralık değişince görev yeniden kurulur."""
    return f"{exe}|{int(interval_min)}"


def sync_plan(frozen: bool, enabled: bool, exists: bool, stored_exe: str | None, exe: str,
              interval_min: int = GUARD_INTERVAL_MIN) -> str:
    """Açılışta görevin ne yapılacağı: 'install', 'remove' ya da 'none'.
    `stored_exe` eski sürümlerde yalnızca yol, yenilerde `yol|aralık` olabilir; aralık farklıysa yeniden kurulur."""
    if not frozen:
        return "none"                       # geliştirme ortamında görev kurulmaz
    if enabled:
        return "install" if (not exists or stored_exe != stored_key(exe, interval_min)) else "none"
    return "remove" if exists else "none"
