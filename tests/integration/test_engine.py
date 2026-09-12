"""
Integration tests for the Diagnostic Engine pipeline and short-circuit logic.
"""

from unittest.mock import MagicMock, patch
import pytest

from src.app.engine.diagnostic_engine import DiagnosticEngineRunner
from src.app.engine.models import (
    ClassificationCode,
    ServiceDefinition,
    TestCategory,
    TestResult,
    TestStatus,
)


def test_engine_full_run_healthy():
    runner = DiagnosticEngineRunner(
        proxy_host="192.168.16.2",
        proxy_port=3128,
        timeout=1.0,
    )

    with patch("src.app.tests_net.network_check.NetworkCheck.run") as mock_net, \
         patch("src.app.tests_net.proxy_check.ProxyCheck.run") as mock_proxy, \
         patch("src.app.tests_net.dns_check.DnsCheck.run") as mock_dns, \
         patch("src.app.tests_net.https_check.HttpsCheck.run") as mock_https, \
         patch("src.app.tests_net.websocket_check.WebSocketCheck.run") as mock_ws, \
         patch("src.app.tests_net.tcp_check.TcpCheck.run") as mock_tcp:

        mock_net.return_value = TestResult("Net", TestCategory.NETWORK, TestStatus.PASS, "Adapter up")
        mock_proxy.return_value = TestResult("Proxy", TestCategory.PROXY, TestStatus.PASS, "Proxy reachable")
        mock_dns.return_value = TestResult("DNS", TestCategory.DNS, TestStatus.PASS, "Resolved hosts")
        mock_https.return_value = TestResult("HTTPS", TestCategory.HTTPS, TestStatus.PASS, "HTTPS 200")
        mock_ws.return_value = TestResult("WS", TestCategory.WEBSOCKET, TestStatus.PASS, "101 Switching")
        mock_tcp.return_value = TestResult("TCP", TestCategory.TCP, TestStatus.PASS, "Ports open")

        run = runner.run_diagnostics()

        assert run.overall_status == "HEALTHY"
        assert run.classification == ClassificationCode.HEALTHY
        assert len(run.results) == 6


def test_engine_short_circuits_on_network_fail():
    runner = DiagnosticEngineRunner(
        proxy_host="192.168.16.2",
        proxy_port=3128,
        timeout=1.0,
    )

    with patch("src.app.tests_net.network_check.NetworkCheck.run") as mock_net:
        mock_net.return_value = TestResult("Net", TestCategory.NETWORK, TestStatus.FAIL, "Adapter down")

        run = runner.run_diagnostics()

        assert run.overall_status == "FAILED"
        assert run.classification == ClassificationCode.LOCAL_OFFLINE
        assert len(run.results) == 6
        # Downstream checks should be SKIPPED
        skipped_checks = [r for r in run.results[1:] if r.status == TestStatus.SKIPPED]
        assert len(skipped_checks) == 5


def test_engine_short_circuits_on_proxy_fail():
    runner = DiagnosticEngineRunner(
        proxy_host="192.168.16.2",
        proxy_port=3128,
        timeout=1.0,
    )

    with patch("src.app.tests_net.network_check.NetworkCheck.run") as mock_net, \
         patch("src.app.tests_net.proxy_check.ProxyCheck.run") as mock_proxy, \
         patch("src.app.tests_net.https_check.HttpsCheck.run") as mock_https, \
         patch("src.app.tests_net.websocket_check.WebSocketCheck.run") as mock_ws:

        mock_net.return_value = TestResult("Net", TestCategory.NETWORK, TestStatus.PASS, "Adapter up")
        mock_proxy.return_value = TestResult("Proxy", TestCategory.PROXY, TestStatus.TIMEOUT, "Proxy timeout")
        mock_https.return_value = TestResult("HTTPS", TestCategory.HTTPS, TestStatus.FAIL, "HTTPS fail")
        mock_ws.return_value = TestResult("WS", TestCategory.WEBSOCKET, TestStatus.FAIL, "WS fail")

        run = runner.run_diagnostics()

        assert run.overall_status == "FAILED"
        assert run.classification == ClassificationCode.PROXY_UNREACHABLE


