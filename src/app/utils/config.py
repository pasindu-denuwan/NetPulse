"""
Configuration loader and constants for University Wi-Fi Connectivity Manager.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Application constants
APP_NAME = "UniWiFiManager"
APP_DISPLAY_NAME = "University Wi-Fi Connectivity Manager"
APP_VERSION = "1.0.0"

# Default network targets
DEFAULT_PROXY_HOST = "192.168.16.2"
DEFAULT_PROXY_PORT = 3128
DEFAULT_TIMEOUT_SECONDS = 4.0

# General benchmark test hosts
GENERAL_INTERNET_HOSTS = [
    "cloudflare.com",
    "google.com",
    "microsoft.com",
    "github.com",
]

PUBLIC_DNS_RESOLVERS = [
    ("1.1.1.1", 53, "Cloudflare DNS"),
    ("8.8.8.8", 53, "Google Public DNS"),
]


def get_app_data_dir() -> Path:
    """Returns the persistent application data directory for local storage and logs."""
    if sys.platform == "win32":
        base_dir = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        app_dir = Path(base_dir) / APP_NAME
    else:
        app_dir = Path.home() / f".{APP_NAME.lower()}"

    app_dir.mkdir(parents=True, exist_ok=True)
    return app_dir


def get_log_dir() -> Path:
    """Returns the logging directory inside app data."""
    log_dir = get_app_data_dir() / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir


def get_db_path() -> Path:
    """Returns the SQLite database file path."""
    return get_app_data_dir() / "history.db"


def get_settings_path() -> Path:
    """Returns the user runtime JSON settings file path."""
    return get_app_data_dir() / "settings.json"


def get_resources_dir() -> Path:
    """Returns the path to bundled static resources (services.json, styles, icons)."""
    # Handles PyInstaller bundled directory if frozen
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "resources"
    # Development directory
    return Path(__file__).resolve().parent.parent / "resources"
