"""
Logging configuration for University Wi-Fi Connectivity Manager.
Enforces strict privacy: zero credentials, no sensitive query params, no packet bodies.
"""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
import re
from typing import Callable, List, Optional
from urllib.parse import urlparse

from .config import get_log_dir

LOG_FILE = get_log_dir() / "diagnostic.log"

# Callback type for UI log forwarding
LogCallback = Callable[[str, str], None]
_ui_callbacks: List[LogCallback] = []


class PrivacyFilter(logging.Filter):
    """Filters sensitive data (credentials, query parameters, auth tokens) from logs."""

    AUTH_PATTERN = re.compile(r"(bearer|token|password|auth|secret|key)=\S+", re.IGNORECASE)

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = self.sanitize(record.msg)
        return True

    @classmethod
    def sanitize(cls, message: str) -> str:
        # Strip potential tokens
        sanitized = cls.AUTH_PATTERN.sub(r"\1=[REDACTED]", message)
        # Clean URLs if any are embedded
        words = sanitized.split()
        cleaned_words = []
        for word in words:
            if word.startswith("http://") or word.startswith("https://"):
                try:
                    parsed = urlparse(word)
                    clean_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
                    cleaned_words.append(clean_url)
                except Exception:
                    cleaned_words.append(word)
            else:
                cleaned_words.append(word)
        return " ".join(cleaned_words)


class QtLogHandler(logging.Handler):
    """Custom logging handler that invokes registered callbacks for live GUI streaming."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
            level = record.levelname
            for cb in list(_ui_callbacks):
                try:
                    cb(level, msg)
                except Exception:
                    pass
        except Exception:
            self.handleError(record)


def register_log_callback(cb: LogCallback) -> None:
    if cb not in _ui_callbacks:
        _ui_callbacks.append(cb)


def unregister_log_callback(cb: LogCallback) -> None:
    if cb in _ui_callbacks:
        _ui_callbacks.remove(cb)


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    """Configures root application logger with rotating file and privacy handlers."""
    logger = logging.getLogger("UniWiFiManager")
    logger.setLevel(level)

    # Clear existing handlers if re-initializing
    if logger.hasHandlers():
        logger.handlers.clear()

    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    privacy_filter = PrivacyFilter()

    # Rotating file handler (5 x 1MB max)
    try:
        file_handler = RotatingFileHandler(
            LOG_FILE,
            maxBytes=1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)
        file_handler.addFilter(privacy_filter)
        logger.addHandler(file_handler)
    except Exception as e:
        print(f"Warning: could not initialize file logger at {LOG_FILE}: {e}")

    # Console stream handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)
    console_handler.addFilter(privacy_filter)
    logger.addHandler(console_handler)

    # Qt UI handler
    qt_handler = QtLogHandler()
    qt_handler.setLevel(level)
    qt_handler.setFormatter(formatter)
    qt_handler.addFilter(privacy_filter)
    logger.addHandler(qt_handler)

    return logger
