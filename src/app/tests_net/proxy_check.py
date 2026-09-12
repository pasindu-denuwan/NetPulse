"""
Proxy Reachability and Handshake Diagnostic Check.
"""

from __future__ import annotations

import logging
import socket
import time
from typing import Optional

from ..engine.models import TestCategory, TestResult, TestStatus
from ..utils.win_proxy import compare_with_configured_proxy
from .base_check import BaseCheck

logger = logging.getLogger("UniWiFiManager.ProxyCheck")


class ProxyCheck(BaseCheck):
    name = "University Proxy Reachability"
    category = TestCategory.PROXY

    def run(self, proxy_host: str, proxy_port: int, target: Optional[str] = None) -> TestResult:
        start_time = time.perf_counter()
        target_endpoint = f"{proxy_host}:{proxy_port}"

        # 1. TCP Connect to Proxy IP:Port
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(self.timeout)
            connect_start = time.perf_counter()
            sock.connect((proxy_host, proxy_port))
            connect_ms = max(1, int((time.perf_counter() - connect_start) * 1000))
        except socket.timeout:
            elapsed_ms = int((time.perf_counter() - start_time) * 1000)
            return TestResult(
                name=self.name,
                category=self.category,
                status=TestStatus.TIMEOUT,
                latency_ms=elapsed_ms,
                target=target_endpoint,
                detail=f"Connection to proxy {target_endpoint} timed out after {self.timeout:.1f}s. "
                       f"Are you connected to the University Wi-Fi?",
                error_message="Socket timeout connecting to proxy host",
                raw_data={"host": proxy_host, "port": proxy_port},
            )
        except ConnectionRefusedError:
            elapsed_ms = int((time.perf_counter() - start_time) * 1000)
            return TestResult(
                name=self.name,
                category=self.category,
                status=TestStatus.FAIL,
                latency_ms=elapsed_ms,
                target=target_endpoint,
                detail=f"Connection refused by proxy {target_endpoint}. The proxy server service may be stopped.",
                error_message="Connection refused",
                raw_data={"host": proxy_host, "port": proxy_port},
            )
        except Exception as e:
            elapsed_ms = int((time.perf_counter() - start_time) * 1000)
            return TestResult(
                name=self.name,
                category=self.category,
                status=TestStatus.FAIL,
                latency_ms=elapsed_ms,
                target=target_endpoint,
                detail=f"Could not reach proxy at {target_endpoint}: {str(e)}",
                error_message=str(e),
                raw_data={"host": proxy_host, "port": proxy_port},
            )

        # 2. Probe HTTP CONNECT capability
        is_http_proxy = False
        probe_response = ""
        try:
            # Send HTTP CONNECT probe to a standard host:port
            probe_req = f"CONNECT www.google.com:443 HTTP/1.1\r\nHost: www.google.com:443\r\nUser-Agent: UniWiFiManager/1.0\r\n\r\n"
            sock.sendall(probe_req.encode("utf-8"))
            data = sock.recv(1024)
            if data:
                probe_response = data.decode("utf-8", errors="ignore").splitlines()[0]
                if "HTTP/1." in probe_response:
                    is_http_proxy = True
        except Exception as e:
            logger.debug(f"Proxy CONNECT probe note: {e}")
        finally:
            try:
                sock.close()
            except Exception:
                pass

        total_ms = max(1, int((time.perf_counter() - start_time) * 1000))

        # Check Windows System proxy alignment
        win_matches, win_explanation = compare_with_configured_proxy(proxy_host, proxy_port)

        status = TestStatus.PASS
        notes = [f"Proxy TCP connection succeeded in {connect_ms}ms."]
        if probe_response:
            notes.append(f"Proxy handshake response: '{probe_response}'.")
        if not win_matches:
            notes.append(f"⚠️ Note: {win_explanation}")

        return TestResult(
            name=self.name,
            category=self.category,
            status=status,
            latency_ms=total_ms,
            target=target_endpoint,
            detail=" ".join(notes),
            raw_data={
                "host": proxy_host,
                "port": proxy_port,
                "connect_ms": connect_ms,
                "is_http_proxy": is_http_proxy,
                "probe_response": probe_response,
                "windows_proxy_matches": win_matches,
                "windows_proxy_note": win_explanation,
            },
        )
