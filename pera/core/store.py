"""Yerel SQLite deposu.

- Tüm sorgular parametrelidir; kullanıcı metni hiçbir zaman SQL'e eklenmez.
- WAL kipi, kısa zaman aşımı ve tek bağlantı + kilit (birden çok iş parçacığı).
- Bozuk veritabanı kenara alınır ve yenisi açılır; uygulama çökmez.
- Pencere başlığı, URL veya içerik için sütun yoktur.
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Iterable

from ..logs import get_logger

log = get_logger("store")

SCHEMA_VERSION = 10
_SCHEMA_V1 = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE source_events (
    id INTEGER PRIMARY KEY, ts INTEGER NOT NULL, kind TEXT NOT NULL,
    from_source TEXT, to_source TEXT, detail TEXT);
CREATE TABLE activity_intervals (
    id INTEGER PRIMARY KEY, start_ts INTEGER NOT NULL, end_ts INTEGER NOT NULL,
    source TEXT NOT NULL, state TEXT NOT NULL, app TEXT);
CREATE INDEX idx_activity_time ON activity_intervals (start_ts, end_ts);
CREATE TABLE pc_on (id INTEGER PRIMARY KEY, start_ts INTEGER NOT NULL, end_ts INTEGER NOT NULL);
CREATE INDEX idx_pc_on_time ON pc_on (start_ts, end_ts);
CREATE TABLE daily_summaries (
    day TEXT PRIMARY KEY, uptime_s INTEGER NOT NULL, active_s INTEGER NOT NULL,
    idle_s INTEGER NOT NULL, unknown_s INTEGER NOT NULL, version INTEGER NOT NULL, computed_ts INTEGER NOT NULL);
CREATE TABLE focus_sessions (
    id INTEGER PRIMARY KEY, kind TEXT NOT NULL, start_ts INTEGER NOT NULL, end_ts INTEGER,
    planned_s INTEGER NOT NULL, actual_s INTEGER, status TEXT NOT NULL DEFAULT 'running');
CREATE INDEX idx_focus_time ON focus_sessions (start_ts);
CREATE TABLE reminder_history (id INTEGER PRIMARY KEY, ts INTEGER NOT NULL, kind TEXT NOT NULL, action TEXT);
CREATE INDEX idx_reminder_time ON reminder_history (ts);
CREATE TABLE snooze_records (
    id INTEGER PRIMARY KEY, start_ts INTEGER NOT NULL, until_ts INTEGER NOT NULL,
    kind TEXT NOT NULL, reason TEXT NOT NULL, ended_ts INTEGER);
CREATE TABLE tasks (
    id INTEGER PRIMARY KEY, text TEXT NOT NULL, created_ts INTEGER NOT NULL, done_ts INTEGER);
CREATE TABLE night_state (anchor TEXT PRIMARY KEY, data TEXT NOT NULL);
"""

_SCHEMA_V2 = """
CREATE TABLE daily_checkins (
    day TEXT PRIMARY KEY, wake_quality INTEGER, morning_done INTEGER NOT NULL DEFAULT 0,
    evening_done INTEGER NOT NULL DEFAULT 0, updated_ts INTEGER NOT NULL
);
"""

_SCHEMA_V3 = "DROP TABLE IF EXISTS protection_reports"
_SCHEMA_V4 = (
    "ALTER TABLE focus_sessions ADD COLUMN purpose TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE focus_sessions ADD COLUMN reflection TEXT",
)

_SCHEMA_V5 = (
    "CREATE TABLE notifications (id INTEGER PRIMARY KEY, ts INTEGER NOT NULL, kind TEXT NOT NULL, "
    "title TEXT NOT NULL, body TEXT NOT NULL, read_ts INTEGER)",
    "CREATE INDEX idx_notifications_ts ON notifications (ts)",
)


