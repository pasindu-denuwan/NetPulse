"""
WebSocket Handshake Diagnostics Check through University Proxy and Direct Connection.
"""

from __future__ import annotations

import base64
import logging
import os
import socket
import ssl
import time
from typing import Optional
import urllib.parse

from ..engine.models import TestCategory, TestResult, TestStatus
from .base_check import BaseCheck

logger = logging.getLogger("UniWiFiManager.WebSocketCheck")


class WebSocketCheck(BaseCheck):
    name = "WebSocket Gateway & Handshake"
    category = TestCategory.WEBSOCKET

    def __init__(self, timeout: float = 4.0, target_ws_url: Optional[str] = None):
        super().__init__(timeout)
        self.target_ws_url = target_ws_url or "wss://web.whatsapp.com/ws/chat"

    def run(self, proxy_host: str, proxy_port: int, target: Optional[str] = None) -> TestResult:
        ws_url = target or self.target_ws_url
        if not ws_url.startswith("ws://") and not ws_url.startswith("wss://"):
            ws_url = f"wss://{ws_url}"

        parsed = urllib.parse.urlparse(ws_url)
        is_secure = parsed.scheme == "wss"
        host = parsed.hostname or ws_url
        port = parsed.port or (443 if is_secure else 80)
        path = parsed.path or "/"

        start_time = time.perf_counter()

        # 1. Try via Proxy CONNECT first
        proxy_ok, proxy_ms, proxy_note = self._try_proxied_ws(proxy_host, proxy_port, host, port, path, is_secure)
        if proxy_ok:
            return TestResult(
                name=self.name,
                category=self.category,
                status=TestStatus.PASS,
                latency_ms=proxy_ms,
                target=ws_url,
                detail=f"WebSocket handshake successful to {host} via proxy in {proxy_ms}ms.",
                raw_data={"ws_url": ws_url, "via_proxy": True},
            )

        # 2. Try direct WebSocket handshake
        direct_ok, direct_ms, direct_note = self._try_direct_ws(host, port, path, is_secure)
        if direct_ok:
            return TestResult(
                name=self.name,
                category=self.category,
                status=TestStatus.PASS,
                latency_ms=direct_ms,
                target=ws_url,
                detail=f"Direct WebSocket connected to {host} in {direct_ms}ms (Proxy unreachable/bypassed).",
                raw_data={"ws_url": ws_url, "direct_ok": True, "proxy_note": proxy_note},
            )

        total_ms = max(1, int((time.perf_counter() - start_time) * 1000))
        return TestResult(
            name=self.name,
            category=self.category,
            status=TestStatus.FAIL,
            latency_ms=total_ms,
            target=ws_url,
            detail=f"WebSocket handshake to {host} failed ({proxy_note}; Direct: {direct_note}).",
            error_message=f"WebSocket failed: {direct_note}",
            raw_data={"ws_url": ws_url, "proxy_note": proxy_note, "direct_note": direct_note},
        )

    def _try_proxied_ws(self, proxy_host: str, proxy_port: int, host: str, port: int, path: str, is_secure: bool):
        start = time.perf_counter()
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(min(self.timeout, 1.0))
            sock.connect((proxy_host, proxy_port))


            connect_req = f"CONNECT {host}:{port} HTTP/1.1\r\nHost: {host}:{port}\r\n\r\n"
            sock.sendall(connect_req.encode("utf-8"))
            resp = sock.recv(1024).decode("utf-8", errors="ignore")
            if "200" not in resp:
                sock.close()
                return False, 0, "Proxy rejected CONNECT tunnel"

            if is_secure:
                ctx = ssl.create_default_context()
                sock = ctx.wrap_socket(sock, server_hostname=host)

            sec_key = base64.b64encode(os.urandom(16)).decode("utf-8")
            ws_req = f"GET {path} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {sec_key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
            sock.sendall(ws_req.encode("utf-8"))
            ws_resp = sock.recv(1024).decode("utf-8", errors="ignore")
            sock.close()
            elapsed = max(1, int((time.perf_counter() - start) * 1000))
            if "101" in ws_resp or "400" in ws_resp or "404" in ws_resp:
                return True, elapsed, "Proxy tunnel OK"
            return False, elapsed, "WebSocket rejected"
        except Exception as e:
            return False, 0, str(e)

    def _try_direct_ws(self, host: str, port: int, path: str, is_secure: bool):
        start = time.perf_counter()
        try:
            sock = socket.create_connection((host, port), timeout=self.timeout)
            if is_secure:
                ctx = ssl.create_default_context()
                sock = ctx.wrap_socket(sock, server_hostname=host)

            sec_key = base64.b64encode(os.urandom(16)).decode("utf-8")
            ws_req = f"GET {path} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {sec_key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
            sock.sendall(ws_req.encode("utf-8"))
            ws_resp = sock.recv(1024).decode("utf-8", errors="ignore")
            sock.close()
            elapsed = max(1, int((time.perf_counter() - start) * 1000))
            if "101" in ws_resp or "400" in ws_resp or "404" in ws_resp or "200" in ws_resp:
                return True, elapsed, "Direct WS connected"
            return False, elapsed, "Direct server response error"
        except Exception as e:
            return False, 0, str(e)
