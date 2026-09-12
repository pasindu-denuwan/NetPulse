"""
DNS Resolution Diagnostic Check.
Tests system resolver against general internet hosts and target domains.
"""

from __future__ import annotations

import logging
import socket
import time
from typing import Dict, List, Optional

from ..engine.models import TestCategory, TestResult, TestStatus
from ..utils.config import GENERAL_INTERNET_HOSTS, PUBLIC_DNS_RESOLVERS
from .base_check import BaseCheck

logger = logging.getLogger("UniWiFiManager.DnsCheck")


class DnsCheck(BaseCheck):
    name = "DNS Resolution"
    category = TestCategory.DNS

    def __init__(self, timeout: float = 4.0, target_hosts: Optional[List[str]] = None):
        super().__init__(timeout)
        self.target_hosts = target_hosts or ["cloudflare.com", "google.com"]

    def run(self, proxy_host: str, proxy_port: int, target: Optional[str] = None) -> TestResult:
        start_time = time.perf_counter()
        hosts_to_test = list(self.target_hosts)
        if target and target not in hosts_to_test:
            hosts_to_test.insert(0, target)

        results_map: Dict[str, Dict[str, any]] = {}
        success_count = 0
        failed_count = 0

        for host in hosts_to_test:
            # Strip protocol or port if present in target host
            clean_host = host.split("://")[-1].split("/")[0].split(":")[0]
            host_start = time.perf_counter()
            try:
                addr_info = socket.getaddrinfo(
                    clean_host, None, family=socket.AF_INET, type=socket.SOCK_STREAM
                )
                elapsed_ms = max(1, int((time.perf_counter() - host_start) * 1000))
                ips = list({res[4][0] for res in addr_info if res[4]})
                results_map[clean_host] = {
                    "status": "PASS",
                    "ips": ips,
                    "latency_ms": elapsed_ms,
                }
                success_count += 1
            except socket.gaierror as e:
                elapsed_ms = int((time.perf_counter() - host_start) * 1000)
                results_map[clean_host] = {
                    "status": "FAIL",
                    "error": f"Address resolution error (gaierror {e.errno}): {e.strerror}",
                    "latency_ms": elapsed_ms,
                }
                failed_count += 1
            except Exception as e:
                elapsed_ms = int((time.perf_counter() - host_start) * 1000)
                results_map[clean_host] = {
                    "status": "FAIL",
                    "error": str(e),
                    "latency_ms": elapsed_ms,
                }
                failed_count += 1

        total_elapsed_ms = max(1, int((time.perf_counter() - start_time) * 1000))

        # Check public DNS comparison if all system DNS failed
        public_dns_notes = ""
        if failed_count > 0 and success_count == 0:
            public_dns_notes = self._probe_public_dns_comparison(hosts_to_test[0])

        if failed_count == 0:
            resolved_summary = ", ".join(
                f"{h} -> {results_map[h]['ips'][0]} ({results_map[h]['latency_ms']}ms)"
                for h in hosts_to_test
                if results_map[h].get("ips")
            )
            return TestResult(
                name=self.name,
                category=self.category,
                status=TestStatus.PASS,
                latency_ms=total_elapsed_ms,
                target=", ".join(hosts_to_test),
                detail=f"Successfully resolved all {len(hosts_to_test)} hostnames. {resolved_summary}",
                raw_data={"hosts": results_map},
            )
        elif success_count > 0:
            failed_hosts = [h for h, r in results_map.items() if r["status"] == "FAIL"]
            return TestResult(
                name=self.name,
                category=self.category,
                status=TestStatus.WARNING,
                latency_ms=total_elapsed_ms,
                target=", ".join(hosts_to_test),
                detail=f"Partial DNS resolution: {success_count} passed, {failed_count} failed ({', '.join(failed_hosts)}).",
                error_message=f"Failed to resolve: {', '.join(failed_hosts)}",
                raw_data={"hosts": results_map},
            )
        else:
            detail_msg = f"DNS resolution failed for all tested hosts ({', '.join(hosts_to_test)})."
            if public_dns_notes:
                detail_msg += f" {public_dns_notes}"
            return TestResult(
                name=self.name,
                category=self.category,
                status=TestStatus.FAIL,
                latency_ms=total_elapsed_ms,
                target=", ".join(hosts_to_test),
                detail=detail_msg,
                error_message="System DNS resolver could not translate any hostname to IP address",
                raw_data={"hosts": results_map, "public_dns_notes": public_dns_notes},
            )

    def _probe_public_dns_comparison(self, host: str) -> str:
        """Attempts an optional diagnostic-only comparison with public DNS using dnspython or raw query."""
        try:
            import dns.resolver

            resolver = dns.resolver.Resolver()
            resolver.nameservers = ["1.1.1.1", "8.8.8.8"]
            resolver.timeout = 2.0
            resolver.lifetime = 2.0
            answers = resolver.resolve(host, "A")
            ips = [rdata.address for rdata in answers]
            if ips:
                return f"Note: Public DNS (1.1.1.1) resolved '{host}' to {ips[0]}, indicating local campus DNS is blocking or down."
        except Exception:
            pass
        return ""
