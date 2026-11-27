"""Dosya yolları. Tüm kullanıcı verisi yalnızca yerel klasörde tutulur."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from .brand import DATA_DIR_NAME, LEGACY_DATA_DIR_NAME


def _appdata_root() -> Path:
    base = os.environ.get("APPDATA")
    if base:
        return Path(base)
    xdg = os.environ.get("XDG_DATA_HOME")
    return Path(xdg) if xdg else Path.home() / ".local" / "share"


def data_dir() -> Path:
    override = os.environ.get("PERA_DATA_DIR")
    path = Path(override) if override else _appdata_root() / DATA_DIR_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def legacy_dir() -> Path:
    return _appdata_root() / LEGACY_DATA_DIR_NAME


def log_dir() -> Path:
    path = data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def resource_path(relative: str) -> Path:
    """Kaynak ve PyInstaller paketinde aynı şekilde çalışır."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / relative
