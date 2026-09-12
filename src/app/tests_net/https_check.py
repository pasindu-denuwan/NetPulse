"""
HTTPS & TLS Certificate Diagnostics Check through University Proxy and Direct Fallback.
"""

from __future__ import annotations

import logging
import ssl
import time
from typing import Dict, List, Optional
import urllib.parse

from ..engine.models import TestCategory, TestResult, TestStatus
from .base_check import BaseCheck

logger = logging.getLogger("UniWiFiManager.HttpsCheck")


class HttpsCheck(BaseCheck):
    name = "HTTPS & TLS Security"
    category = TestCategory.HTTPS

    def __init__(self, timeout: float = 4.0, target_url: Optional[str] = None):
        super().__init__(timeout)
        self.target_url = target_url or "https://cloudflare.com"

    def run(self, proxy_host: str, proxy_port: int, target: Optional[str] = None) -> TestResult:
        import requests

        test_url = target or self.target_url
        if not test_url.startswith("http://") and not test_url.startswith("https://"):
            test_url = f"https://{test_url}"

        parsed_url = urllib.parse.urlparse(test_url)
        hostname = parsed_url.hostname or test_url

        start_time = time.perf_counter()
        proxy_url = f"http://{proxy_host}:{proxy_port}"
        proxies = {
            "http": proxy_url,
            "https": proxy_url,
        }

        # 1. Attempt HTTPS through proxy
        proxy_succeeded = False
        proxy_status_code = None
        proxy_err = None
        proxy_ms = None

        try:
            req_start = time.perf_counter()
            response = requests.head(
                test_url,
                proxies=proxies,
                timeout=min(self.timeout, 3.0),
                headers={"User-Agent": "UniWiFiManager/1.0 (Windows NT 10.0; Win64; x64)"},
                allow_redirects=True,
            )
            proxy_ms = max(1, int((time.perf_counter() - req_start) * 1000))
            proxy_status_code = response.status_code
            if proxy_status_code in (200, 204, 301, 302, 307, 308):
                proxy_succeeded = True
            elif proxy_status_code == 403:
                return TestResult(
                    name=self.name,
                    category=self.category,
                    status=TestStatus.FAIL,
                    latency_ms=proxy_ms,
                    target=test_url,
                    detail=f"HTTP 403 Forbidden received through proxy. '{hostname}' is restricted by university policy.",
                    error_message="HTTP 403 Forbidden: Blocked by campus proxy policy",
                    raw_data={"url": test_url, "status_code": 403, "is_blocked": True, "via_proxy": True},
                )
            elif proxy_status_code == 407:
                return TestResult(
                    name=self.name,
                    category=self.category,
                    status=TestStatus.FAIL,
                    latency_ms=proxy_ms,
                    target=test_url,
                    detail="HTTP 407 Proxy Authentication Required. The proxy requires captive portal sign-in.",
                    error_message="Proxy Authentication Required",
                    raw_data={"url": test_url, "status_code": 407, "via_proxy": True},
                )
        except requests.exceptions.SSLError as e:
            proxy_err = str(e)
            is_cert_verify = "CERTIFICATE_VERIFY_FAILED" in proxy_err or "certificate verify failed" in proxy_err
            return TestResult(
                name=self.name,
                category=self.category,
                status=TestStatus.FAIL,
                latency_ms=int((time.perf_counter() - start_time) * 1000),
                target=test_url,
                detail=f"TLS/SSL Certificate Verification Failed for {hostname} through proxy.",
                error_message=f"SSL Handshake Error: {proxy_err[:120]}",
                raw_data={"url": test_url, "ssl_error": proxy_err, "cert_failed": is_cert_verify},
            )
        except Exception as e:
            proxy_err = str(e)

        if proxy_succeeded:
            return TestResult(
                name=self.name,
                category=self.category,
                status=TestStatus.PASS,
                latency_ms=proxy_ms,
                target=test_url,
                detail=f"HTTPS through proxy succeeded (HTTP {proxy_status_code}) in {proxy_ms}ms.",
                raw_data={"url": test_url, "status_code": proxy_status_code, "latency_ms": proxy_ms, "via_proxy": True},
            )

        # 2. If proxy failed, test direct connection to see if direct internet is available
        direct_succeeded = False
        direct_status_code = None
        direct_ms = None
        direct_err = None

        try:
            req_start = time.perf_counter()
            response = requests.head(
                test_url,
                proxies={"http": None, "https": None},
                timeout=self.timeout,
                headers={"User-Agent": "UniWiFiManager/1.0"},
                allow_redirects=True,
            )
            direct_ms = max(1, int((time.perf_counter() - req_start) * 1000))
            direct_status_code = response.status_code
            if direct_status_code in (200, 204, 301, 302, 307, 308):
                direct_succeeded = True
        except Exception as e:
            direct_err = str(e)

        total_ms = max(1, int((time.perf_counter() - start_time) * 1000))

        if direct_succeeded:
            return TestResult(
                name=self.name,
                category=self.category,
                status=TestStatus.PASS,
                latency_ms=direct_ms,
                target=test_url,
                detail=f"Direct HTTPS connection succeeded (HTTP {direct_status_code}) in {direct_ms}ms (Campus proxy was unreachable).",
                raw_data={
                    "url": test_url,
                    "direct_ok": True,
                    "direct_status": direct_status_code,
                    "proxy_err": proxy_err,
                },
            )
        else:
            return TestResult(
                name=self.name,
                category=self.category,
                status=TestStatus.TIMEOUT if "timed out" in str(proxy_err).lower() else TestStatus.FAIL,
                latency_ms=total_ms,
                target=test_url,
                detail=f"HTTPS connection to {hostname} failed (Proxy: {proxy_err or 'Error'}; Direct: {direct_err or 'Error'}).",
                error_message=str(proxy_err or direct_err),
                raw_data={"url": test_url, "proxy_err": proxy_err, "direct_err": direct_err},
            )
