"""
Targeted Service Diagnostic Check.
Composes DNS, HTTPS, TCP, and WebSocket checks for a named service or custom endpoint.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
import time
from typing import List, Optional

from ..engine.models import ServiceDefinition, TestCategory, TestResult, TestStatus
from ..utils.config import get_resources_dir
from .base_check import BaseCheck
from .dns_check import DnsCheck
from .https_check import HttpsCheck
from .tcp_check import TcpCheck
from .websocket_check import WebSocketCheck

logger = logging.getLogger("UniWiFiManager.ServiceCheck")


class ServiceCheck(BaseCheck):
    name = "Target Service Diagnostics"
    category = TestCategory.SERVICE

    def __init__(self, timeout: float = 4.0, service_def: Optional[ServiceDefinition] = None):
        super().__init__(timeout)
        self.service_def = service_def

    @classmethod
    def load_services_catalog(cls) -> List[ServiceDefinition]:
        """Loads available services from resources/services.json."""
        catalog_path = get_resources_dir() / "services.json"
        if not catalog_path.exists():
            return []

        try:
            with open(catalog_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                return [ServiceDefinition.from_dict(item) for item in data]
        except Exception as e:
            logger.error(f"Error loading services catalog: {e}")
            return []

    def run(self, proxy_host: str, proxy_port: int, target: Optional[str] = None) -> TestResult:
        start_time = time.perf_counter()

        # If target string is passed, construct a dynamic ServiceDefinition
        service = self.service_def
        if not service and target:
            clean_target = target.replace("http://", "").replace("https://", "").split("/")[0]
            service = ServiceDefinition(
                id="custom",
                name=f"Custom: {clean_target}",
                category="Custom",
                description=f"User-specified endpoint {clean_target}",
                https_hosts=[clean_target],
                ws_hosts=[],
                tcp_ports=[443],
            )

        if not service:
            return TestResult(
                name=self.name,
                category=self.category,
                status=TestStatus.SKIPPED,
                detail="No target service specified for service diagnostic.",
            )

        sub_results: List[TestResult] = []

        # 1. Test DNS for service hosts
        if service.https_hosts:
            dns_checker = DnsCheck(timeout=self.timeout, target_hosts=service.https_hosts)
            sub_results.append(dns_checker.run(proxy_host, proxy_port))

        # 2. Test HTTPS for service hosts
        for host in service.https_hosts:
            https_checker = HttpsCheck(timeout=self.timeout, target_url=f"https://{host}")
            sub_results.append(https_checker.run(proxy_host, proxy_port))

        # 3. Test WebSocket if service defines ws endpoints
        for ws_url in service.ws_hosts:
            ws_checker = WebSocketCheck(timeout=self.timeout, target_ws_url=ws_url)
            sub_results.append(ws_checker.run(proxy_host, proxy_port))

        # 4. Test TCP ports if non-standard
        if service.tcp_ports:
            port_tuples = [(service.https_hosts[0], p) for p in service.tcp_ports if service.https_hosts]
            tcp_checker = TcpCheck(timeout=self.timeout, target_ports=port_tuples)
            sub_results.append(tcp_checker.run(proxy_host, proxy_port))

        total_elapsed = max(1, int((time.perf_counter() - start_time) * 1000))

        # Aggregate statuses
        fails = [r for r in sub_results if r.status == TestStatus.FAIL]
        timeouts = [r for r in sub_results if r.status == TestStatus.TIMEOUT]
        warnings = [r for r in sub_results if r.status == TestStatus.WARNING]

        if fails or timeouts:
            problematic = fails + timeouts
            status = TestStatus.FAIL
            summary = f"Service '{service.name}' failed {len(problematic)} of {len(sub_results)} sub-checks."
            err = problematic[0].detail
        elif warnings:
            status = TestStatus.WARNING
            summary = f"Service '{service.name}' passed with warnings ({len(warnings)} partial issues)."
            err = None
        else:
            status = TestStatus.PASS
            summary = f"Service '{service.name}' is fully operational through the university proxy."
            err = None

        return TestResult(
            name=f"Service: {service.name}",
            category=self.category,
            status=status,
            latency_ms=total_elapsed,
            target=service.name,
            detail=summary,
            error_message=err,
            raw_data={
                "service_id": service.id,
                "service_name": service.name,
                "sub_results": [r.to_dict() for r in sub_results],
            },
        )
