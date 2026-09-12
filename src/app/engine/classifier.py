"""
Diagnostic Result Classifier.
Evaluates individual TestResults and determines the precise root cause using an explainable decision tree.
"""

from __future__ import annotations

import logging
from typing import List, Optional, Tuple

from .models import ClassificationCode, DiagnosticRun, TestCategory, TestResult, TestStatus

logger = logging.getLogger("UniWiFiManager.Classifier")


class Classifier:
    """Rule-based decision tree classifier for campus network diagnostics."""

    @classmethod
    def classify(
        cls,
        results: List[TestResult],
        target_service: Optional[str] = None,
        proxy_used: str = "192.168.16.2:3128",
    ) -> Tuple[ClassificationCode, str, str, str, List[str], str]:
        """
        Evaluates test results and returns:
        (classification_code, title, overall_status, summary, recommendations, it_ticket_snippet)
        """
        # Index results by category
        res_by_cat = {r.category: r for r in results}
        net_res = res_by_cat.get(TestCategory.NETWORK)
        proxy_res = res_by_cat.get(TestCategory.PROXY)
        dns_res = res_by_cat.get(TestCategory.DNS)
        https_res = res_by_cat.get(TestCategory.HTTPS)
        ws_res = res_by_cat.get(TestCategory.WEBSOCKET)
        tcp_res = res_by_cat.get(TestCategory.TCP)
        svc_res = res_by_cat.get(TestCategory.SERVICE)

        # Branch 1: Local Network Adapter Down
        if net_res and net_res.status == TestStatus.FAIL:
            code = ClassificationCode.LOCAL_OFFLINE
            title = "Local Network Disconnected (No Wi-Fi/Ethernet Link)"
            status = "FAILED"
            summary = (
                "Your computer is not connected to any active network adapter with IPv4 connectivity. "
                "No tests could be performed beyond the local interface."
            )
            recs = [
                "Ensure Wi-Fi is turned ON in Windows Settings.",
                "Connect to the official University Wi-Fi SSID or plug in your Ethernet cable.",
                "Verify Airplane Mode is turned OFF.",
                "Run Windows Network Diagnostics if your Wi-Fi adapter refuses to connect.",
            ]
            ticket = cls._generate_ticket(code, title, summary, results, proxy_used, target_service)
            return code, title, status, summary, recs, ticket

        # Branch 2: Check if Direct Internet is working even though University Proxy is unreachable (e.g. Home Wi-Fi)
        if proxy_res and proxy_res.status in (TestStatus.FAIL, TestStatus.TIMEOUT):
            dns_ok = dns_res and dns_res.status in (TestStatus.PASS, TestStatus.WARNING)
            https_ok = https_res and https_res.status == TestStatus.PASS

            if dns_ok and https_ok:
                code = ClassificationCode.DIRECT_INTERNET_ACTIVE
                title = "Direct Internet Active (Off-Campus / Home Network)"
                status = "HEALTHY"
                summary = (
                    f"Your Wi-Fi is connected and your internet is fully functional. "
                    f"The university proxy ({proxy_used}) is unreachable because you are on an off-campus or direct network (Home Wi-Fi, hotspot), "
                    "where traffic connects directly without needing the campus proxy. All internet services (including WhatsApp and web) are working."
                )
                recs = [
                    "Your internet connection and apps (like WhatsApp) are operational on this network.",
                    "No university proxy configuration is needed while connected to this Wi-Fi.",
                    "If a specific app fails, ensure its internal proxy setting is disabled ('No Proxy') while at home.",
                    "If you need access to university-only internal portals from home, use the campus VPN.",
                ]
                ticket = cls._generate_ticket(code, title, summary, results, proxy_used, target_service)
                return code, title, status, summary, recs, ticket

            # If both proxy and internet failed
            code = ClassificationCode.PROXY_UNREACHABLE
            title = "University Proxy Unreachable (No Route)"
            status = "FAILED"
            summary = (
                f"Your device has a local network link, but the university proxy at {proxy_used} "
                "could not be reached and direct internet requests also failed."
            )
            recs = [
                "Verify that your Wi-Fi is connected to the campus network, not a mobile hotspot or guest Wi-Fi.",
                "Check if the university requires completing a captive portal sign-in (open http://neverssl.com).",
                f"Confirm the proxy address '{proxy_used}' in Settings matches current IT instructions.",
                "If using a third-party VPN, disable it as it may block campus internal 192.168.x.x routing.",
            ]
            ticket = cls._generate_ticket(code, title, summary, results, proxy_used, target_service)
            return code, title, status, summary, recs, ticket

        # Branch 3: DNS Resolution Failure
        if dns_res and dns_res.status == TestStatus.FAIL:
            code = ClassificationCode.DNS_FAILURE
            title = "Campus DNS Resolution Failure"
            status = "FAILED"
            summary = (
                "The university proxy is reachable, but your computer cannot resolve domain names "
                "to IP addresses through the current DNS resolver."
            )
            recs = [
                "Flush your local Windows DNS cache: open Command Prompt and run `ipconfig /flushdns`.",
                "Ensure DNS settings on your Wi-Fi adapter are set to 'Obtain DNS server address automatically'.",
                "If manual DNS (like 8.8.8.8) was set, switch to DHCP as campus networks frequently block external UDP 53.",
                "Contact IT if multiple campus users report domain resolution errors.",
            ]
            ticket = cls._generate_ticket(code, title, summary, results, proxy_used, target_service)
            return code, title, status, summary, recs, ticket

        # Branch 4: Upstream Internet Connection Down
        if https_res and https_res.status == TestStatus.TIMEOUT:
            code = ClassificationCode.UPSTREAM_INTERNET_DOWN
            title = "Upstream Internet Outage (Proxy OK, ISP/Gateway Down)"
            status = "FAILED"
            summary = (
                f"The proxy at {proxy_used} and DNS are responsive, but HTTPS requests through the proxy "
                "to standard internet hosts timed out. The university's upstream ISP gateway is likely experiencing downtime."
            )
            recs = [
                "The issue is upstream of your device — your local proxy settings are correct.",
                "Wait 5–10 minutes and rerun this diagnostic to see if upstream connectivity recovers.",
                "Escalate the attached IT ticket to campus network operations to investigate ISP gateway status.",
            ]
            ticket = cls._generate_ticket(code, title, summary, results, proxy_used, target_service)
            return code, title, status, summary, recs, ticket

        # Branch 5: TLS / SSL Certificate Error
        if (https_res and "CERTIFICATE_VERIFY_FAILED" in str(https_res.raw_data.get("ssl_error", ""))) or (
            svc_res and "CERTIFICATE_VERIFY_FAILED" in str(svc_res.error_message or "")
        ):
            code = ClassificationCode.TLS_SSL_ERROR
            title = "TLS/SSL Certificate Verification Failure"
            status = "DEGRADED"
            summary = (
                "HTTPS requests connected, but the TLS certificate could not be validated. "
                "This typically happens if the campus network inspects SSL traffic and requires a custom Root CA certificate, "
                "or if system clock/time is out of sync."
            )
            recs = [
                "Check that your Windows date and time are synchronized automatically (Settings → Time & Language).",
                "Verify if your university requires installing a custom campus Root CA certificate in Windows Certificate Store.",
                "Ensure no antivirus web-shield software is intercepting SSL certificates with an untrusted CA.",
            ]
            ticket = cls._generate_ticket(code, title, summary, results, proxy_used, target_service)
            return code, title, status, summary, recs, ticket

        # Branch 6: Service Blocked / Restricted by Policy
        if (
            (https_res and https_res.raw_data.get("is_blocked"))
            or (https_res and https_res.raw_data.get("status_code") == 403)
            or (svc_res and svc_res.status == TestStatus.FAIL and "403" in str(svc_res.error_message or ""))
        ):
            target_name = target_service or (https_res.target if https_res else "Target service")
            code = ClassificationCode.SERVICE_BLOCKED
            title = f"Service Blocked by University Policy ({target_name})"
            status = "DEGRADED"
            summary = (
                f"The university proxy and internet are working, but access to '{target_name}' returned "
                "HTTP 403 Forbidden or a proxy block page. This endpoint is restricted by campus firewall policies."
            )
            recs = [
                f"'{target_name}' is intentionally filtered under campus network policy.",
                "If you need access for academic coursework or research, submit a policy unblock request to IT.",
                "Check if an approved academic alternative (e.g., University LMS, Teams, OneDrive) is provided.",
            ]
            ticket = cls._generate_ticket(code, title, summary, results, proxy_used, target_service)
            return code, title, status, summary, recs, ticket

        # Branch 7: Application-Specific Protocol / WebSocket Limitation
        if (ws_res and ws_res.status == TestStatus.FAIL) or (
            svc_res and svc_res.status == TestStatus.FAIL and "WebSocket" in str(svc_res.error_message or "")
        ):
            target_name = target_service or "Application"
            code = ClassificationCode.APP_SPECIFIC_ISSUE
            title = f"Application Protocol / WebSocket Limitation ({target_name})"
            status = "DEGRADED"
            summary = (
                f"General HTTPS browsing works normally, but WebSocket tunneling or non-standard ports "
                f"required by '{target_name}' are filtered by the university proxy. "
                "This commonly affects WhatsApp Web, Discord gateway, live chat, or real-time sync apps."
            )
            recs = [
                f"The proxy does not forward WebSocket upgrades or non-HTTP ports for '{target_name}'.",
                "Try using the browser-based standard web version instead of the standalone desktop client.",
                "Check if the application has an internal setting to use HTTP polling instead of WebSockets.",
                "Submit the diagnostic report to IT requesting WebSocket CONNECT whitelist for this academic endpoint.",
            ]
            ticket = cls._generate_ticket(code, title, summary, results, proxy_used, target_service)
            return code, title, status, summary, recs, ticket

        # Branch 8: All Healthy
        all_passed_or_warn = all(r.status in (TestStatus.PASS, TestStatus.WARNING, TestStatus.SKIPPED) for r in results)
        any_failed = any(r.status == TestStatus.FAIL for r in results)

        if all_passed_or_warn and not any_failed:
            code = ClassificationCode.HEALTHY
            title = "All Systems Operational"
            status = "HEALTHY"
            summary = (
                f"All connectivity tests (Local Adapter, University Proxy {proxy_used}, DNS, HTTPS, "
                "and WebSockets) succeeded with healthy response times."
            )
            recs = [
                "Your connection through the university proxy is fully operational.",
                "If a specific third-party app (like VS Code, Git, or Spotify) is still failing, check that the app "
                f"is configured to use proxy `{proxy_used}` in its internal preferences.",
                "Ensure your system environment variables (HTTP_PROXY / HTTPS_PROXY) match if required by developer tools.",
            ]
            ticket = cls._generate_ticket(code, title, summary, results, proxy_used, target_service)
            return code, title, status, summary, recs, ticket

        # Branch 9: Unknown / Inconclusive
        code = ClassificationCode.UNKNOWN
        title = "Inconclusive / Mixed Connectivity State"
        status = "DEGRADED"
        summary = (
            "The diagnostic run detected mixed results across network layers. "
            "Review individual test cards below or export the report for IT support."
        )
        recs = [
            "Review the specific red/amber status cards on the dashboard.",
            "Export the detailed PDF or IT Ticket report and attach it to an IT helpdesk ticket.",
        ]
        ticket = cls._generate_ticket(code, title, summary, results, proxy_used, target_service)
        return code, title, status, summary, recs, ticket

    @staticmethod
    def _generate_ticket(
        code: ClassificationCode,
        title: str,
        summary: str,
        results: List[TestResult],
        proxy_used: str,
        target_service: Optional[str] = None,
    ) -> str:
        """Constructs a clean Markdown/Plaintext IT Support Ticket snippet."""
        lines = [
            "============================================================",
            "CAMPUS IT CONNECTIVITY DIAGNOSTIC REPORT",
            "============================================================",
            f"Diagnosis:      {title}",
            f"Classification: {code.value}",
            f"Approved Proxy: {proxy_used}",
            f"Target Service: {target_service or 'General Internet Diagnostic'}",
            "",
            "SUMMARY:",
            summary,
            "",
            "TEST EVIDENCE & METRICS:",
        ]
        for r in results:
            lat = f"{r.latency_ms}ms" if r.latency_ms is not None else "N/A"
            lines.append(f"• [{r.status.value:<7}] {r.name:<30} (Latency: {lat})")
            if r.detail:
                lines.append(f"    Detail: {r.detail}")
            if r.error_message:
                lines.append(f"    Error:  {r.error_message}")

        lines.extend([
            "",
            "ENVIRONMENT METADATA:",
            "• Client Tool: UniWiFiManager v1.0.0 (Windows Native)",
            "• Scope: Non-bypass compliance testing (Diagnostic Probes Only)",
            "============================================================",
        ])
        return "\n".join(lines)