_SCHEMA_V6 = ("ALTER TABLE daily_checkins ADD COLUMN phone_min INTEGER",)
# Şema 7: "aklıma takılanlar" (Odak Köşesi). Yalnızca yerel; günlüğe, dışa aktarmaya ve haftalık özete girmez.
_SCHEMA_V7 = ("CREATE TABLE parked (id INTEGER PRIMARY KEY, text TEXT NOT NULL, created_ts INTEGER NOT NULL)",)
# Şema 8: odak ölçümleri (Tur 7). Yeni sütunlar; veri silinmez. NULL = ölçülmedi. Hepsi kullanıcının kendi, yerel verisi.
#   start_delay_s: amaca ilk yazma ile Başlat arası süre (sn); distract_count / first_distract_s: "Dağıldım" beyanı sayısı ve
#   ilk beyanın bloğun başlangıcından uzaklığı (sn). Pera dağılmayı ölçemez; bunlar kullanıcının dokunuşlarıdır.
_SCHEMA_V8 = (
    "ALTER TABLE focus_sessions ADD COLUMN start_delay_s INTEGER",
    "ALTER TABLE focus_sessions ADD COLUMN distract_count INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE focus_sessions ADD COLUMN first_distract_s INTEGER",
)
# Şema 9: günlük plan dokunuşları (Tur 8). Yeni sütun/tablo; veri silinmez. Hepsi yerel; ad/metin varsayılan dışa aktarmada yok.
#   tasks.floor_text: işin "en kötü günde yapılacak minimum" hâli (T8.1); daily_checkins.plan_focus_min: günün odak planı (T8.3);
#   deadlines: sınav/teslim geri sayımı (T8.4); archived_ts dolu = tarihi geçmiş, arşivde.
_SCHEMA_V9 = (
    "ALTER TABLE tasks ADD COLUMN floor_text TEXT",
    "ALTER TABLE daily_checkins ADD COLUMN plan_focus_min INTEGER",
    "CREATE TABLE deadlines (id INTEGER PRIMARY KEY, name TEXT NOT NULL, due_day TEXT NOT NULL, "
    "target_min INTEGER NOT NULL DEFAULT 0, created_ts INTEGER NOT NULL, archived_ts INTEGER)",
)
# Şema 10: plan ve ölçüm (Tur 10). Yeni sütun/tablo; veri silinmez. Hepsi yerel; ad/metin varsayılan dışa aktarmada yok.
#   tasks.plan_day: ileri tarihli plan, "YYYY-MM-DD" (T10.2); daily_checkins.energy: günün enerjisi 1-5, kullanıcı beyanı (T10.6);
#   anchors: kullanıcının kendi sabit saatleri (T10.7); days = 7 karakter (Pzt..Paz), "1" o gün geçerli.
_SCHEMA_V10 = (
    "ALTER TABLE tasks ADD COLUMN plan_day TEXT",
    "ALTER TABLE daily_checkins ADD COLUMN energy INTEGER",
    "CREATE TABLE anchors (id INTEGER PRIMARY KEY, label TEXT NOT NULL, start_hhmm TEXT NOT NULL, end_hhmm TEXT NOT NULL, \
days TEXT NOT NULL DEFAULT '1111111', created_ts INTEGER NOT NULL)",
)
DEADLINES_MAX = 20
DEADLINE_NAME_MAX = 40
DEADLINE_ARCHIVE_KEEP = 30
FLOOR_TEXT_MAX = 140
PARKED_MAX = 50
PARKED_TEXT_MAX = 90


class ParkedFull(ValueError):
    """Aklıma takılanlar dolu (en çok 50); yeni kayıt reddedilir, en eskisi silinmez."""


