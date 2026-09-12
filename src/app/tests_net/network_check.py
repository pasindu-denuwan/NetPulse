"""
Network Adapter and Local Link Diagnostic Check.
"""

from __future__ import annotations

import logging
import socket
import time
from typing import Dict, List, Optional

from ..engine.models import TestCategory, TestResult, TestStatus
from .base_check import BaseCheck

logger = logging.getLogger("UniWiFiManager.NetworkCheck")


class NetworkCheck(BaseCheck):
    name = "Local Network & Adapter"
    category = TestCategory.NETWORK

    def run(self, proxy_host: str, proxy_port: int, target: Optional[str] = None) -> TestResult:
        start_time = time.perf_counter()
        adapters_info: List[Dict[str, any]] = []
        is_connected = False
        local_ip = "127.0.0.1"

        try:
            import psutil

            net_if_addrs = psutil.net_if_addrs()
            net_if_stats = psutil.net_if_stats()

            for iface_name, addrs in net_if_addrs.items():
                stats = net_if_stats.get(iface_name)
                is_up = stats.isup if stats else False
                speed = stats.speed if stats else 0

                ipv4_addrs = [
                    addr.address
                    for addr in addrs
                    if addr.family == socket.AF_INET and not addr.address.startswith("127.")
                ]

                if ipv4_addrs and is_up:
                    is_connected = True
                    local_ip = ipv4_addrs[0]
                    adapters_info.append(
                        {
                            "interface": iface_name,
                            "ip": local_ip,
                            "is_up": is_up,
                            "speed_mbps": speed,
                        }
                    )
        except Exception as e:
            logger.debug(f"psutil check failed or not available, falling back to socket: {e}")
            # Fallback socket routing check
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                    # Connect to dummy IP to find default outgoing interface without sending data
                    s.settimeout(self.timeout)
                    s.connect(("8.8.8.8", 80))
                    local_ip = s.getsockname()[0]
                    if not local_ip.startswith("127."):
                        is_connected = True
                        adapters_info.append({"interface": "Default", "ip": local_ip, "is_up": True})
            except Exception:
                is_connected = False

        elapsed_ms = max(1, int((time.perf_counter() - start_time) * 1000))

        if is_connected and adapters_info:
            active_desc = ", ".join(f"{a['interface']} ({a['ip']})" for a in adapters_info)
            return TestResult(
                name=self.name,
                category=self.category,
                status=TestStatus.PASS,
                latency_ms=elapsed_ms,
                detail=f"Active network adapter connected: {active_desc}",
                raw_data={"adapters": adapters_info, "local_ip": local_ip},
            )
        else:
            return TestResult(
                name=self.name,
                category=self.category,
                status=TestStatus.FAIL,
                latency_ms=elapsed_ms,
                detail="No active network adapter with IPv4 connectivity found. Check Wi-Fi or Ethernet cable.",
                error_message="Network interface down or disconnected",
                raw_data={"adapters": adapters_info},
            )
