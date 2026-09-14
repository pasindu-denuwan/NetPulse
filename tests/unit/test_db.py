"""
Unit tests for SQLite DatabaseManager CRUD operations.
"""

from src.app.data.db import DatabaseManager
from src.app.engine.models import (
    ClassificationCode,
    DiagnosticRun,
    TestCategory,
    TestResult,
    TestStatus,
)


def test_db_save_and_retrieve_run(tmp_path):
    db_file = tmp_path / "test_history.db"
    db = DatabaseManager(db_path=db_file)

    tr = TestResult(
        name="Proxy Reachability",
        category=TestCategory.PROXY,
        status=TestStatus.PASS,
        latency_ms=15,
        detail="Connected successfully",
        target="192.168.16.2:3128",
    )

    run = DiagnosticRun(
        started_at="2026-09-12T12:00:00",
        finished_at="2026-09-12T12:00:03",
        overall_status="HEALTHY",
        classification=ClassificationCode.HEALTHY,
        classification_title="Operational",
        summary="All good",
        recommendations=["Check app settings"],
        it_ticket_snippet="IT TICKET",
        proxy_used="192.168.16.2:3128",
        results=[tr],
    )

    run_id = db.save_diagnostic_run(run)
    assert run_id > 0

    history = db.get_history()
    assert len(history) == 1
    fetched = history[0]
    assert fetched.run_id == run_id
    assert fetched.classification == ClassificationCode.HEALTHY
    assert len(fetched.results) == 1
    assert fetched.results[0].name == "Proxy Reachability"


def test_db_get_run_by_id_and_delete(tmp_path):
    db_file = tmp_path / "test_history.db"
    db = DatabaseManager(db_path=db_file)

    run = DiagnosticRun(
        started_at="2026-09-12T12:00:00",
        finished_at="2026-09-12T12:00:03",
        overall_status="FAILED",
        classification=ClassificationCode.PROXY_UNREACHABLE,
        classification_title="Proxy Unreachable",
        summary="Proxy down",
        proxy_used="192.168.16.2:3128",
        results=[],
    )

    run_id = db.save_diagnostic_run(run)
    fetched = db.get_run_by_id(run_id)
    assert fetched is not None
    assert fetched.classification == ClassificationCode.PROXY_UNREACHABLE

    # Delete
    deleted = db.delete_run(run_id)
    assert deleted is True
    assert db.get_run_by_id(run_id) is None
    assert len(db.get_history()) == 0


def test_db_compare_runs(tmp_path):
    db_file = tmp_path / "test_history.db"
    db = DatabaseManager(db_path=db_file)

    # Run 1: Failed HTTPS
    r1_test1 = TestResult(
        name="Network Adapter",
        category=TestCategory.NETWORK,
        status=TestStatus.PASS,
        detail="Ethernet adapter up",
        latency_ms=10,
    )
    r1_test2 = TestResult(
        name="HTTPS Connectivity",
        category=TestCategory.HTTPS,
        status=TestStatus.FAIL,
        detail="Connection timed out",
        latency_ms=500,
        error_message="Connection timed out",
    )
    run1 = DiagnosticRun(
        started_at="2026-09-12T10:00:00",
        finished_at="2026-09-12T10:00:05",
        overall_status="FAILED",
        classification=ClassificationCode.UPSTREAM_INTERNET_DOWN,
        classification_title="Upstream Internet Down",
        summary="Internet unreachable",
        proxy_used="192.168.16.2:3128",
        results=[r1_test1, r1_test2],
    )
    id1 = db.save_diagnostic_run(run1)

    # Run 2: Healthy, HTTPS resolved
    r2_test1 = TestResult(
        name="Network Adapter",
        category=TestCategory.NETWORK,
        status=TestStatus.PASS,
        detail="Ethernet adapter up",
        latency_ms=8,
    )
    r2_test2 = TestResult(
        name="HTTPS Connectivity",
        category=TestCategory.HTTPS,
        status=TestStatus.PASS,
        detail="Connected successfully",
        latency_ms=60,
    )
    run2 = DiagnosticRun(
        started_at="2026-09-12T11:00:00",
        finished_at="2026-09-12T11:00:03",
        overall_status="HEALTHY",
        classification=ClassificationCode.HEALTHY,
        classification_title="Operational",
        summary="All good",
        proxy_used="192.168.16.2:3128",
        results=[r2_test1, r2_test2],
    )
    id2 = db.save_diagnostic_run(run2)

    comp = db.compare_runs(id1, id2)
    assert comp is not None
    assert comp.run1_id == id1
    assert comp.run2_id == id2
    assert comp.run1_status == "Failed"
    assert comp.run2_status == "Healthy"
    assert len(comp.resolved_issues) >= 1
    assert "HTTPS Connectivity" in comp.resolved_issues[0]
    assert len(comp.new_issues) == 0
    assert len(comp.test_items) == 2

    # Latest comparison should match comparing id1 and id2
    latest_comp = db.get_latest_comparison()
    assert latest_comp is not None
    assert latest_comp.run1_id == id1
    assert latest_comp.run2_id == id2

