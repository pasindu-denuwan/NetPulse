"""
Raw TCP Port Diagnostics Check.
"""

from __future__ import annotations

import logging
import socket
import time
from typing import List, Optional, Tuple

from ..engine.models import TestCategory, TestResult, TestStatus
from .base_check import BaseCheck

logger = logging.getLogger("UniWiFiManager.TcpCheck")


class TcpCheck(BaseCheck):
    name = "TCP Port Connectivity"
    category = TestCategory.TCP

    def __init__(self, timeout: float = 4.0, target_ports: Optional[List[Tuple[str, int]]] = None):
        super().__init__(timeout)
        self.target_ports = target_ports or [("cloudflare.com", 443), ("google.com", 80)]

    def run(self, proxy_host: str, proxy_port: int, target: Optional[str] = None) -> TestResult:
        start_time = time.perf_counter()
        targets_to_test = list(self.target_ports)
        if target:
            if ":" in target:
                h, p = target.split(":", 1)
                port_num = int(p) if p.isdigit() else 443
                targets_to_test.insert(0, (h, port_num))
            else:
                targets_to_test.insert(0, (target, 443))

        passed = []
        failed = []
        proxied_tunnel_results = []

        for host, port in targets_to_test:
            target_str = f"{host}:{port}"
            # Attempt TCP connect via proxy CONNECT tunnel first
            tunnel_ok, tunnel_ms, tunnel_msg = self._test_proxy_tunnel(proxy_host, proxy_port, host, port)
            if tunnel_ok:
                passed.append(f"{target_str} (via proxy: {tunnel_ms}ms)")
                proxied_tunnel_results.append({"target": target_str, "status": "PASS", "latency_ms": tunnel_ms})
            else:
                # Also test direct TCP connect as reference
                direct_ok, direct_ms, direct_msg = self._test_direct_tcp(host, port)
                if direct_ok:
                    passed.append(f"{target_str} (direct: {direct_ms}ms)")
                    proxied_tunnel_results.append({"target": target_str, "status": "PASS", "latency_ms": direct_ms})
                else:
                    failed.append(f"{target_str} ({tunnel_msg})")
                    proxied_tunnel_results.append({
                        "target": target_str,
                        "status": "FAIL",
                        "error": tunnel_msg,
                        "direct_error": direct_msg,
                    })

        total_elapsed_ms = max(1, int((time.perf_counter() - start_time) * 1000))

        if not failed:
            return TestResult(
                name=self.name,
                category=self.category,
                status=TestStatus.PASS,
                latency_ms=total_elapsed_ms,
                target=", ".join(f"{h}:{p}" for h, p in targets_to_test),
                detail=f"All {len(targets_to_test)} TCP ports connected successfully: {', '.join(passed)}",
                raw_data={"results": proxied_tunnel_results},
            )
        elif passed:
            return TestResult(
                name=self.name,
                category=self.category,
                status=TestStatus.WARNING,
                latency_ms=total_elapsed_ms,
                target=", ".join(f"{h}:{p}" for h, p in targets_to_test),
                detail=f"Partial TCP reachability: Passed: {', '.join(passed)}; Failed: {', '.join(failed)}",
                error_message=f"Failed ports: {', '.join(failed)}",
                raw_data={"results": proxied_tunnel_results},
            )
        else:
            return TestResult(
                name=self.name,
                category=self.category,
                status=TestStatus.FAIL,
                latency_ms=total_elapsed_ms,
                target=", ".join(f"{h}:{p}" for h, p in targets_to_test),
                detail=f"TCP connection failed for all target ports ({', '.join(failed)}). Non-HTTP ports may be restricted by firewall.",
                error_message="TCP connection failed",
                raw_data={"results": proxied_tunnel_results},
            )

    def _test_proxy_tunnel(self, proxy_host: str, proxy_port: int, host: str, port: int) -> Tuple[bool, int, str]:
        start = time.perf_counter()
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(min(self.timeout, 1.0))
            sock.connect((proxy_host, proxy_port))

            connect_req = f"CONNECT {host}:{port} HTTP/1.1\r\nHost: {host}:{port}\r\n\r\n"
            sock.sendall(connect_req.encode("utf-8"))
            resp = sock.recv(1024).decode("utf-8", errors="ignore")
            sock.close()
            elapsed_ms = max(1, int((time.perf_counter() - start) * 1000))
            if "200" in resp:
                return True, elapsed_ms, "Proxy tunnel established (200 Connection Established)"
            else:
                status_line = resp.splitlines()[0] if resp else "Empty response"
                return False, elapsed_ms, f"Proxy rejected tunnel: {status_line}"
        except Exception as e:
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            return False, elapsed_ms, str(e)

    def _test_direct_tcp(self, host: str, port: int) -> Tuple[bool, int, str]:
        start = time.perf_counter()
        try:
            sock = socket.create_connection((host, port), timeout=self.timeout)
            sock.close()
            elapsed_ms = max(1, int((time.perf_counter() - start) * 1000))
            return True, elapsed_ms, "Direct TCP connected"
        except Exception as e:
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            return False, elapsed_ms, str(e)
