"""
Table-driven unit tests verifying every decision branch of the Classifier.
"""

from src.app.engine.classifier import Classifier
from src.app.engine.models import (
    ClassificationCode,
    TestCategory,
    TestResult,
    TestStatus,
)


def _make_result(category: TestCategory, status: TestStatus, **kwargs) -> TestResult:
    return TestResult(
        name=category.value,
        category=category,
        status=status,
        detail=f"Detail for {category.value}",
        latency_ms=10,
        **kwargs,
    )


def test_branch_1_local_offline():
    results = [
        _make_result(TestCategory.NETWORK, TestStatus.FAIL, error_message="No adapter"),
        _make_result(TestCategory.PROXY, TestStatus.SKIPPED),
        _make_result(TestCategory.DNS, TestStatus.SKIPPED),
    ]
    code, title, status, summary, recs, ticket, what_means, steps = Classifier.classify(results)
    assert code == ClassificationCode.LOCAL_OFFLINE
    assert status == "FAILED"
    assert "No active network adapter" in summary or "not connected" in summary
    assert len(recs) > 0
    assert len(steps) > 0
    assert "What Failed" in what_means
    assert "CAMPUS IT CONNECTIVITY DIAGNOSTIC REPORT" in ticket


def test_branch_2_proxy_unreachable_fail():
    results = [
        _make_result(TestCategory.NETWORK, TestStatus.PASS),
        _make_result(TestCategory.PROXY, TestStatus.FAIL, error_message="Connection refused"),
        _make_result(TestCategory.DNS, TestStatus.SKIPPED),
    ]
    code, title, status, summary, recs, ticket, what_means, steps = Classifier.classify(results, proxy_used="192.168.16.2:3128")
    assert code == ClassificationCode.PROXY_UNREACHABLE
    assert status == "FAILED"
    assert "192.168.16.2:3128" in summary
    assert "What Failed" in what_means


def test_branch_2_proxy_unreachable_timeout():
    results = [
        _make_result(TestCategory.NETWORK, TestStatus.PASS),
        _make_result(TestCategory.PROXY, TestStatus.TIMEOUT),
    ]
    code, title, status, summary, recs, ticket, what_means, steps = Classifier.classify(results)
    assert code == ClassificationCode.PROXY_UNREACHABLE
    assert status == "FAILED"


def test_branch_3_dns_failure():
    results = [
        _make_result(TestCategory.NETWORK, TestStatus.PASS),
        _make_result(TestCategory.PROXY, TestStatus.PASS),
        _make_result(TestCategory.DNS, TestStatus.FAIL, error_message="gaierror"),
        _make_result(TestCategory.HTTPS, TestStatus.SKIPPED),
    ]
    code, title, status, summary, recs, ticket, what_means, steps = Classifier.classify(results)
    assert code == ClassificationCode.DNS_FAILURE
    assert status == "FAILED"
    assert any("flushdns" in r for r in steps)


def test_branch_4_upstream_internet_down():
    results = [
        _make_result(TestCategory.NETWORK, TestStatus.PASS),
        _make_result(TestCategory.PROXY, TestStatus.PASS),
        _make_result(TestCategory.DNS, TestStatus.PASS),
        _make_result(TestCategory.HTTPS, TestStatus.TIMEOUT, error_message="Gateway timeout"),
    ]
    code, title, status, summary, recs, ticket, what_means, steps = Classifier.classify(results)
    assert code == ClassificationCode.UPSTREAM_INTERNET_DOWN
    assert status == "FAILED"
    assert "upstream" in summary.lower() or "isp" in summary.lower()


def test_branch_5_tls_ssl_error():
    results = [
        _make_result(TestCategory.NETWORK, TestStatus.PASS),
        _make_result(TestCategory.PROXY, TestStatus.PASS),
        _make_result(TestCategory.DNS, TestStatus.PASS),
        _make_result(
            TestCategory.HTTPS,
            TestStatus.FAIL,
            error_message="SSL: CERTIFICATE_VERIFY_FAILED",
            raw_data={"ssl_error": "CERTIFICATE_VERIFY_FAILED", "cert_failed": True},
        ),
    ]
    code, title, status, summary, recs, ticket, what_means, steps = Classifier.classify(results, target_service="Canvas")
    assert code == ClassificationCode.TLS_SSL_ERROR
    assert status == "WARNING"
    assert any("Root CA" in r or "certificate" in r.lower() for r in steps)


def test_branch_6_service_blocked_403():
    results = [
        _make_result(TestCategory.NETWORK, TestStatus.PASS),
        _make_result(TestCategory.PROXY, TestStatus.PASS),
        _make_result(TestCategory.DNS, TestStatus.PASS),
        _make_result(
            TestCategory.HTTPS,
            TestStatus.FAIL,
            target="https://blocked-site.com",
            raw_data={"is_blocked": True, "status_code": 403},
        ),
    ]
    code, title, status, summary, recs, ticket, what_means, steps = Classifier.classify(results, target_service="BlockedSite")
    assert code == ClassificationCode.SERVICE_BLOCKED
    assert status == "WARNING"
    assert "BlockedSite" in title
    assert "403" in summary or "restricted" in summary


def test_branch_7_app_specific_websocket_issue():
    results = [
        _make_result(TestCategory.NETWORK, TestStatus.PASS),
        _make_result(TestCategory.PROXY, TestStatus.PASS),
        _make_result(TestCategory.DNS, TestStatus.PASS),
        _make_result(TestCategory.HTTPS, TestStatus.PASS),
        _make_result(TestCategory.WEBSOCKET, TestStatus.FAIL, error_message="Proxy rejected WebSocket tunnel"),
    ]
    code, title, status, summary, recs, ticket, what_means, steps = Classifier.classify(results, target_service="WhatsApp Web")
    assert code == ClassificationCode.APP_SPECIFIC_ISSUE
    assert status == "WARNING"
    assert "WebSocket" in summary


def test_branch_8_all_healthy():
    results = [
        _make_result(TestCategory.NETWORK, TestStatus.PASS),
        _make_result(TestCategory.PROXY, TestStatus.PASS),
        _make_result(TestCategory.DNS, TestStatus.PASS),
        _make_result(TestCategory.HTTPS, TestStatus.PASS),
        _make_result(TestCategory.WEBSOCKET, TestStatus.PASS),
        _make_result(TestCategory.TCP, TestStatus.PASS),
    ]
    code, title, status, summary, recs, ticket, what_means, steps = Classifier.classify(results)
    assert code == ClassificationCode.HEALTHY
    assert status == "HEALTHY"
    assert "fully operational" in summary.lower() or "operational" in title.lower()

