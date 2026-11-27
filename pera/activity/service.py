"""Etkinlik servisi: Windows yedek takipçisi + ActivityWatch eşitleme.

Kaynak seçimi
- 'auto': ActivityWatch sağlıklıysa onun verisi kullanılır; erişilemezse Pera'nın
  kendi takipçisi devreye girer. Geçişler zaman damgasıyla kaydedilir.
- 'activitywatch': yalnızca ActivityWatch; kapalıyken veri boşluğu oluşur.
- 'pera': ActivityWatch'a hiç bağlanılmaz.
Tahmin yapılmaz: veri yoksa süre 'bilinmeyen' kalır.
"""
from __future__ import annotations

import datetime as dt
import threading
import time
from dataclasses import dataclass
from typing import Callable

from ..core import categories
from ..core.clock import day_bounds
from ..core.settings import Settings
from ..core.store import Store
from ..logs import get_logger
from . import aw_client
from .winapi import WinApi, compute_pc_on_since

log = get_logger("activity")

AW_SYNC_S = 60
AW_RETRY_S = 45
AW_OVERLAP_S = 600
SESSION_GAP_S = 300


@dataclass
class Snapshot:
    ts: int = 0
    mode: str = "off"            # off | aw | pera | none
    user_active: bool = True
    idle_s: float = 0.0
    locked: bool = False
    app: str | None = None       # yalnızca bellekte; hatırlatma/deneysel test için
    notification: str | None = None
    aw_state: str = "disabled"   # disabled | ok | unreachable | timeout | missing_buckets | bad_response | http | config
    aw_detail: str = ""
    aw_last_sync: int = 0
    pc_on_since: int | None = None


