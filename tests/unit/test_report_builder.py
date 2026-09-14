"""
Unit tests for ReportBuilder (JSON, Text, and PDF generation).
"""

import json

from src.app.engine.models import (
    ClassificationCode,
    DiagnosticRun,
    TestCategory,
    TestResult,
    TestStatus,
)
from src.app.report.report_builder import ReportBuilder


def _sample_run() -> DiagnosticRun:
    tr1 = TestResult(
        name="Local Network Adapter",
        category=TestCategory.NETWORK,
        status=TestStatus.PASS,
        latency_ms=2,
        detail="Ethernet connected",
    )
    tr2 = TestResult(
        name="University Proxy",
        category=TestCategory.PROXY,
        status=TestStatus.PASS,
        latency_ms=8,
        detail="TCP connected",
    )
    tr3 = TestResult(
        name="HTTPS & TLS",
        category=TestCategory.HTTPS,
        status=TestStatus.FAIL,
        latency_ms=120,
        detail="HTTP 403 Forbidden received",
        error_message="HTTP 403 Forbidden",
        target="https://blocked.example.com",
    )

    return DiagnosticRun(
        started_at="2026-09-12T14:30:00",
        finished_at="2026-09-12T14:30:04",
        overall_status="DEGRADED",
        classification=ClassificationCode.SERVICE_BLOCKED,
        classification_title="Service Blocked by University Policy",
        summary="Access to the requested endpoint was rejected by the university proxy with HTTP 403.",
        recommendations=["Contact IT for academic unblock request"],
        it_ticket_snippet="CAMPUS IT TICKET REPORT - BLOCKED",
        target_service="ResearchPortal",
        proxy_used="192.168.16.2:3128",
        results=[tr1, tr2, tr3],
        run_id=101,
    )


def test_build_json_report(tmp_path):
    run = _sample_run()
    json_path = tmp_path / "report.json"
    ReportBuilder.build_json_report(run, json_path)

    assert json_path.exists()
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["run_id"] == 101
    assert data["classification"] == "SERVICE_BLOCKED"
    assert len(data["results"]) == 3


def test_build_text_report(tmp_path):
    run = _sample_run()
    txt_path = tmp_path / "ticket.txt"
    out = ReportBuilder.build_text_report(run, txt_path)

    assert txt_path.exists()
    assert "CAMPUS IT TICKET REPORT" in out


def test_build_pdf_report(tmp_path):
    run = _sample_run()
    pdf_path = tmp_path / "report.pdf"
    result_path = ReportBuilder.build_pdf_report(run, pdf_path)

    assert result_path.exists()
    # Check that PDF has non-zero size
    assert result_path.stat().st_size > 1000


def test_build_comparison_report(tmp_path):
    from src.app.engine.models import DiagnosticComparison, TestComparisonItem

    item1 = TestComparisonItem(
        name="Local Network Adapter",
        category="NETWORK",
        status1="Healthy",
        status2="Healthy",
        latency1=5,
        latency2=4,
        latency_delta_ms=-1,
        change_type="STILL_HEALTHY",
        change_label="Operational",
        note="Ethernet adapter up",
    )
    item2 = TestComparisonItem(
        name="HTTPS & TLS",
        category="HTTPS",
        status1="Failed",
        status2="Healthy",
        latency1=500,
        latency2=65,
        latency_delta_ms=-435,
        change_type="RESOLVED",
        change_label="Resolved (Fixed)",
        note="HTTP 200 OK",
    )
    comp = DiagnosticComparison(
        run1_id=100,
        run2_id=101,
        run1_timestamp="2026-09-12T10:00:00",
        run2_timestamp="2026-09-12T14:30:00",
        run1_status="Failed",
        run2_status="Healthy",
        run1_title="Service Blocked",
        run2_title="All Systems Operational",
        overall_change="IMPROVED",
        summary="Status improved from Failed to Healthy. Resolved 1 issue(s).",
        test_items=[item1, item2],
        resolved_issues=["HTTPS & TLS: Resolved from Failed -> Healthy."],
        new_issues=[],
    )

    txt_path = tmp_path / "comparison.txt"
    res = ReportBuilder.build_comparison_report(comp, txt_path)
    assert txt_path.exists()
    assert len(res) > 50
    assert "DIAGNOSTIC COMPARISON REPORT" in res

    txt = ReportBuilder.build_comparison_text(comp)
    assert "DIAGNOSTIC COMPARISON REPORT" in txt
    assert "Run 1 (Baseline): #100" in txt
    assert "Run 2 (Latest):   #101" in txt
    assert "RESOLVED ISSUES" in txt

