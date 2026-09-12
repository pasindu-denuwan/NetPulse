"""
Settings Store for University Wi-Fi Connectivity Manager.
Manages persistent user configuration (proxy IP, port, timeout, targets) in JSON format.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
import re
from typing import Any, Dict, Optional

from ..utils.config import (
    DEFAULT_PROXY_HOST,
    DEFAULT_PROXY_PORT,
    DEFAULT_TIMEOUT_SECONDS,
    get_settings_path,
)

logger = logging.getLogger("UniWiFiManager.Settings")


class SettingsStore:
    def __init__(self, settings_file: Optional[Path] = None):
        self.settings_file = settings_file or get_settings_path()
        self._settings: Dict[str, Any] = self._load()

    def _get_defaults(self) -> Dict[str, Any]:
        return {
            "proxy_host": DEFAULT_PROXY_HOST,
            "proxy_port": DEFAULT_PROXY_PORT,
            "timeout_seconds": DEFAULT_TIMEOUT_SECONDS,
            "theme": "dark",
            "compare_win_proxy": True,
            "custom_services": [],
            "dns_benchmark_hosts": ["cloudflare.com", "google.com", "microsoft.com"],
        }

    def _load(self) -> Dict[str, Any]:
        defaults = self._get_defaults()
        if not self.settings_file.exists():
            return defaults

        try:
            with open(self.settings_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                defaults.update(data)
                return defaults
        except Exception as e:
            logger.warning(f"Error loading settings from {self.settings_file}, using defaults: {e}")
            return defaults

    def save(self) -> None:
        try:
            self.settings_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.settings_file, "w", encoding="utf-8") as f:
                json.dump(self._settings, f, indent=2)
            logger.debug(f"Saved settings to {self.settings_file}")
        except Exception as e:
            logger.error(f"Failed to save settings: {e}")

    @property
    def proxy_host(self) -> str:
        return str(self._settings.get("proxy_host", DEFAULT_PROXY_HOST))

    @proxy_host.setter
    def proxy_host(self, host: str) -> None:
        cleaned = host.strip()
        if not self.is_valid_host(cleaned):
            raise ValueError(f"Invalid host or IP address: '{cleaned}'")
        self._settings["proxy_host"] = cleaned
        self.save()

    @property
    def proxy_port(self) -> int:
        return int(self._settings.get("proxy_port", DEFAULT_PROXY_PORT))

    @proxy_port.setter
    def proxy_port(self, port: int | str) -> None:
        try:
            p = int(port)
            if not (1 <= p <= 65535):
                raise ValueError
        except (ValueError, TypeError):
            raise ValueError(f"Port must be an integer between 1 and 65535 (got '{port}')")
        self._settings["proxy_port"] = p
        self.save()

    @property
    def proxy_url(self) -> str:
        return f"http://{self.proxy_host}:{self.proxy_port}"

    @property
    def timeout_seconds(self) -> float:
        return float(self._settings.get("timeout_seconds", DEFAULT_TIMEOUT_SECONDS))

    @timeout_seconds.setter
    def timeout_seconds(self, timeout: float | str) -> None:
        try:
            t = float(timeout)
            if t <= 0.2 or t > 60.0:
                raise ValueError
        except (ValueError, TypeError):
            raise ValueError(f"Timeout must be between 0.5s and 60s (got '{timeout}')")
        self._settings["timeout_seconds"] = t
        self.save()

    @property
    def theme(self) -> str:
        return str(self._settings.get("theme", "dark"))

    @theme.setter
    def theme(self, val: str) -> None:
        self._settings["theme"] = val
        self.save()

    @property
    def compare_win_proxy(self) -> bool:
        return bool(self._settings.get("compare_win_proxy", True))

    @compare_win_proxy.setter
    def compare_win_proxy(self, val: bool) -> None:
        self._settings["compare_win_proxy"] = val
        self.save()

    def reset_to_defaults(self) -> None:
        self._settings = self._get_defaults()
        self.save()
        logger.info("Reset settings to defaults")

    @staticmethod
    def is_valid_host(host: str) -> bool:
        """Validates whether a string is a valid IPv4 address or hostname."""
        if not host or len(host) > 255:
            return False
        # IPv4 pattern
        ipv4_regex = r"^(?:(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)$"
        if re.match(ipv4_regex, host):
            return True
        # Hostname pattern
        host_regex = r"^(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,}$"
        if re.match(host_regex, host):
            return True
        # Localhost / single label
        if host.lower() in ("localhost", "local"):
            return True
        return False