class ActivityService:
    def __init__(self, settings: Settings, store: Store, api: WinApi | None = None,
                 client_factory: Callable[[str, int], aw_client.AwClient] | None = None,
                 poll_s: int = 5):
        self.settings = settings
        self.store = store
        self.api = api or WinApi()
        self._client_factory = client_factory or (lambda host, port: aw_client.AwClient(host, port))
        self.poll_s = poll_s
        self._snapshot = Snapshot()
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_ts: int | None = None
        self._mode = "off"
        self._aw_state = "disabled"
        self._aw_detail = ""
        self._aw_buckets: aw_client.Buckets | None = None
        self._aw_cursor: int | None = None
        self._aw_next = 0
        self._aw_last_sync = 0
        self._fast_startup: bool | None = None

    # -- iş parçacığı ------------------------------------------------------------
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="PeraActivity", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.step(int(time.time()))
            except Exception as exc:  # servis hiçbir koşulda uygulamayı düşürmemeli
                log.error("etkinlik adımı başarısız (%s)", type(exc).__name__)
            self._stop.wait(self.poll_s)

    def snapshot(self) -> Snapshot:
        with self._lock:
            return Snapshot(**self._snapshot.__dict__)

    # -- yardımcılar ----------------------------------------------------------------
    def _cfg(self) -> dict:
        return self.settings.get("tracking")

    def transform_app(self, app: str | None, cfg: dict) -> str | None:
        level = cfg["store_level"]
        if level == "none":
            return None
        if app is None:
            return None
        if app in cfg["excluded_apps"]:
            return categories.EXCLUDED_LABEL
        return categories.category_of(app) if level == "category" else app

    def _needs_foreground(self, cfg: dict) -> bool:
        if cfg["enabled"] and cfg["store_level"] != "none":
            return True
        return bool(self.settings.get("awareness", "enabled"))

    # -- tek adım (test edilebilir) ---------------------------------------------------
    def step(self, now_ts: int) -> Snapshot:
        cfg = self._cfg()
        idle = self.api.idle_seconds()
        locked = bool(self.api.session_locked())
        idle_s = 0.0 if idle is None else float(idle)
        active = (idle is None or idle_s < cfg["afk_after_s"]) and not locked
        app = self.api.foreground_process() if (active and self._needs_foreground(cfg)) else None
        notification = self.api.notification_state()

        prev = self._last_ts
        max_gap = max(20, 4 * self.poll_s)
        gap = prev is not None and now_ts - prev > max_gap
        span_start = prev if (prev is not None and not gap) else now_ts - self.poll_s
        self._last_ts = now_ts

        if gap and cfg["enabled"]:
            self.store.add_source_event(now_ts, "gap", None, None, f"{now_ts - prev} sn veri yok")
            if now_ts - prev > SESSION_GAP_S:
                self.store.set_meta("pc_session_start", str(now_ts - self.poll_s))
        if prev is None and cfg["enabled"] and self.store.get_meta("pc_session_start") is None:
            self.store.set_meta("pc_session_start", str(now_ts - self.poll_s))

        if cfg["enabled"]:
            self.store.add_pc_on(span_start, now_ts)
            self._maybe_sync_aw(now_ts, cfg)
            mode = self._compute_mode(cfg)
            if mode == "pera":
                state = "active" if active else "idle"
                self.store.add_activity("pera", state, self.transform_app(app, cfg) if active else None,
                                        span_start, now_ts)
        else:
            self._aw_state, self._aw_detail, self._aw_buckets = "disabled", "", None
            mode = "off"
        self._set_mode(mode, now_ts)

        if self._fast_startup is None:
            self._fast_startup = self.api.fast_startup_enabled()
        session = self.store.get_meta("pc_session_start")
        snap = Snapshot(
            ts=now_ts, mode=mode, user_active=active, idle_s=idle_s, locked=locked, app=app,
            notification=notification, aw_state=self._aw_state, aw_detail=self._aw_detail,
            aw_last_sync=self._aw_last_sync,
            pc_on_since=compute_pc_on_since(now_ts, self.api.uptime_seconds(), self._fast_startup,
                                            int(session) if session and session.isdigit() else None))
        with self._lock:
            self._snapshot = snap
        return snap

    def _compute_mode(self, cfg: dict) -> str:
        source = cfg["source"]
        if source == "pera":
            return "pera"
        if self._aw_state == "ok":
            return "aw"
        return "none" if source == "activitywatch" else "pera"

    def _set_mode(self, mode: str, now_ts: int) -> None:
        if mode != self._mode:
            if self._mode != "off" or mode != "off":
                self.store.add_source_event(now_ts, "switch", self._mode, mode, self._aw_state)
            self._mode = mode

    # -- ActivityWatch ------------------------------------------------------------------
    def _maybe_sync_aw(self, now_ts: int, cfg: dict) -> None:
        if cfg["source"] == "pera":
            self._aw_state, self._aw_detail = "disabled", ""
            return
        if now_ts < self._aw_next:
            return
        try:
            client = self._client_factory(cfg["aw_host"], cfg["aw_port"])
            if self._aw_buckets is None:
                self._aw_buckets = client.discover()
            day_lo, _ = day_bounds(dt.date.fromtimestamp(now_ts))
            lo = max(day_lo, now_ts - 36 * 3600)
            if self._aw_cursor:
                lo = min(now_ts, max(now_ts - 36 * 3600, self._aw_cursor - AW_OVERLAP_S))
            rows = aw_client.fetch_rows(client, self._aw_buckets, lo, now_ts)
            rows = [(s, e, st, self.transform_app(app, cfg) if st == "active" else None) for s, e, st, app in rows]
            self.store.replace_activity_range("aw", lo, now_ts, rows)
            self._aw_cursor = now_ts
            self._aw_last_sync = now_ts
            self._aw_state, self._aw_detail = "ok", ""
            self._aw_next = now_ts + AW_SYNC_S
        except aw_client.AwError as exc:
            self._aw_state, self._aw_detail = exc.kind, exc.detail
            self._aw_buckets = None
            self._aw_next = now_ts + AW_RETRY_S
        except Exception as exc:
            log.error("ActivityWatch eşitlemesi başarısız (%s)", type(exc).__name__)
            self._aw_state, self._aw_detail = "bad_response", type(exc).__name__
            self._aw_buckets = None
            self._aw_next = now_ts + AW_RETRY_S

    def test_connection(self, host: str, port: int) -> tuple[bool, str]:
        """Ayarlar ekranındaki 'Bağlantıyı dene' için. Veri yazmaz."""
        try:
            client = self._client_factory(host, port)
            info = client.info()
            client.discover()
            version = info.get("version") if isinstance(info.get("version"), str) else "?"
            return True, f"Bağlandı (ActivityWatch {version[:20]})."
        except aw_client.AwError as exc:
            messages = {
                "unreachable": "Sunucuya ulaşılamadı. ActivityWatch açık mı?",
                "timeout": "Sunucu zamanında yanıt vermedi.",
                "missing_buckets": f"Gerekli izleyici bulunamadı ({exc.detail}). Pencere ve AFK izleyicileri çalışmalı.",
                "bad_response": "Beklenmeyen bir yanıt geldi.",
                "too_large": "Yanıt beklenenden çok büyük.",
                "http": "Sunucu hata döndürdü.",
                "config": "Adres yalnızca yerel olabilir.",
            }
            return False, messages.get(exc.kind, "Bağlantı kurulamadı.")
