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
    ) -> Tuple[ClassificationCode, str, str, str, List[str], str, str, List[str]]:
        """
        Evaluates test results and returns:
        (classification_code, title, overall_status, summary, recommendations, it_ticket_snippet, what_failed_and_means, troubleshooting_steps)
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
            what_means = (
                "• What Failed: Local Network Adapter IPv4 Link.\n"
                "• What This Means: Your computer's network adapter does not have an active IP address or connection to any router. "
                "All network and internet communication is physically severed before reaching the university proxy or external web."
            )
            steps = [
                "Step 1: Check your Windows Wi-Fi or Ethernet switch and make sure Airplane Mode is turned OFF.",
                "Step 2: Connect to the official University Wi-Fi network (SSID) or plug in your Ethernet cable securely.",
                "Step 3: Open Windows Network Settings (ms-settings:network) and verify your adapter shows 'Connected'.",
                "Step 4: If the adapter refuses to connect, run the Windows Network Troubleshooter or restart your Wi-Fi adapter.",
            ]
            recs = steps
            ticket = cls._generate_ticket(code, title, status, summary, what_means, steps, results, proxy_used, target_service)
            return code, title, status, summary, recs, ticket, what_means, steps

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
                what_means = (
                    f"• What Was Detected: Direct Internet connection is active. University proxy ({proxy_used}) is not reachable because you are off-campus.\n"
                    "• What This Means: Your device has healthy, working internet access (DNS, HTTPS, WebSockets). The campus proxy is not needed on home/mobile networks."
                )
                steps = [
                    "Step 1: Your internet connection and apps (like WhatsApp) are operational on this network.",
                    "Step 2: No university proxy configuration is needed while connected to this Wi-Fi.",
                    "Step 3: If a specific app (like Git or VS Code) fails, ensure its internal proxy setting is disabled ('No Proxy') while at home.",
                    "Step 4: If you need access to university-only internal portals from home, use the campus VPN.",
                ]
                recs = steps
                ticket = cls._generate_ticket(code, title, status, summary, what_means, steps, results, proxy_used, target_service)
                return code, title, status, summary, recs, ticket, what_means, steps

            # If both proxy and internet failed
            code = ClassificationCode.PROXY_UNREACHABLE
            title = "University Proxy Unreachable (No Route)"
            status = "FAILED"
            summary = (
                f"Your device has a local network link, but the university proxy at {proxy_used} "
                "could not be reached and direct internet requests also failed."
            )
            what_means = (
                f"• What Failed: University Proxy Reachability (TCP connection to {proxy_used} refused or timed out).\n"
                "• What This Means: Your device is connected to a local Wi-Fi router, but cannot route packets to the university proxy server. "
                "Because all campus internet traffic must pass through this proxy, no external websites or apps can load."
            )
            steps = [
                "Step 1: Verify that your Wi-Fi is connected to the official University network, not a mobile hotspot or guest Wi-Fi.",
                "Step 2: Check if the university requires completing a captive portal sign-in (open http://neverssl.com in your browser).",
                f"Step 3: Confirm the proxy address '{proxy_used}' in Settings matches current IT instructions.",
                "Step 4: If using a third-party VPN, disable it as it may block campus internal 192.168.x.x routing.",
                "Step 5: If the issue persists, submit the generated IT Support Ticket to Campus IT Helpdesk.",
            ]
            recs = steps
            ticket = cls._generate_ticket(code, title, status, summary, what_means, steps, results, proxy_used, target_service)
            return code, title, status, summary, recs, ticket, what_means, steps

        # Branch 3: DNS Resolution Failure
        if dns_res and dns_res.status == TestStatus.FAIL:
            code = ClassificationCode.DNS_FAILURE
            title = "Campus DNS Resolution Failure"
            status = "FAILED"
            summary = (
                "The university proxy is reachable, but your computer cannot resolve domain names "
                "to IP addresses through the current DNS resolver."
            )
            what_means = (
                "• What Failed: DNS Domain Name Resolution (getaddrinfo / resolver probe).\n"
                "• What This Means: Your computer cannot translate human-readable domain names (like canvas.instructure.com or google.com) into numerical IP addresses. "
                "Without working DNS, your browser cannot locate web servers."
            )
            steps = [
                "Step 1: Flush your local Windows DNS cache: Open Command Prompt and run `ipconfig /flushdns`.",
                "Step 2: Ensure DNS settings on your Wi-Fi adapter are set to 'Obtain DNS server address automatically' (DHCP).",
                "Step 3: If manual DNS (like 8.8.8.8) was set, switch to DHCP as campus networks frequently block external UDP 53.",
                "Step 4: Restart your network adapter by turning Wi-Fi OFF and ON.",
                "Step 5: Contact IT if multiple campus users report domain resolution errors.",
            ]
            recs = steps
            ticket = cls._generate_ticket(code, title, status, summary, what_means, steps, results, proxy_used, target_service)
            return code, title, status, summary, recs, ticket, what_means, steps

        # Branch 4: Upstream Internet Connection Down
        if https_res and https_res.status == TestStatus.TIMEOUT:
            code = ClassificationCode.UPSTREAM_INTERNET_DOWN
            title = "Upstream Internet Outage (Proxy OK, ISP/Gateway Down)"
            status = "FAILED"
            summary = (
                f"The proxy at {proxy_used} and DNS are responsive, but HTTPS requests through the proxy "
                "to standard internet hosts timed out. The university's upstream ISP gateway is likely experiencing downtime."
            )
            what_means = (
                f"• What Failed: Upstream Internet Gateway (HTTPS requests through proxy {proxy_used} timed out).\n"
                "• What This Means: Your local Wi-Fi connection and the campus proxy server are healthy, but the university's upstream internet service provider (ISP) "
                "or perimeter firewall is offline. The issue is on the university network infrastructure, not your laptop."
            )
            steps = [
                "Step 1: Local proxy settings are correct — no configuration changes are required on your device.",
                "Step 2: Wait 5–10 minutes and rerun this diagnostic to see if upstream connectivity recovers.",
                "Step 3: Check university IT service status dashboards or announcement channels for known network outages.",
                "Step 4: Escalate the attached IT ticket to campus network operations to investigate ISP gateway status.",
            ]
            recs = steps
            ticket = cls._generate_ticket(code, title, status, summary, what_means, steps, results, proxy_used, target_service)
            return code, title, status, summary, recs, ticket, what_means, steps

        # Branch 5: TLS / SSL Certificate Error
        if (https_res and "CERTIFICATE_VERIFY_FAILED" in str(https_res.raw_data.get("ssl_error", ""))) or (
            svc_res and "CERTIFICATE_VERIFY_FAILED" in str(svc_res.error_message or "")
        ):
            code = ClassificationCode.TLS_SSL_ERROR
            title = "TLS/SSL Certificate Verification Failure"
            status = "WARNING"
            summary = (
                "HTTPS requests connected, but the TLS certificate could not be validated. "
                "This typically happens if the campus network inspects SSL traffic and requires a custom Root CA certificate, "
                "or if system clock/time is out of sync."
            )
            what_means = (
                "• What Failed: TLS Handshake / SSL Certificate Verification (CERTIFICATE_VERIFY_FAILED).\n"
                "• What This Means: The encrypted connection between your device and the destination server was flagged as untrusted. "
                "This usually means the university firewall is performing Deep Packet Inspection (DPI) and your system is missing the university's custom Root CA certificate, "
                "or your computer's system clock is inaccurate."
            )
            steps = [
                "Step 1: Check that your Windows date and time are synchronized automatically (Settings → Time & Language).",
                "Step 2: Verify if your university requires installing a custom campus Root CA certificate in Windows Certificate Store.",
                "Step 3: Ensure no antivirus web-shield software is intercepting SSL certificates with an untrusted CA.",
                "Step 4: If using developer tools (Git, Python, Node.js), configure them to recognize the campus CA bundle.",
            ]
            recs = steps
            ticket = cls._generate_ticket(code, title, status, summary, what_means, steps, results, proxy_used, target_service)
            return code, title, status, summary, recs, ticket, what_means, steps

        # Branch 6: Service Blocked / Restricted by Policy
        if (
            (https_res and https_res.raw_data.get("is_blocked"))
            or (https_res and https_res.raw_data.get("status_code") == 403)
            or (svc_res and svc_res.status == TestStatus.FAIL and "403" in str(svc_res.error_message or ""))
        ):
            target_name = target_service or (https_res.target if https_res else "Target service")
            code = ClassificationCode.SERVICE_BLOCKED
            title = f"Service Blocked by University Policy ({target_name})"
            status = "WARNING"
            summary = (
                f"The university proxy and internet are working, but access to '{target_name}' returned "
                "HTTP 403 Forbidden or a proxy block page. This endpoint is restricted by campus firewall policies."
            )
            what_means = (
                f"• What Failed: Policy Authorization (HTTP 403 Forbidden / Proxy Access Denied for '{target_name}').\n"
                "• What This Means: Your network connection is healthy, but the university's content filtering firewall has intentionally restricted access "
                "to this specific domain or category under acceptable use policy."
            )
            steps = [
                f"Step 1: Note that '{target_name}' is intentionally filtered under campus network policy.",
                "Step 2: Check if an approved academic alternative (e.g., University LMS, Teams, OneDrive) is provided.",
                "Step 3: If you need access for academic coursework or research, submit a policy unblock request to IT.",
                "Step 4: Provide course details, instructor endorsement, and the exact domain required when contacting IT.",
            ]
            recs = steps
            ticket = cls._generate_ticket(code, title, status, summary, what_means, steps, results, proxy_used, target_service)
            return code, title, status, summary, recs, ticket, what_means, steps

        # Branch 7: Application-Specific Protocol / WebSocket Limitation
        if (ws_res and ws_res.status == TestStatus.FAIL) or (
            svc_res and svc_res.status == TestStatus.FAIL and "WebSocket" in str(svc_res.error_message or "")
        ):
            target_name = target_service or "Application"
            code = ClassificationCode.APP_SPECIFIC_ISSUE
            title = f"Application Protocol / WebSocket Limitation ({target_name})"
            status = "WARNING"
            summary = (
                f"General HTTPS browsing works normally, but WebSocket tunneling or non-standard ports "
                f"required by '{target_name}' are filtered by the university proxy. "
                "This commonly affects WhatsApp Web, Discord gateway, live chat, or real-time sync apps."
            )
            what_means = (
                f"• What Failed: WebSocket Upgrade Handshake (WSS) or Non-HTTP Port Reachability for '{target_name}'.\n"
                "• What This Means: Web browsing works, but the university proxy blocks HTTP 'Upgrade: websocket' headers or non-standard TCP ports "
                "(e.g. 5222 for WhatsApp, 22 for Git SSH). Real-time message synchronization or live streaming will fail to connect."
            )
            steps = [
                f"Step 1: Try using the browser-based standard web version (e.g., https://web.whatsapp.com) instead of the standalone desktop client.",
                "Step 2: For Git/GitHub, switch remote URL from SSH (`git@github.com:...`) to HTTPS (`https://github.com/...`) which routes through proxy port 443.",
                "Step 3: Check if the application has an internal setting to use HTTP polling instead of WebSockets.",
                "Step 4: Submit the diagnostic report to IT requesting WebSocket CONNECT whitelist for this academic endpoint.",
            ]
            recs = steps
            ticket = cls._generate_ticket(code, title, status, summary, what_means, steps, results, proxy_used, target_service)
            return code, title, status, summary, recs, ticket, what_means, steps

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
            what_means = (
                "• What Was Tested: Complete 6-Layer Diagnostic Suite (Network, Proxy, DNS, HTTPS, WebSockets, TCP).\n"
                "• What This Means: All network layers are healthy and operating normally. No connectivity bottlenecks or firewall restrictions were detected on the university proxy."
            )
            steps = [
                "Step 1: Your connection through the university proxy is fully operational.",
                f"Step 2: If a specific third-party app (like VS Code, Git, or Spotify) is still failing, check that the app is configured to use proxy `{proxy_used}` in its internal preferences.",
                "Step 3: Ensure your system environment variables (HTTP_PROXY / HTTPS_PROXY) match if required by developer tools.",
                "Step 4: If an app has its own proxy settings (e.g. Spotify, Telegram), set proxy type to HTTP and host to `{proxy_used}`.",
            ]
            recs = steps
            ticket = cls._generate_ticket(code, title, status, summary, what_means, steps, results, proxy_used, target_service)
            return code, title, status, summary, recs, ticket, what_means, steps

        # Branch 9: Unknown / Inconclusive
        code = ClassificationCode.UNKNOWN
        title = "Inconclusive / Mixed Connectivity State"
        status = "WARNING"
        summary = (
            "The diagnostic run detected mixed results across network layers. "
            "Review individual test cards below or export the report for IT support."
        )
        what_means = (
            "• What Was Detected: Mixed diagnostic responses across network layers.\n"
            "• What This Means: Some tests succeeded while others returned intermittent or unexpected results. The connection may be unstable or experiencing packet loss."
        )
        steps = [
            "Step 1: Review the specific red/amber status cards on the dashboard.",
            "Step 2: Disconnect and reconnect to the Wi-Fi network to refresh your DHCP lease.",
            "Step 3: Rerun the full diagnostic in 1–2 minutes to verify if the issue was momentary.",
            "Step 4: Export the detailed PDF or IT Ticket report and attach it to an IT helpdesk ticket.",
        ]
        recs = steps
        ticket = cls._generate_ticket(code, title, status, summary, what_means, steps, results, proxy_used, target_service)
        return code, title, status, summary, recs, ticket, what_means, steps

    @staticmethod
    def _generate_ticket(
        code: ClassificationCode,
        title: str,
        status: str,
        summary: str,
        what_means: str,
        steps: List[str],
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
            f"Overall Status: {status}",
            f"Classification: {code.value}",
            f"Approved Proxy: {proxy_used}",
            f"Target Scope:   {target_service or 'General Internet Diagnostic'}",
            "",
            "SUMMARY:",
            summary,
            "",
            "DIAGNOSTIC BREAKDOWN (WHAT FAILED & WHAT IT MEANS):",
            what_means,
            "",
            "RECOMMENDED TROUBLESHOOTING STEPS ATTEMPTED:",
        ]
        for step in steps:
            lines.append(f"• {step}")

        lines.extend([
            "",
            "TEST EVIDENCE & METRICS:",
        ])
        for r in results:
            lat = f"{r.latency_ms}ms" if r.latency_ms is not None else "N/A"
            lines.append(f"• [{r.display_status:<7}] {r.name:<30} (Latency: {lat})")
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
