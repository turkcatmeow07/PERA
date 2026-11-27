"""Sınırlı ve temkinli günlük kaydı.

Kullanıcı gerekçeleri, görev metinleri, pencere başlıkları, adresler ve ham
etkinlik olayları günlüğe yazılmaz. Çağıran kod bunları zaten geçirmemelidir;
biçimlendirici ek olarak satırları kısaltır ve tek satıra indirir.
"""
from __future__ import annotations

import logging
import logging.handlers

from .paths import log_dir

_MAX_LINE = 400


class _OneLineFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        text = super().format(record)
        text = text.replace("\r", " ").replace("\n", " | ")
        return text[:_MAX_LINE * 3]

    def formatMessage(self, record: logging.LogRecord) -> str:  # noqa: N802
        message = super().formatMessage(record)
        return message[:_MAX_LINE]


def setup_logging(debug: bool = False) -> logging.Logger:
    logger = logging.getLogger("pera")
    if logger.handlers:
        return logger
    logger.setLevel(logging.DEBUG if debug else logging.INFO)
    try:
        handler = logging.handlers.RotatingFileHandler(
            log_dir() / "pera.log", maxBytes=256 * 1024, backupCount=2, encoding="utf-8")
        handler.setFormatter(_OneLineFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        logger.addHandler(handler)
    except OSError:
        logger.addHandler(logging.NullHandler())
    logger.propagate = False
    return logger


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(f"pera.{name}")