def test_engine_direct_internet_active_when_proxy_unreachable():
    runner = DiagnosticEngineRunner(
        proxy_host="192.168.16.2",
        proxy_port=3128,
        timeout=1.0,
    )

    with patch("src.app.tests_net.network_check.NetworkCheck.run") as mock_net, \
         patch("src.app.tests_net.proxy_check.ProxyCheck.run") as mock_proxy, \
         patch("src.app.tests_net.https_check.HttpsCheck.run") as mock_https, \
         patch("src.app.tests_net.websocket_check.WebSocketCheck.run") as mock_ws, \
         patch("src.app.tests_net.dns_check.DnsCheck.run") as mock_dns, \
         patch("src.app.tests_net.tcp_check.TcpCheck.run") as mock_tcp:

        mock_net.return_value = TestResult("Net", TestCategory.NETWORK, TestStatus.PASS, "Adapter up")
        mock_proxy.return_value = TestResult("Proxy", TestCategory.PROXY, TestStatus.TIMEOUT, "Proxy timeout")
        mock_dns.return_value = TestResult("DNS", TestCategory.DNS, TestStatus.PASS, "DNS ok")
        mock_https.return_value = TestResult("HTTPS", TestCategory.HTTPS, TestStatus.PASS, "Direct HTTPS 200 ok")
        mock_ws.return_value = TestResult("WS", TestCategory.WEBSOCKET, TestStatus.PASS, "Direct WS ok")
        mock_tcp.return_value = TestResult("TCP", TestCategory.TCP, TestStatus.PASS, "TCP ok")

        run = runner.run_diagnostics()

        assert run.overall_status == "HEALTHY"
        assert run.classification == ClassificationCode.DIRECT_INTERNET_ACTIVE



def test_engine_service_check_included():
    svc = ServiceDefinition(
        id="whatsapp",
        name="WhatsApp Web",
        category="Messaging",
        description="WhatsApp",
        https_hosts=["web.whatsapp.com"],
        ws_hosts=["wss://web.whatsapp.com/ws/chat"],
    )

    runner = DiagnosticEngineRunner(
        proxy_host="192.168.16.2",
        proxy_port=3128,
        timeout=1.0,
        target_service=svc,
    )

    with patch("src.app.tests_net.network_check.NetworkCheck.run") as mock_net, \
         patch("src.app.tests_net.proxy_check.ProxyCheck.run") as mock_proxy, \
         patch("src.app.tests_net.dns_check.DnsCheck.run") as mock_dns, \
         patch("src.app.tests_net.https_check.HttpsCheck.run") as mock_https, \
         patch("src.app.tests_net.websocket_check.WebSocketCheck.run") as mock_ws, \
         patch("src.app.tests_net.tcp_check.TcpCheck.run") as mock_tcp, \
         patch("src.app.tests_net.service_check.ServiceCheck.run") as mock_svc:

        mock_net.return_value = TestResult("Net", TestCategory.NETWORK, TestStatus.PASS, "Adapter up")
        mock_proxy.return_value = TestResult("Proxy", TestCategory.PROXY, TestStatus.PASS, "Proxy reachable")
        mock_dns.return_value = TestResult("DNS", TestCategory.DNS, TestStatus.PASS, "DNS OK")
        mock_https.return_value = TestResult("HTTPS", TestCategory.HTTPS, TestStatus.PASS, "HTTPS OK")
        mock_ws.return_value = TestResult("WS", TestCategory.WEBSOCKET, TestStatus.PASS, "WS OK")
        mock_tcp.return_value = TestResult("TCP", TestCategory.TCP, TestStatus.PASS, "TCP OK")
        mock_svc.return_value = TestResult("Service: WhatsApp", TestCategory.SERVICE, TestStatus.PASS, "WhatsApp OK")

        run = runner.run_diagnostics()

        assert len(run.results) == 7
        assert run.target_service == "WhatsApp Web"
        assert run.overall_status == "HEALTHY"
