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


def test_display_status_and_educational_fields():
    # TestStatus display_name
    assert TestStatus.PASS.display_name == "Healthy"
    assert TestStatus.WARNING.display_name == "Warning"
    assert TestStatus.FAIL.display_name == "Failed"
    assert TestStatus.TIMEOUT.display_name == "Failed"
    assert TestStatus.SKIPPED.display_name == "Skipped"

    # TestResult with educational fields
    tr = TestResult(
        name="HTTPS Connectivity",
        category=TestCategory.HTTPS,
        status=TestStatus.FAIL,
        detail="HTTP 403 Forbidden",
        what_it_means="The proxy received the request but rejected access to this domain.",
        troubleshooting_next_step="Request domain unblock from campus IT helpdesk.",
    )
    assert tr.display_status == "Failed"
    d = tr.to_dict()
    assert d["display_status"] == "Failed"
    assert d["what_it_means"] == "The proxy received the request but rejected access to this domain."
    assert d["troubleshooting_next_step"] == "Request domain unblock from campus IT helpdesk."

    reconstructed = TestResult.from_dict(d)
    assert reconstructed.what_it_means == tr.what_it_means
    assert reconstructed.troubleshooting_next_step == tr.troubleshooting_next_step

    # DiagnosticRun display_status & troubleshooting_steps
    run = DiagnosticRun(
        started_at="2026-09-12T10:00:00",
        finished_at="2026-09-12T10:00:05",
        overall_status="FAILED",
        classification=ClassificationCode.SERVICE_BLOCKED,
        classification_title="Domain Blocked by Proxy",
        summary="Service is blocked.",
        what_failed_and_means="The proxy actively filtered this domain.",
        troubleshooting_steps=["Step 1: Check proxy logs", "Step 2: Contact IT"],
        proxy_used="192.168.16.2:3128",
        results=[tr],
    )
    assert run.display_status == "Failed"
    run_dict = run.to_dict()
    assert run_dict["display_status"] == "Failed"
    assert run_dict["what_failed_and_means"] == "The proxy actively filtered this domain."
    assert len(run_dict["troubleshooting_steps"]) == 2

    run_rec = DiagnosticRun.from_dict(run_dict)
    assert run_rec.what_failed_and_means == run.what_failed_and_means
    assert run_rec.troubleshooting_steps == run.troubleshooting_steps


def test_diagnostic_comparison_model():
    from src.app.engine.models import DiagnosticComparison, TestComparisonItem

    item = TestComparisonItem(
        name="HTTPS Connectivity",
        category="HTTPS",
        status1="Failed",
        status2="Healthy",
        latency1=450,
        latency2=65,
        latency_delta_ms=-385,
        change_type="RESOLVED",
        change_label="Resolved (Fixed)",
        note="Now connecting cleanly",
    )
    comp = DiagnosticComparison(
        run1_id=1,
        run2_id=2,
        run1_timestamp="2026-09-12T10:00:00",
        run2_timestamp="2026-09-12T11:00:00",
        run1_status="Failed",
        run2_status="Healthy",
        run1_title="Service Blocked",
        run2_title="All Systems Operational",
        overall_change="IMPROVED",
        summary="Status improved from Failed to Healthy. Resolved 1 issue(s).",
        test_items=[item],
        resolved_issues=["HTTPS Connectivity: Resolved from Failed -> Healthy."],
        new_issues=[],
    )

    d = comp.to_dict()
    assert d["run1_id"] == 1
    assert d["run2_id"] == 2
    assert d["run1_status"] == "Failed"
    assert d["run2_status"] == "Healthy"
    assert len(d["test_items"]) == 1
    assert d["test_items"][0]["change_type"] == "RESOLVED"
    assert len(d["resolved_issues"]) == 1


