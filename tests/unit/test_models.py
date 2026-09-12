"""
Unit tests for core data models and serialization.
"""

from src.app.engine.models import (
    ClassificationCode,
    DiagnosticRun,
    ServiceDefinition,
    TestCategory,
    TestResult,
    TestStatus,
)


def test_test_result_serialization():
    tr = TestResult(
        name="DNS Check",
        category=TestCategory.DNS,
        status=TestStatus.PASS,
        detail="Resolved 2 hosts",
        latency_ms=45,
        target="google.com",
    )
    d = tr.to_dict()
    assert d["name"] == "DNS Check"
    assert d["category"] == "DNS"
    assert d["status"] == "PASS"
    assert d["latency_ms"] == 45

    reconstructed = TestResult.from_dict(d)
    assert reconstructed.name == tr.name
    assert reconstructed.category == tr.category
    assert reconstructed.status == tr.status
    assert reconstructed.latency_ms == tr.latency_ms


def test_diagnostic_run_serialization():
    tr1 = TestResult(
        name="Network Adapter",
        category=TestCategory.NETWORK,
        status=TestStatus.PASS,
        detail="Adapter up",
        latency_ms=5,
    )
    tr2 = TestResult(
        name="Proxy Reachability",
        category=TestCategory.PROXY,
        status=TestStatus.PASS,
        detail="Proxy reached",
        latency_ms=12,
    )

    run = DiagnosticRun(
        started_at="2026-09-12T10:00:00",
        finished_at="2026-09-12T10:00:05",
        overall_status="HEALTHY",
        classification=ClassificationCode.HEALTHY,
        classification_title="All Systems Operational",
        summary="Everything is working smoothly.",
        recommendations=["No action needed"],
        it_ticket_snippet="ALL OK",
        target_service="WhatsApp",
        proxy_used="192.168.16.2:3128",
        results=[tr1, tr2],
        run_id=42,
    )

    d = run.to_dict()
    assert d["run_id"] == 42
    assert d["classification"] == "HEALTHY"
    assert len(d["results"]) == 2

    reconstructed = DiagnosticRun.from_dict(d)
    assert reconstructed.run_id == 42
    assert reconstructed.classification == ClassificationCode.HEALTHY
    assert len(reconstructed.results) == 2
    assert reconstructed.results[0].name == "Network Adapter"


def test_service_definition():
    sd = ServiceDefinition(
        id="canvas",
        name="Canvas LMS",
        category="Academic",
        description="LMS portal",
        https_hosts=["canvas.instructure.com"],
        ws_hosts=[],
        tcp_ports=[443],
    )
    d = sd.to_dict()
    assert d["id"] == "canvas"
    assert "canvas.instructure.com" in d["https_hosts"]

    rec = ServiceDefinition.from_dict(d)
    assert rec.name == "Canvas LMS"
    assert rec.tcp_ports == [443]
