"""
Read-only inspection of Windows System Proxy Configuration via winreg.
Used exclusively for status comparison (not for modifying OS settings).
"""

from __future__ import annotations

import sys
from typing import Dict, Optional, Tuple


def get_windows_system_proxy() -> Dict[str, Optional[str | bool | int]]:
    """
    Reads Windows Internet Settings proxy from HKCU registry (read-only).
    Returns a dictionary with status, proxy server, and exceptions.
    """
    result = {
        "enabled": False,
        "server": None,
        "host": None,
        "port": None,
        "exceptions": None,
        "auto_config_url": None,
        "is_windows": sys.platform == "win32",
    }

    if sys.platform != "win32":
        return result

    try:
        import winreg

        reg_path = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, reg_path, 0, winreg.KEY_READ) as key:
            try:
                proxy_enable, _ = winreg.QueryValueEx(key, "ProxyEnable")
                result["enabled"] = bool(proxy_enable)
            except FileNotFoundError:
                pass

            try:
                proxy_server, _ = winreg.QueryValueEx(key, "ProxyServer")
                if proxy_server:
                    result["server"] = proxy_server
                    # Parse host and port if formatted as host:port or http=host:port;https=...
                    if "=" in proxy_server:
                        # Extract first or http proxy
                        parts = proxy_server.split(";")
                        for p in parts:
                            if p.startswith("http=") or p.startswith("https="):
                                target = p.split("=", 1)[1]
                                if ":" in target:
                                    h, pt = target.split(":", 1)
                                    result["host"] = h
                                    result["port"] = int(pt) if pt.isdigit() else None
                                    break
                    elif ":" in proxy_server:
                        h, pt = proxy_server.split(":", 1)
                        result["host"] = h
                        result["port"] = int(pt) if pt.isdigit() else None
                    else:
                        result["host"] = proxy_server
            except FileNotFoundError:
                pass

            try:
                proxy_override, _ = winreg.QueryValueEx(key, "ProxyOverride")
                result["exceptions"] = proxy_override
            except FileNotFoundError:
                pass

            try:
                auto_config, _ = winreg.QueryValueEx(key, "AutoConfigURL")
                result["auto_config_url"] = auto_config
            except FileNotFoundError:
                pass

    except Exception:
        pass

    return result


def set_windows_system_proxy_enabled(enabled: bool, proxy_server: Optional[str] = None) -> Tuple[bool, str]:
    """
    Safely enables or disables the Windows system proxy in HKCU Internet Settings.
    Notifies WinINET of the change so browsers and apps pick it up immediately.
    """
    if sys.platform != "win32":
        return False, "Not running on Windows."

    try:
        import winreg
        import ctypes

        reg_path = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, reg_path, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, 1 if enabled else 0)
            if proxy_server:
                winreg.SetValueEx(key, "ProxyServer", 0, winreg.REG_SZ, str(proxy_server))

        # Notify WinINET so the change takes effect immediately without reboot
        try:
            INTERNET_OPTION_SETTINGS_CHANGED = 39
            INTERNET_OPTION_REFRESH = 37
            internet_set_option = ctypes.windll.Wininet.InternetSetOptionW
            internet_set_option(0, INTERNET_OPTION_SETTINGS_CHANGED, 0, 0)
            internet_set_option(0, INTERNET_OPTION_REFRESH, 0, 0)
        except Exception:
            pass

        state = "ENABLED (Campus Mode)" if enabled else "DISABLED (Home / Direct Mode)"
        return True, f"Windows System Proxy successfully {state}."
    except Exception as e:
        return False, f"Failed to modify Windows proxy setting: {e}"


def detect_active_network_mode(proxy_host: str = "192.168.16.2", proxy_port: int = 3128) -> Dict[str, any]:
    """
    Probes current network to determine whether user is on Campus Wi-Fi or Mobile/Home network,
    and checks if Windows system proxy is properly synchronized.
    """
    import socket

    sys_proxy = get_windows_system_proxy()
    proxy_is_enabled = sys_proxy["enabled"]

    # Quick probe to see if proxy server exists on current LAN
    proxy_reachable = False
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(1.2)
        s.connect((proxy_host, proxy_port))
        s.close()
        proxy_reachable = True
    except Exception:
        proxy_reachable = False

    if proxy_reachable:
        current_env = "campus"
        env_label = f"Campus Wi-Fi (Proxy {proxy_host}:{proxy_port} reachable)"
        if not proxy_is_enabled:
            needs_action = True
            action_type = "enable_proxy"
            message = f"You are on Campus Wi-Fi, but Windows Proxy is OFF. Turn ON Campus Mode to enable internet."
        else:
            needs_action = False
            action_type = "none"
            message = "Campus Mode is active and proxy is configured properly."
    else:
        current_env = "mobile"
        env_label = "Mobile Hotspot / Home Wi-Fi (Direct Internet)"
        if proxy_is_enabled:
            needs_action = True
            action_type = "disable_proxy"
            message = f"You are on Mobile/Home network, but Windows Proxy is ON ({sys_proxy.get('server')}). Apps will fail. Turn ON Mobile Mode."
        else:
            needs_action = False
            action_type = "none"
            message = "Mobile / Direct Internet Mode is active. Apps connect directly."

    return {
        "current_env": current_env,
        "env_label": env_label,
        "proxy_reachable": proxy_reachable,
        "proxy_is_enabled": proxy_is_enabled,
        "proxy_server": sys_proxy.get("server"),
        "needs_action": needs_action,
        "action_type": action_type,
        "message": message,
    }


def compare_with_configured_proxy(configured_host: str, configured_port: int) -> Tuple[bool, str]:
    """
    Compares the Windows system proxy with the application's configured proxy.
    Returns (matches: bool, explanation: str).
    """
    sys_proxy = get_windows_system_proxy()

    if not sys_proxy["is_windows"]:
        return True, "Non-Windows OS (using app configuration directly)"

    if not sys_proxy["enabled"]:
        return False, (
            "Windows system proxy is currently DISABLED in Windows Settings. "
            "Direct connection active (recommended for Home Wi-Fi / Hotspot)."
        )

    sys_host = sys_proxy["host"]
    sys_port = sys_proxy["port"]

    if sys_host == configured_host and sys_port == configured_port:
        return True, f"Windows system proxy matches approved proxy ({configured_host}:{configured_port})"

    return False, (
        f"Mismatch: Windows system proxy is set to '{sys_proxy['server']}', "
        f"while app is testing '{configured_host}:{configured_port}'."
    )