class Store:
    def __init__(self, path: Path | str):
        self.path = path
        self.recovered_from_corruption = False
        self._lock = threading.RLock()
        self._conn = self._open()

    # -- açılış / geçiş -------------------------------------------------------
    def _connect(self) -> sqlite3.Connection:
        """Bağlantıyı tüm PRAGMA'lar başarıyla uygulandıktan sonra döndür.

        Bozuk bir dosyada journal_mode=WAL bile DatabaseError üretebilir. Eski
        sürümde bu sırada oluşturulan bağlantı açık kalıyor, Windows da dosyayı
        karantinaya taşımayı/temporary directory'yi silmeyi reddediyordu.
        """
        conn = sqlite3.connect(str(self.path), check_same_thread=False, timeout=3.0, isolation_level=None)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA busy_timeout=3000")
            if str(self.path) != ":memory:":
                conn.execute("PRAGMA journal_mode=WAL")
                conn.execute("PRAGMA synchronous=NORMAL")
            return conn
        except Exception:
            conn.close()
            raise

    def _open(self) -> sqlite3.Connection:
        conn: sqlite3.Connection | None = None
        try:
            conn = self._connect()
            if str(self.path) != ":memory:":
                row = conn.execute("PRAGMA integrity_check").fetchone()
                if not row or row[0] != "ok":
                    raise sqlite3.DatabaseError("bütünlük denetimi başarısız")
            self._migrate(conn)
            return conn
        except sqlite3.DatabaseError as exc:
            if conn is not None:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass
            log.error("veritabanı açılamadı (%s); yenisi oluşturuluyor", type(exc).__name__)
            self._quarantine()
            self.recovered_from_corruption = True
            conn = self._connect()
            try:
                self._migrate(conn)
                return conn
            except Exception:
                conn.close()
                raise

    def _quarantine(self) -> None:
        if str(self.path) == ":memory:":
            return
        path = Path(self.path)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        for suffix in ("", "-wal", "-shm"):
            src = Path(str(path) + suffix)
            if src.exists():
                try:
                    src.replace(src.with_name(f"{src.name}.corrupt-{stamp}"))
                except OSError:
                    pass

    def _migrate(self, conn: sqlite3.Connection) -> None:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA_VERSION:
            raise sqlite3.DatabaseError("veritabanı daha yeni bir sürümden")
        if version == SCHEMA_VERSION:
            return
        if version > 0 and str(self.path) != ":memory:":
            # WAL kipindeki bir DB'yi copy2 ile kopyalamak son commit'leri dışarıda
            # bırakabilir. SQLite backup API, açık WAL dahil tutarlı bir snapshot alır.
            backup = None
            try:
                backup = sqlite3.connect(f"{self.path}.v{version}.bak")
                conn.backup(backup)
            except (OSError, sqlite3.Error) as exc:
                log.warning("şema öncesi veritabanı yedeği alınamadı (%s)", type(exc).__name__)
            finally:
                if backup is not None:
                    backup.close()
        conn.execute("BEGIN")
        try:
            if version < 1:
                for statement in _SCHEMA_V1.strip().split(";\n"):
                    if statement.strip():
                        conn.execute(statement)
            if version < 2:
                for statement in _SCHEMA_V2.strip().split(";\n"):
                    if statement.strip():
                        conn.execute(statement)
            if version < 3:
                conn.execute(_SCHEMA_V3)
            if version < 4:
                for statement in _SCHEMA_V4:
                    conn.execute(statement)
            if version < 5:
                for statement in _SCHEMA_V5:
                    conn.execute(statement)
            if version < 6:
                for statement in _SCHEMA_V6:
                    conn.execute(statement)
            if version < 7:
                for statement in _SCHEMA_V7:
                    conn.execute(statement)
            if version < 8:
                for statement in _SCHEMA_V8:
                    conn.execute(statement)
            if version < 9:
                for statement in _SCHEMA_V9:
                    conn.execute(statement)
            if version < 10:
                for statement in _SCHEMA_V10:
                    conn.execute(statement)
            conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise

    def close(self) -> None:
        with self._lock:
            try:
                self._conn.close()
            except (sqlite3.Error, AttributeError):
                pass

    def __del__(self):
        # A final safety net for short-lived stores and test fixtures. Production
        # shutdown still calls close() explicitly.
        try:
            self.close()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, _exc_type, _exc, _tb):
        self.close()

    # -- yardımcılar ----------------------------------------------------------
    def _exec(self, sql: str, params: Iterable[Any] = ()) -> sqlite3.Cursor:
        with self._lock:
            return self._conn.execute(sql, tuple(params))

    def _all(self, sql: str, params: Iterable[Any] = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._conn.execute(sql, tuple(params)).fetchall()

    def _one(self, sql: str, params: Iterable[Any] = ()) -> sqlite3.Row | None:
        with self._lock:
            return self._conn.execute(sql, tuple(params)).fetchone()

    def transaction(self):
        return _Tx(self)

    # -- meta -------------------------------------------------------------------
    def get_meta(self, key: str, default: str | None = None) -> str | None:
        row = self._one("SELECT value FROM meta WHERE key=?", (key,))
        return row["value"] if row else default

    def set_meta(self, key: str, value: str) -> None:
        self._exec("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                   (key, value))

    def get_json(self, key: str, default: Any = None) -> Any:
        raw = self.get_meta(key)
        if raw is None:
            return default
        try:
            return json.loads(raw)
        except ValueError:
            return default

    def set_json(self, key: str, value: Any) -> None:
        self.set_meta(key, json.dumps(value, ensure_ascii=False))

    # -- etkinlik -----------------------------------------------------------------
    def add_pc_on(self, start: int, end: int, tolerance: int = 2) -> None:
        if end <= start:
            return
        with self._lock:
            last = self._conn.execute("SELECT id,start_ts,end_ts FROM pc_on ORDER BY end_ts DESC LIMIT 1").fetchone()
            if last and last["end_ts"] + tolerance >= start and start >= last["start_ts"]:
                if end > last["end_ts"]:
                    self._conn.execute("UPDATE pc_on SET end_ts=? WHERE id=?", (end, last["id"]))
                return
            if last and start < last["end_ts"]:
                start = last["end_ts"]
                if end <= start:
                    return
            self._conn.execute("INSERT INTO pc_on(start_ts,end_ts) VALUES(?,?)", (start, end))

    def add_activity(self, source: str, state: str, app: str | None, start: int, end: int,
                     tolerance: int = 2) -> None:
        """Aynı kaynaktaki bitişik ve özdeş aralığı uzatır; çakışmayı kırpar."""
        if end <= start:
            return
        with self._lock:
            last = self._conn.execute(
                "SELECT id,start_ts,end_ts,state,app FROM activity_intervals WHERE source=? "
                "ORDER BY end_ts DESC LIMIT 1", (source,)).fetchone()
            if last:
                if start < last["end_ts"]:
                    start = last["end_ts"]
                    if end <= start:
                        return
                if (last["state"] == state and last["app"] == app
                        and start <= last["end_ts"] + tolerance):
                    self._conn.execute("UPDATE activity_intervals SET end_ts=? WHERE id=?", (end, last["id"]))
                    return
            self._conn.execute(
                "INSERT INTO activity_intervals(start_ts,end_ts,source,state,app) VALUES(?,?,?,?,?)",
                (start, end, source, state, app))

    def replace_activity_range(self, source: str, start: int, end: int,
                               rows: Iterable[tuple[int, int, str, str | None]]) -> None:
        """Kaynağın [start,end) aralığındaki kayıtlarını değiştirir (tekrar çağrılması güvenlidir)."""
        with self._lock:
            self._conn.execute("BEGIN")
            try:
                self._conn.execute(
                    "DELETE FROM activity_intervals WHERE source=? AND start_ts>=? AND end_ts<=?",
                    (source, start, end))
                # Sınırı aşan kayıtları kırp (silmeden).
                self._conn.execute(
                    "UPDATE activity_intervals SET end_ts=? WHERE source=? AND start_ts<? AND end_ts>?",
                    (start, source, start, start))
                self._conn.execute(
                    "UPDATE activity_intervals SET start_ts=? WHERE source=? AND start_ts<? AND end_ts>?",
                    (end, source, end, end))
                self._conn.executemany(
                    "INSERT INTO activity_intervals(start_ts,end_ts,source,state,app) VALUES(?,?,?,?,?)",
                    [(int(s), int(e), source, st, app) for s, e, st, app in rows if int(e) > int(s)])
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

    def activity_rows(self, start: int, end: int) -> list[tuple[int, int, str, str, str | None]]:
        rows = self._all(
            "SELECT start_ts,end_ts,source,state,app FROM activity_intervals "
            "WHERE end_ts>? AND start_ts<? ORDER BY start_ts", (start, end))
        return [(r["start_ts"], r["end_ts"], r["source"], r["state"], r["app"]) for r in rows]

    def pc_on_rows(self, start: int, end: int) -> list[tuple[int, int]]:
        rows = self._all("SELECT start_ts,end_ts FROM pc_on WHERE end_ts>? AND start_ts<? ORDER BY start_ts",
                         (start, end))
        return [(r["start_ts"], r["end_ts"]) for r in rows]

    def last_activity_end(self, source: str) -> int | None:
        row = self._one("SELECT MAX(end_ts) AS m FROM activity_intervals WHERE source=?", (source,))
        return row["m"] if row and row["m"] is not None else None

    def add_source_event(self, ts: int, kind: str, from_source: str | None, to_source: str | None,
                         detail: str = "") -> None:
        self._exec("INSERT INTO source_events(ts,kind,from_source,to_source,detail) VALUES(?,?,?,?,?)",
                   (ts, kind, from_source, to_source, detail[:120]))

    def source_events(self, start: int, end: int) -> list[dict]:
        rows = self._all("SELECT ts,kind,from_source,to_source,detail FROM source_events "
                         "WHERE ts>=? AND ts<? ORDER BY ts", (start, end))
        return [dict(r) for r in rows]

    # -- günlük özet ------------------------------------------------------------
    def put_summary(self, day: str, uptime: int, active: int, idle: int, unknown: int, version: int, ts: int) -> None:
        self._exec(
            "INSERT INTO daily_summaries(day,uptime_s,active_s,idle_s,unknown_s,version,computed_ts) "
            "VALUES(?,?,?,?,?,?,?) ON CONFLICT(day) DO UPDATE SET uptime_s=excluded.uptime_s, "
            "active_s=excluded.active_s, idle_s=excluded.idle_s, unknown_s=excluded.unknown_s, "
            "version=excluded.version, computed_ts=excluded.computed_ts",
            (day, uptime, active, idle, unknown, version, ts))

    def summaries(self, first_day: str, last_day: str) -> list[dict]:
        return [dict(r) for r in self._all(
            "SELECT * FROM daily_summaries WHERE day>=? AND day<=? ORDER BY day", (first_day, last_day))]

    # -- odak ---------------------------------------------------------------------
    def focus_start(self, kind: str, planned_s: int, start_ts: int, purpose: str = "", start_delay_s: int | None = None) -> int:
        clean = " ".join(str(purpose).split())[:140]
        delay = None if start_delay_s is None else max(0, int(start_delay_s))
        cur = self._exec("INSERT INTO focus_sessions(kind,start_ts,planned_s,status,purpose,start_delay_s) VALUES(?,?,?, 'running',?,?)",
                         (kind, start_ts, planned_s, clean, delay))
        return int(cur.lastrowid)

    def focus_set_purpose(self, session_id: int, purpose: str) -> None:
        """Süren oturumun tek odağını (amacını) değiştirir (yakala kutusu, T11.3). Boş metin amacı siler."""
        clean = " ".join(str(purpose or "").split())[:80]
        self._exec("UPDATE focus_sessions SET purpose=? WHERE id=?", (clean, session_id))

    def focus_distraction(self, session_id: int, elapsed_s: int) -> int:
        """"Dağıldım" beyanı: sayacı artırır, yeni sayıyı döndürür; ilk beyanın anı (bloğun başından sn) yalnızca bir kez yazılır."""
        self._exec("UPDATE focus_sessions SET distract_count=distract_count+1, "
                   "first_distract_s=COALESCE(first_distract_s, ?) WHERE id=?", (max(0, int(elapsed_s)), int(session_id)))
        row = self._one("SELECT distract_count FROM focus_sessions WHERE id=?", (int(session_id),))
        return int(row["distract_count"]) if row else 0

    def latest_reflection(self, since_ts: int) -> dict | None:
        """Son odak kapanış notu (`since_ts`'ten yeni): {id, text, ts}. Not metni günlüğe/dışa aktarmaya girmez."""
        row = self._one("SELECT id, reflection, COALESCE(end_ts, start_ts) AS ts FROM focus_sessions "
                        "WHERE kind='focus' AND reflection IS NOT NULL AND reflection<>'' AND COALESCE(end_ts, start_ts)>=? "
                        "ORDER BY id DESC LIMIT 1", (int(since_ts),))
        return {"id": int(row["id"]), "text": row["reflection"], "ts": int(row["ts"])} if row else None

    def focus_set_reflection(self, session_id: int, reflection: str) -> None:
        clean = " ".join(str(reflection).split())[:140]
        self._exec("UPDATE focus_sessions SET reflection=? WHERE id=? AND kind='focus'",
                   (clean or None, int(session_id)))

    def focus_end(self, session_id: int, end_ts: int, status: str) -> None:
        self._exec(
            "UPDATE focus_sessions SET end_ts=?, actual_s=MAX(0, ?-start_ts), status=? WHERE id=?",
            (end_ts, end_ts, status, session_id))

    def focus_running(self) -> dict | None:
        row = self._one("SELECT * FROM focus_sessions WHERE status='running' ORDER BY id DESC LIMIT 1")
        return dict(row) if row else None

    def focus_rows(self, start: int, end: int) -> list[dict]:
        return [dict(r) for r in self._all(
            "SELECT * FROM focus_sessions WHERE start_ts>=? AND start_ts<? ORDER BY start_ts", (start, end))]

    # -- günlük küçük yoklama ----------------------------------------------------
    def daily_checkin(self, day: str) -> dict:
        row = self._one("SELECT day,wake_quality,morning_done,evening_done,phone_min,plan_focus_min,energy,updated_ts FROM daily_checkins WHERE day=?",
                        (day,))
        if row:
            return dict(row)
        return {"day": day, "wake_quality": None, "morning_done": 0, "evening_done": 0, "phone_min": None, "plan_focus_min": None, "energy": None, "updated_ts": 0}

    def daily_checkin_update(self, day: str, ts: int, *, wake_quality=None,
                             morning_done=None, evening_done=None, phone_min=None, plan_focus_min=None, energy=None) -> dict:
        current = self.daily_checkin(day)
        if wake_quality is not None:
            if isinstance(wake_quality, bool) or not isinstance(wake_quality, int) or not 1 <= wake_quality <= 3:
                raise ValueError("Uyanma değerlendirmesi 1-3 arasında olmalı.")
            current["wake_quality"] = wake_quality
        if morning_done is not None:
            current["morning_done"] = int(bool(morning_done))
        if evening_done is not None:
            current["evening_done"] = int(bool(evening_done))
        if phone_min is not None:
            if isinstance(phone_min, bool) or not isinstance(phone_min, int) or not 0 <= phone_min <= 1440:
                raise ValueError("Telefon süresi 0-1440 dakika olmalı.")
            current["phone_min"] = phone_min if phone_min > 0 else None       # 0 = girilmedi
        if plan_focus_min is not None:
            if isinstance(plan_focus_min, bool) or not isinstance(plan_focus_min, int) or not 0 <= plan_focus_min <= 1440:
                raise ValueError("Odak planı 0-1440 dakika olmalı.")
            current["plan_focus_min"] = plan_focus_min if plan_focus_min > 0 else None       # 0 = plan yok
        if energy is not None:
            if isinstance(energy, bool) or not isinstance(energy, int) or not 0 <= energy <= 5:
                raise ValueError("Enerji 1-5 arasında olmalı.")
            current["energy"] = energy if energy > 0 else None             # 0 = işareti kaldır
        current["updated_ts"] = int(ts)
        self._exec("""INSERT INTO daily_checkins(day,wake_quality,morning_done,evening_done,phone_min,plan_focus_min,energy,updated_ts)
                     VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(day) DO UPDATE SET
                     wake_quality=excluded.wake_quality,morning_done=excluded.morning_done,
                     evening_done=excluded.evening_done,phone_min=excluded.phone_min,
                     plan_focus_min=excluded.plan_focus_min,energy=excluded.energy,updated_ts=excluded.updated_ts""",
                   (day, current["wake_quality"], current["morning_done"], current["evening_done"],
                    current.get("phone_min"), current.get("plan_focus_min"), current.get("energy"), current["updated_ts"]))
        return current

    def daily_checkins(self, start_day: str, end_day: str) -> list[dict]:
        return [dict(r) for r in self._all(
            "SELECT day,wake_quality,morning_done,evening_done,phone_min,plan_focus_min,energy,updated_ts FROM daily_checkins WHERE day>=? AND day<=? ORDER BY day",
            (start_day, end_day))]

    # -- görevler ----------------------------------------------------------------
    def task_add(self, text: str, ts: int, floor: str | None = None, plan_day: str | None = None) -> int:
        clean = " ".join(str(text).split())[:140]
        if not clean:
            raise ValueError("Görev boş olamaz.")
        floor_clean = " ".join(str(floor or "").split())[:FLOOR_TEXT_MAX] or None
        day = None
        if plan_day:
            try:
                day = dt.date.fromisoformat(str(plan_day)).isoformat()
            except ValueError as exc:
                raise ValueError("Plan tarihi geçersiz.") from exc
        return int(self._exec("INSERT INTO tasks(text,created_ts,floor_text,plan_day) VALUES(?,?,?,?)", (clean, ts, floor_clean, day)).lastrowid)

    def task_set_plan_day(self, task_id: int, plan_day: str | None) -> None:
        """İşi bir tarihe ata (T10.2); boş = tarihsiz. Tarihi gelene kadar iş bugünün yerlerini ve açık işleri doldurmaz."""
        day = dt.date.fromisoformat(str(plan_day)).isoformat() if plan_day else None
        self._exec("UPDATE tasks SET plan_day=? WHERE id=?", (day, task_id))

    def task_set_floor(self, task_id: int, floor: str | None) -> None:
        """İşin "en kötü günde yapılacak minimum" hâli (T8.1). Boş metin taban hedefi kaldırır."""
        clean = " ".join(str(floor or "").split())[:FLOOR_TEXT_MAX] or None
        self._exec("UPDATE tasks SET floor_text=? WHERE id=?", (clean, task_id))

    def tasks_done_between(self, lo: int, hi: int) -> int:
        return int(self._all("SELECT COUNT(*) AS n FROM tasks WHERE done_ts>=? AND done_ts<?", (lo, hi))[0]["n"])

    def has_history_before(self, ts: int) -> bool:
        """`ts`'den önce Pera'da bir iş ya da odak oturumu var mı (yeni kullanıcıya \"dün aksadı\" denmesin)."""
        n = int(self._all("SELECT (SELECT COUNT(*) FROM tasks WHERE created_ts<?) + (SELECT COUNT(*) FROM focus_sessions WHERE start_ts<?) AS n",
                          (ts, ts))[0]["n"])
        return n > 0

    def task_list(self, include_done_since: int = 0, today: str | None = None) -> list[dict]:
        """Açık işler + `include_done_since`'den sonra tamamlananlar. `today` verilirse tarihi gelmemiş (ileri tarihli) işler dışarıda kalır."""
        rows = [dict(r) for r in self._all(
            "SELECT id,text,floor_text,plan_day,created_ts,done_ts FROM tasks WHERE done_ts IS NULL OR done_ts>=? "
            "ORDER BY (done_ts IS NOT NULL), created_ts", (include_done_since,))]
        if today:
            rows = [t for t in rows if not t.get("plan_day") or t["plan_day"] <= today]
        return rows

    def task_upcoming(self, today: str, days: int = 7) -> list[dict]:
        """Önümüzdeki `days` gün için tarih atanmış açık işler (bugün hariç), tarihe göre."""
        last = (dt.date.fromisoformat(today) + dt.timedelta(days=days)).isoformat()
        return [dict(r) for r in self._all(
            "SELECT id,text,floor_text,plan_day,created_ts,done_ts FROM tasks WHERE done_ts IS NULL AND plan_day>? AND plan_day<=? "
            "ORDER BY plan_day, created_ts", (today, last))]

    def task_set_done(self, task_id: int, done: bool, ts: int) -> None:
        self._exec("UPDATE tasks SET done_ts=? WHERE id=?", (ts if done else None, task_id))

    def task_delete(self, task_id: int) -> None:
        self._exec("DELETE FROM tasks WHERE id=?", (task_id,))

    # -- sınav / teslim geri sayımı (şema 9) ------------------------------------------------
    def deadline_add(self, name: str, due_day: str, target_min: int, ts: int) -> int:
        clean = " ".join(str(name).split())[:DEADLINE_NAME_MAX]
        if not clean:
            raise ValueError("Ad boş olamaz.")
        try:
            due = dt.date.fromisoformat(str(due_day))
        except ValueError as exc:
            raise ValueError("Tarih geçersiz.") from exc
        if isinstance(target_min, bool) or not isinstance(target_min, int) or not 0 <= target_min <= 99999:
            raise ValueError("Hedef süre geçersiz.")
        with self._lock:
            if int(self._all("SELECT COUNT(*) AS n FROM deadlines WHERE archived_ts IS NULL")[0]["n"]) >= DEADLINES_MAX:
                raise ValueError(f"En çok {DEADLINES_MAX} sınav/teslim tutulur. Önce birini sil.")
            return int(self._exec("INSERT INTO deadlines(name,due_day,target_min,created_ts) VALUES(?,?,?,?)",
                                  (clean, due.isoformat(), target_min, ts)).lastrowid)

    def deadline_list(self, archived: bool = False) -> list[dict]:
        cond = "archived_ts IS NOT NULL" if archived else "archived_ts IS NULL"
        return [dict(r) for r in self._all(
            f"SELECT id,name,due_day,target_min,created_ts,archived_ts FROM deadlines WHERE {cond} ORDER BY due_day, id")]

    def deadline_delete(self, deadline_id: int) -> None:
        self._exec("DELETE FROM deadlines WHERE id=?", (deadline_id,))

    def deadline_archive_past(self, today_iso: str, ts: int) -> int:
        """Tarihi bugünden önce olanları arşive taşır; arşivde en yeni `DEADLINE_ARCHIVE_KEEP` kayıt kalır. Taşınan sayı döner."""
        with self._lock:
            n = self._exec("UPDATE deadlines SET archived_ts=? WHERE archived_ts IS NULL AND due_day<?", (ts, today_iso)).rowcount
            self._exec("DELETE FROM deadlines WHERE archived_ts IS NOT NULL AND id NOT IN "
                       "(SELECT id FROM deadlines WHERE archived_ts IS NOT NULL ORDER BY due_day DESC, id DESC LIMIT ?)",
                       (DEADLINE_ARCHIVE_KEEP,))
            return int(n or 0)

    # -- kendi sabit saatlerin (şema 10) ----------------------------------------------------------
    def anchor_add(self, label: str, start: str, end: str, days: str, ts: int) -> int:
        from .anchors import MAX_ANCHORS, clean_days, validate
        clean, s, e = validate(label, start, end)
        with self._lock:
            if int(self._all("SELECT COUNT(*) AS n FROM anchors")[0]["n"]) >= MAX_ANCHORS:
                raise ValueError(f"En çok {MAX_ANCHORS} sabit saat tutulur. Önce birini sil.")
            return int(self._exec("INSERT INTO anchors(label,start_hhmm,end_hhmm,days,created_ts) VALUES(?,?,?,?,?)",
                                  (clean, s, e, clean_days(days), ts)).lastrowid)

    def anchor_list(self) -> list[dict]:
        return [{"id": r["id"], "label": r["label"], "start": r["start_hhmm"], "end": r["end_hhmm"], "days": r["days"]}
                for r in self._all("SELECT id,label,start_hhmm,end_hhmm,days FROM anchors ORDER BY start_hhmm, id")]

    def anchor_delete(self, anchor_id: int) -> None:
        self._exec("DELETE FROM anchors WHERE id=?", (anchor_id,))

    # -- aklıma takılanlar (şema 7) ----------------------------------------------------
    def parked_add(self, text: str, ts: int) -> int:
        """Odakta dağıtan şeyi not eder (≤90 karakter). Doluysa `ParkedFull` fırlatır; kayıt silinmez."""
        clean = " ".join(str(text).split())[:PARKED_TEXT_MAX]
        if not clean:
            raise ValueError("Not boş olamaz.")
        with self._lock:
            if self.parked_count() >= PARKED_MAX:
                raise ParkedFull(f"Aklıma takılanlar dolu ({PARKED_MAX}). Önce birkaçını sil ya da göreve çevir.")
            return int(self._exec("INSERT INTO parked(text,created_ts) VALUES(?,?)", (clean, ts)).lastrowid)

    def parked_count(self) -> int:
        return int(self._all("SELECT COUNT(*) AS n FROM parked")[0]["n"])

    def parked_list(self, limit: int | None = None) -> list[dict]:
        """Eskiden yeniye (ilk eklenen önce)."""
        sql = "SELECT id,text,created_ts FROM parked ORDER BY created_ts, id"
        if limit is not None:
            return [dict(r) for r in self._all(sql + " LIMIT ?", (int(limit),))]
        return [dict(r) for r in self._all(sql)]

    def parked_delete(self, parked_id: int) -> None:
        self._exec("DELETE FROM parked WHERE id=?", (parked_id,))

    def parked_to_task(self, parked_id: int, ts: int) -> int | None:
        """"Göreve çevir": notu `tasks`'a ekler ve kaydı siler (tek işlemde). Not yoksa None."""
        with self._lock:
            rows = self._all("SELECT text FROM parked WHERE id=?", (parked_id,))
            if not rows:
                return None
            task_id = self.task_add(rows[0]["text"], ts)
            self.parked_delete(parked_id)
            return task_id

    # -- hatırlatma geçmişi / susturma ---------------------------------------------
    def log_reminder(self, ts: int, kind: str, action: str = "") -> None:
        self._exec("INSERT INTO reminder_history(ts,kind,action) VALUES(?,?,?)", (ts, kind[:40], action[:40]))

    def reminder_rows(self, start: int, end: int) -> list[dict]:
        return [dict(r) for r in self._all(
            "SELECT ts,kind,action FROM reminder_history WHERE ts>=? AND ts<? ORDER BY ts", (start, end))]

    def reminder_count(self, start: int, end: int, kinds: tuple[str, ...]) -> int:
        if not kinds:
            return 0
        marks = ",".join("?" for _ in kinds)
        row = self._one(f"SELECT COUNT(*) AS n FROM reminder_history WHERE ts>=? AND ts<? AND action='shown' AND kind IN ({marks})",
                        (start, end, *kinds))
        return int(row["n"] if row else 0)

    def snooze_add(self, start_ts: int, until_ts: int, kind: str, reason: str) -> int:
        return int(self._exec(
            "INSERT INTO snooze_records(start_ts,until_ts,kind,reason) VALUES(?,?,?,?)",
            (start_ts, until_ts, kind, reason[:400])).lastrowid)

    def snooze_active(self, now_ts: int) -> dict | None:
        row = self._one(
            "SELECT * FROM snooze_records WHERE ended_ts IS NULL AND start_ts<=? AND until_ts>? "
            "ORDER BY until_ts DESC LIMIT 1", (now_ts, now_ts))
        return dict(row) if row else None

    def snooze_end(self, snooze_id: int, ts: int) -> None:
        self._exec("UPDATE snooze_records SET ended_ts=? WHERE id=? AND ended_ts IS NULL", (ts, snooze_id))

    def snooze_list(self, limit: int = 50) -> list[dict]:
        return [dict(r) for r in self._all("SELECT * FROM snooze_records ORDER BY id DESC LIMIT ?", (limit,))]

    def snooze_delete(self, snooze_id: int) -> None:
        self._exec("DELETE FROM snooze_records WHERE id=?", (snooze_id,))

    def snooze_clear(self) -> None:
        self._exec("DELETE FROM snooze_records")

    # -- bildirim gelen kutusu (okunmuş / okunmamış) ----------------------------------------
    def notif_add(self, ts: int, kind: str, title: str, body: str) -> int:
        cur = self._exec("INSERT INTO notifications(ts,kind,title,body) VALUES(?,?,?,?)",
                         (ts, kind[:40], title[:120], body[:400]))
        self._exec("DELETE FROM notifications WHERE id NOT IN (SELECT id FROM notifications ORDER BY id DESC LIMIT 300)")
        return int(cur.lastrowid)

    def notif_list(self, limit: int = 100) -> list[dict]:
        return [dict(r) for r in self._all("SELECT * FROM notifications ORDER BY id DESC LIMIT ?", (limit,))]

    def notif_unread_count(self) -> int:
        row = self._one("SELECT COUNT(*) AS n FROM notifications WHERE read_ts IS NULL")
        return int(row["n"] if row else 0)

    def notif_mark_read(self, ids: list[int] | None, ts: int) -> None:
        if ids is None:
            self._exec("UPDATE notifications SET read_ts=? WHERE read_ts IS NULL", (ts,))
            return
        for nid in ids:
            self._exec("UPDATE notifications SET read_ts=? WHERE id=? AND read_ts IS NULL", (ts, int(nid)))

    def notif_clear(self) -> None:
        self._exec("DELETE FROM notifications")

    # -- gece durumu -----------------------------------------------------------------
    def night_get(self, anchor: str) -> dict:
        row = self._one("SELECT data FROM night_state WHERE anchor=?", (anchor,))
        if not row:
            return {}
        try:
            data = json.loads(row["data"])
            return data if isinstance(data, dict) else {}
        except ValueError:
            return {}

    def night_set(self, anchor: str, data: dict) -> None:
        self._exec("INSERT INTO night_state(anchor,data) VALUES(?,?) ON CONFLICT(anchor) DO UPDATE SET data=excluded.data",
                   (anchor, json.dumps(data)))

    # -- bakım / silme ----------------------------------------------------------------------
    def purge_older_than(self, cutoff_ts: int) -> None:
        """Saklama süresi dolan kullanım kayıtlarını siler (görev ve ayarlara dokunmaz)."""
        with self._lock:
            self._conn.execute("BEGIN")
            try:
                self._conn.execute("DELETE FROM activity_intervals WHERE end_ts<?", (cutoff_ts,))
                self._conn.execute("DELETE FROM pc_on WHERE end_ts<?", (cutoff_ts,))
                self._conn.execute("DELETE FROM source_events WHERE ts<?", (cutoff_ts,))
                self._conn.execute("DELETE FROM reminder_history WHERE ts<?", (cutoff_ts,))
                self._conn.execute("DELETE FROM notifications WHERE ts<?", (cutoff_ts,))
                self._conn.execute("DELETE FROM focus_sessions WHERE start_ts<? AND status<>'running'", (cutoff_ts,))
                self._conn.execute("DELETE FROM daily_summaries WHERE computed_ts<?", (cutoff_ts,))
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

    def delete_usage(self, start_ts: int | None = None, end_ts: int | None = None) -> None:
        """Seçili aralıktaki (ya da tüm) kullanım geçmişini siler."""
        lo = 0 if start_ts is None else int(start_ts)
        hi = 2 ** 62 if end_ts is None else int(end_ts)
        with self._lock:
            self._conn.execute("BEGIN")
            try:
                self._conn.execute("DELETE FROM activity_intervals WHERE start_ts>=? AND start_ts<?", (lo, hi))
                self._conn.execute("DELETE FROM pc_on WHERE start_ts>=? AND start_ts<?", (lo, hi))
                self._conn.execute("DELETE FROM source_events WHERE ts>=? AND ts<?", (lo, hi))
                self._conn.execute("DELETE FROM daily_summaries")  # önbellek; kalan veriden yeniden hesaplanır
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

    def wipe_everything(self) -> None:
        """Yerel verinin tamamını (ayar dosyası hariç) siler."""
        with self._lock:
            self._conn.execute("BEGIN")
            try:
                for table in ("source_events", "activity_intervals", "pc_on", "daily_summaries",
                              "focus_sessions", "reminder_history", "snooze_records", "tasks", "night_state",
                              "daily_checkins", "notifications", "parked", "deadlines", "anchors", "meta"):
                    self._conn.execute(f"DELETE FROM {table}")  # tablo adları sabit listeden
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise
        try:
            self._conn.execute("VACUUM")
        except sqlite3.Error:
            pass


class _Tx:
    def __init__(self, store: Store):
        self.store = store

    def __enter__(self):
        self.store._lock.acquire()
        self.store._conn.execute("BEGIN")
        return self.store

    def __exit__(self, exc_type, exc, tb):
        try:
            self.store._conn.execute("ROLLBACK" if exc_type else "COMMIT")
        finally:
            self.store._lock.release()
        return False
