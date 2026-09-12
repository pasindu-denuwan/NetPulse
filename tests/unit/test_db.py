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
