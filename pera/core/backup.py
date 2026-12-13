"""Yedekleme (T13.1, K-06): tüm Pera verisini tek dosyaya al, bir sonraki açılışta geri yükle.

Yedek bir zip'tir: `manifest.json`, `pera.db` (tutarlı kopya), `settings.json`.
Geri yükleme bir kaçış yolu olmasın diye hak ve korunan durum **sıfırlanmaz**:
- korunan ayarlar (`integrity.PROTECTED`) şimdiki değerinde kalır,
- deneme kaydı, haftalık hak, ek süre, izinsiz kapatma kayıtları, susturma geçmişi ve gece durumu
  şimdiki veritabanından yeni veritabanına taşınır.
Geri yükleme canlı veritabanına dokunmaz: dosya `restore_pending.zip` olarak bırakılır ve Pera
bir sonraki açılışta, veritabanını açmadan önce uygular.
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import tempfile
import zipfile
from pathlib import Path

from . import integrity

FORMAT = "pera-backup"
FORMAT_VERSION = 1
MANIFEST, DB_NAME, SETTINGS_NAME = "manifest.json", "pera.db", "settings.json"
PENDING_NAME = "restore_pending.zip"
MAX_DB_BYTES = 512 * 1024 * 1024
MAX_SETTINGS_BYTES = 2 * 1024 * 1024
# Şimdiki veritabanından korunan `meta` anahtarları (tam ad ya da önek).
KEEP_META_EXACT = ("trial", "kills", integrity.SNAPSHOT_KEY, "alive_ts", "clean_exit", "guard_exe")
KEEP_META_PREFIX = ("pass:", "grace:")
KEEP_TABLES = ("snooze_records", "night_state")


class BackupError(ValueError):
    """Kullanıcıya gösterilebilir Türkçe mesaj taşır."""


def create_backup(data_dir: Path, dest: Path, now_ts: int, app_version: str, schema_version: int) -> Path:
    """Veritabanının tutarlı kopyasını (SQLite yedekleme API'si) ve ayarları dest zip'ine yazar."""
    data_dir, dest = Path(data_dir), Path(dest)
    if dest.is_symlink():
        raise BackupError("Hedef bir sembolik bağ; başka bir dosya seç.")
    db_path = data_dir / DB_NAME
    if not db_path.is_file():
        raise BackupError("Yedeklenecek veritabanı bulunamadı.")
    with tempfile.TemporaryDirectory(prefix="pera-backup-") as tmp:
        copy = Path(tmp) / DB_NAME
        src = sqlite3.connect(str(db_path), timeout=5)
        dst = sqlite3.connect(str(copy))
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        manifest = {"format": FORMAT, "format_version": FORMAT_VERSION, "app_version": app_version,
                    "schema_version": int(schema_version), "created_ts": int(now_ts)}
        fd, tmp_zip = tempfile.mkstemp(prefix=".pera-yedek-", suffix=".tmp", dir=str(dest.parent))
        os.close(fd)
        try:
            with zipfile.ZipFile(tmp_zip, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.writestr(MANIFEST, json.dumps(manifest, indent=2))
                zf.write(copy, DB_NAME)
                settings_path = data_dir / SETTINGS_NAME
                if settings_path.is_file():
                    zf.write(settings_path, SETTINGS_NAME)
            os.replace(tmp_zip, dest)
        except BaseException:
            try:
                os.unlink(tmp_zip)
            except OSError:
                pass
            raise
    return dest


def read_manifest(path: Path, current_schema: int) -> dict:
    """Zip'i doğrular; geçerliyse manifesti döndürür, değilse BackupError."""
    try:
        with zipfile.ZipFile(path) as zf:
            names = set(zf.namelist())
            if MANIFEST not in names or DB_NAME not in names:
                raise BackupError("Bu dosya bir Pera yedeği değil.")
            try:
                manifest = json.loads(zf.read(MANIFEST).decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                raise BackupError("Yedeğin bilgi dosyası okunamadı.")
            if zf.getinfo(DB_NAME).file_size > MAX_DB_BYTES:
                raise BackupError("Yedek beklenenden çok büyük.")
            if SETTINGS_NAME in names and zf.getinfo(SETTINGS_NAME).file_size > MAX_SETTINGS_BYTES:
                raise BackupError("Yedekteki ayar dosyası beklenenden çok büyük.")
    except zipfile.BadZipFile:
        raise BackupError("Bu dosya bir Pera yedeği değil.")
    except OSError:
        raise BackupError("Yedek dosyası okunamadı.")
    if not isinstance(manifest, dict) or manifest.get("format") != FORMAT:
        raise BackupError("Bu dosya bir Pera yedeği değil.")
    try:
        schema = int(manifest.get("schema_version"))
    except (TypeError, ValueError):
        raise BackupError("Yedeğin sürüm bilgisi okunamadı.")
    if schema > current_schema:
        raise BackupError("Bu yedek Pera'nın daha yeni bir sürümünden; önce Pera'yı güncelle.")
    return manifest


def stage_restore(src: Path, data_dir: Path, current_schema: int) -> dict:
    """Doğrular ve geri yüklemeyi bir sonraki açılışa bırakır. Canlı veriye dokunmaz."""
    manifest = read_manifest(src, current_schema)
    data_dir = Path(data_dir)
    pending = data_dir / PENDING_NAME
    tmp = data_dir / (PENDING_NAME + ".tmp")
    shutil.copyfile(src, tmp)
    os.replace(tmp, pending)
    return manifest


def pending_exists(data_dir: Path) -> bool:
    return (Path(data_dir) / PENDING_NAME).is_file()


def cancel_pending(data_dir: Path) -> None:
    try:
        (Path(data_dir) / PENDING_NAME).unlink()
    except OSError:
        pass


def _merge_kept_state(old_db: Path, new_db: Path) -> None:
    """Şimdiki (eski) veritabanındaki hak/korunan durumu yeni veritabanına yazar."""
    old = sqlite3.connect(str(old_db))
    new = sqlite3.connect(str(new_db))
    try:
        old.row_factory = sqlite3.Row
        new.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
        for row in old.execute("SELECT key, value FROM meta"):
            key = row["key"]
            if key in KEEP_META_EXACT or key.startswith(KEEP_META_PREFIX):
                new.execute("INSERT OR REPLACE INTO meta(key, value) VALUES(?, ?)", (key, row["value"]))
        for table in KEEP_TABLES:
            has_old = old.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
            has_new = new.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
            if not has_old or not has_new:
                continue
            cols_old = [r[1] for r in old.execute(f"PRAGMA table_info({table})")]
            cols_new = [r[1] for r in new.execute(f"PRAGMA table_info({table})")]
            cols = [c for c in cols_new if c in cols_old]
            if not cols:
                continue
            new.execute(f"DELETE FROM {table}")
            rows = old.execute(f"SELECT {', '.join(cols)} FROM {table}").fetchall()
            marks = ", ".join("?" for _ in cols)
            new.executemany(f"INSERT INTO {table}({', '.join(cols)}) VALUES({marks})", [tuple(r) for r in rows])
        new.commit()
    finally:
        old.close()
        new.close()


def _merge_settings(current_path: Path, backup_json: bytes) -> bytes:
    """Yedekteki ayarları alır, korunan ayarları şimdiki değerinde bırakır."""
    try:
        data = json.loads(backup_json.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise BackupError("Yedekteki ayar dosyası okunamadı.")
    if not isinstance(data, dict):
        raise BackupError("Yedekteki ayar dosyası okunamadı.")
    try:
        current = json.loads(Path(current_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        current = None
    if isinstance(current, dict):
        for section, key in integrity.PROTECTED:
            cur_sec = current.get(section)
            if isinstance(cur_sec, dict) and key in cur_sec:
                sec = data.get(section)
                if not isinstance(sec, dict):
                    sec = {}
                    data[section] = sec
                sec[key] = cur_sec[key]
    return json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")


def apply_pending(data_dir: Path, current_schema: int) -> list[str]:
    """Açılışta, Store açılmadan önce çağrılır. Bekleyen geri yükleme varsa uygular; kullanıcıya not döndürür.

    Güvenlik: eski veritabanı `pera.db.once-<n>` olarak saklanır; hata olursa hiçbir şey değişmez.
    """
    data_dir = Path(data_dir)
    pending = data_dir / PENDING_NAME
    if not pending.is_file():
        return []
    try:
        read_manifest(pending, current_schema)
    except BackupError as exc:
        cancel_pending(data_dir)
        return [f"Geri yükleme yapılamadı: {exc}"]
    live_db, live_settings = data_dir / DB_NAME, data_dir / SETTINGS_NAME
    try:
        with tempfile.TemporaryDirectory(prefix="pera-restore-", dir=str(data_dir)) as tmp:
            tmp = Path(tmp)
            with zipfile.ZipFile(pending) as zf:
                new_db = tmp / DB_NAME
                with zf.open(DB_NAME) as src, open(new_db, "wb") as out:
                    shutil.copyfileobj(src, out)
                settings_bytes = zf.read(SETTINGS_NAME) if SETTINGS_NAME in zf.namelist() else None
            if live_db.is_file():
                _merge_kept_state(live_db, new_db)
            merged_settings = _merge_settings(live_settings, settings_bytes) if settings_bytes is not None else None
            # Her şey hazır: şimdi değiştir. Eski veritabanı yan dosyaya alınır.
            if live_db.is_file():
                n = 1
                while (data_dir / f"{DB_NAME}.once-{n}").exists():
                    n += 1
                os.replace(live_db, data_dir / f"{DB_NAME}.once-{n}")
            for suffix in ("-wal", "-shm"):
                try:
                    (data_dir / (DB_NAME + suffix)).unlink()
                except OSError:
                    pass
            os.replace(new_db, live_db)
            if merged_settings is not None:
                live_settings.write_bytes(merged_settings)
    except (OSError, sqlite3.Error, zipfile.BadZipFile, BackupError) as exc:
        cancel_pending(data_dir)
        return [f"Geri yükleme yapılamadı ({type(exc).__name__}); mevcut verilerin korundu."]
    cancel_pending(data_dir)
    return ["Yedek geri yüklendi. Uyku kuralların, haftalık hakkın ve deneme kaydın olduğu gibi kaldı."]
