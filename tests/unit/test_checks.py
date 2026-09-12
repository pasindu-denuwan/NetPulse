"""
Unit tests for individual diagnostic check modules with mocked networking.
"""

from unittest.mock import MagicMock, patch
import pytest
import socket

from src.app.engine.models import TestCategory, TestStatus
from src.app.tests_net.dns_check import DnsCheck
from src.app.tests_net.https_check import HttpsCheck
from src.app.tests_net.network_check import NetworkCheck
from src.app.tests_net.proxy_check import ProxyCheck
from src.app.tests_net.tcp_check import TcpCheck
from src.app.tests_net.websocket_check import WebSocketCheck


def test_network_check_pass():
    with patch("psutil.net_if_addrs") as mock_addrs, patch("psutil.net_if_stats") as mock_stats:
        addr_mock = MagicMock()
        addr_mock.family = socket.AF_INET
        addr_mock.address = "192.168.1.100"

        stat_mock = MagicMock()
        stat_mock.isup = True
        stat_mock.speed = 1000

        mock_addrs.return_value = {"Wi-Fi": [addr_mock]}
        mock_stats.return_value = {"Wi-Fi": stat_mock}

        checker = NetworkCheck(timeout=1.0)
        res = checker.run("192.168.16.2", 3128)

        assert res.status == TestStatus.PASS
        assert "192.168.1.100" in res.detail


def test_network_check_fail():
    with patch("psutil.net_if_addrs") as mock_addrs, patch("psutil.net_if_stats") as mock_stats:
        mock_addrs.return_value = {}
        mock_stats.return_value = {}

        with patch("socket.socket") as mock_sock:
            mock_sock.return_value.__enter__.return_value.connect.side_effect = OSError("Network down")

            checker = NetworkCheck(timeout=1.0)
            res = checker.run("192.168.16.2", 3128)
            assert res.status == TestStatus.FAIL


def test_proxy_check_success():
    with patch("socket.socket") as mock_sock:
        s_inst = MagicMock()
        mock_sock.return_value = s_inst
        s_inst.recv.return_value = b"HTTP/1.1 200 Connection Established\r\n\r\n"

        checker = ProxyCheck(timeout=1.0)
        res = checker.run("192.168.16.2", 3128)

        assert res.status == TestStatus.PASS
        assert res.category == TestCategory.PROXY


def test_proxy_check_timeout():
    with patch("socket.socket") as mock_sock:
        s_inst = MagicMock()
        mock_sock.return_value = s_inst
        s_inst.connect.side_effect = socket.timeout("timed out")

        checker = ProxyCheck(timeout=1.0)
        res = checker.run("192.168.16.2", 3128)

        assert res.status == TestStatus.TIMEOUT
        assert "timed out" in res.detail


def test_dns_check_success():
    with patch("socket.getaddrinfo") as mock_gai:
        mock_gai.return_value = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("1.1.1.1", 443))]

        checker = DnsCheck(timeout=1.0, target_hosts=["cloudflare.com"])
        res = checker.run("192.168.16.2", 3128)

        assert res.status == TestStatus.PASS
        assert "1.1.1.1" in res.detail


def test_dns_check_gaierror():
    with patch("socket.getaddrinfo") as mock_gai:
        mock_gai.side_effect = socket.gaierror(11001, "getaddrinfo failed")

        checker = DnsCheck(timeout=1.0, target_hosts=["nonexistent-domain.xyz"])
        res = checker.run("192.168.16.2", 3128)

        assert res.status == TestStatus.FAIL
        assert "failed" in res.detail.lower()


def test_https_check_200_pass():
    import requests

    with patch("requests.head") as mock_head:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_head.return_value = mock_resp

        checker = HttpsCheck(timeout=1.0, target_url="https://google.com")
        res = checker.run("192.168.16.2", 3128)

        assert res.status == TestStatus.PASS
        assert "HTTP 200" in res.detail


def test_https_check_403_blocked():
    import requests

    with patch("requests.head") as mock_head:
        mock_resp = MagicMock()
        mock_resp.status_code = 403
        mock_resp.reason = "Forbidden"
        mock_head.return_value = mock_resp

        checker = HttpsCheck(timeout=1.0, target_url="https://restricted-site.com")
        res = checker.run("192.168.16.2", 3128)

        assert res.status == TestStatus.FAIL
        assert "403" in res.detail
        assert res.raw_data.get("is_blocked") is True


def test_https_check_ssl_cert_error():
    import requests

    with patch("requests.head") as mock_head:
        mock_head.side_effect = requests.exceptions.SSLError("CERTIFICATE_VERIFY_FAILED: self signed certificate")

        checker = HttpsCheck(timeout=1.0, target_url="https://inspect.campus.edu")
        res = checker.run("192.168.16.2", 3128)

        assert res.status == TestStatus.FAIL
        assert "Certificate Verification Failed" in res.detail
        assert res.raw_data.get("cert_failed") is True


def test_tcp_check():
    checker = TcpCheck(timeout=1.0, target_ports=[("cloudflare.com", 443)])
    with patch.object(checker, "_test_proxy_tunnel", return_value=(True, 20, "Tunnel established")):
        res = checker.run("192.168.16.2", 3128)
        assert res.status == TestStatus.PASS


def test_websocket_check_pass():
    with patch("socket.socket") as mock_sock, patch("ssl.create_default_context") as mock_ssl:
        s_inst = MagicMock()
        mock_sock.return_value = s_inst
        s_inst.recv.return_value = b"HTTP/1.1 200 Connection Established\r\n\r\n"

        wrapped_sock = MagicMock()
        mock_ssl.return_value.wrap_socket.return_value = wrapped_sock
        wrapped_sock.recv.return_value = b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n\r\n"

        checker = WebSocketCheck(timeout=1.0, target_ws_url="wss://web.whatsapp.com/ws/chat")
        res = checker.run("192.168.16.2", 3128)

        assert res.status == TestStatus.PASS
        assert "handshake successful" in res.detail.lower()

