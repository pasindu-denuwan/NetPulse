"""
SQLite Database Manager for Diagnostic History & Results.
"""

from __future__ import annotations

from contextlib import contextmanager
import json
import logging
from pathlib import Path
import sqlite3
from typing import Any, Dict, Generator, List, Optional

from ..engine.models import ClassificationCode, DiagnosticRun, TestCategory, TestResult, TestStatus
from ..utils.config import get_db_path

logger = logging.getLogger("UniWiFiManager.DB")


class DatabaseManager:
    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = db_path or get_db_path()
        self._init_db()

    @contextmanager
    def _get_connection(self) -> Generator[sqlite3.Connection, None, None]:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
        finally:
            conn.close()

    def _init_db(self) -> None:
        schema_path = Path(__file__).parent / "schema.sql"
        if not schema_path.exists():
            return

        with open(schema_path, "r", encoding="utf-8") as f:
            schema_sql = f.read()

        with self._get_connection() as conn:
            conn.executescript(schema_sql)
            conn.commit()
        logger.debug(f"Initialized database at {self.db_path}")

    def save_diagnostic_run(self, run: DiagnosticRun) -> int:
        """Saves a complete diagnostic run and its child test results to SQLite."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO diagnostic_runs (
                    started_at, finished_at, overall_status, classification,
                    classification_title, summary, recommendations,
                    it_ticket_snippet, target_service, proxy_used
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run.started_at,
                    run.finished_at,
                    run.overall_status,
                    run.classification.value,
                    run.classification_title,
                    run.summary,
                    json.dumps(run.recommendations),
                    run.it_ticket_snippet,
                    run.target_service,
                    run.proxy_used,
                ),
            )
            run_id = cursor.lastrowid
            run.run_id = run_id

            # Insert test results
            for tr in run.results:
                cursor.execute(
                    """
                    INSERT INTO test_results (
                        run_id, name, category, status, latency_ms,
                        detail, target, error_message, timestamp, raw_data
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        tr.name,
                        tr.category.value,
                        tr.status.value,
                        tr.latency_ms,
                        tr.detail,
                        tr.target,
                        tr.error_message,
                        tr.timestamp,
                        json.dumps(tr.raw_data),
                    ),
                )
            conn.commit()
            logger.info(f"Saved diagnostic run #{run_id} to database")
            return run_id

    def get_history(self, limit: int = 50) -> List[DiagnosticRun]:
        """Retrieves recent diagnostic runs ordered by date descending."""
        runs: List[DiagnosticRun] = []
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT * FROM diagnostic_runs
                ORDER BY started_at DESC
                LIMIT ?
                """,
                (limit,),
            )
            rows = cursor.fetchall()
            for row in rows:
                run_id = row["id"]
                # Fetch child test results
                cursor.execute(
                    "SELECT * FROM test_results WHERE run_id = ? ORDER BY id ASC",
                    (run_id,),
                )
                tr_rows = cursor.fetchall()
                test_results = []
                for tr_row in tr_rows:
                    raw_data = json.loads(tr_row["raw_data"]) if tr_row["raw_data"] else {}
                    test_results.append(
                        TestResult(
                            name=tr_row["name"],
                            category=TestCategory(tr_row["category"]),
                            status=TestStatus(tr_row["status"]),
                            detail=tr_row["detail"] or "",
                            latency_ms=tr_row["latency_ms"],
                            target=tr_row["target"],
                            error_message=tr_row["error_message"],
                            timestamp=tr_row["timestamp"],
                            raw_data=raw_data,
                        )
                    )

                recs = json.loads(row["recommendations"]) if row["recommendations"] else []
                runs.append(
                    DiagnosticRun(
                        run_id=run_id,
                        started_at=row["started_at"],
                        finished_at=row["finished_at"],
                        overall_status=row["overall_status"],
                        classification=ClassificationCode(row["classification"]),
                        classification_title=row["classification_title"],
                        summary=row["summary"] or "",
                        recommendations=recs,
                        it_ticket_snippet=row["it_ticket_snippet"] or "",
                        target_service=row["target_service"],
                        proxy_used=row["proxy_used"] or "192.168.16.2:3128",
                        results=test_results,
                    )
                )
        return runs

    def get_run_by_id(self, run_id: int) -> Optional[DiagnosticRun]:
        """Retrieves a single diagnostic run by ID."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM diagnostic_runs WHERE id = ?", (run_id,))
            row = cursor.fetchone()
            if not row:
                return None

            cursor.execute(
                "SELECT * FROM test_results WHERE run_id = ? ORDER BY id ASC",
                (run_id,),
            )
            tr_rows = cursor.fetchall()
            test_results = []
            for tr_row in tr_rows:
                raw_data = json.loads(tr_row["raw_data"]) if tr_row["raw_data"] else {}
                test_results.append(
                    TestResult(
                        name=tr_row["name"],
                        category=TestCategory(tr_row["category"]),
                        status=TestStatus(tr_row["status"]),
                        detail=tr_row["detail"] or "",
                        latency_ms=tr_row["latency_ms"],
                        target=tr_row["target"],
                        error_message=tr_row["error_message"],
                        timestamp=tr_row["timestamp"],
                        raw_data=raw_data,
                    )
                )

            recs = json.loads(row["recommendations"]) if row["recommendations"] else []
            return DiagnosticRun(
                run_id=run_id,
                started_at=row["started_at"],
                finished_at=row["finished_at"],
                overall_status=row["overall_status"],
                classification=ClassificationCode(row["classification"]),
                classification_title=row["classification_title"],
                summary=row["summary"] or "",
                recommendations=recs,
                it_ticket_snippet=row["it_ticket_snippet"] or "",
                target_service=row["target_service"],
                proxy_used=row["proxy_used"] or "192.168.16.2:3128",
                results=test_results,
            )

    def compare_runs(self, run1_id: int, run2_id: int) -> Optional[DiagnosticComparison]:
        """
        Compares two diagnostic runs (run1 = baseline / older, run2 = newer / today)
        and computes a detailed layer-by-layer diff, status changes, and latency deltas.
        """
        run1 = self.get_run_by_id(run1_id)
        run2 = self.get_run_by_id(run2_id)

        if not run1 or not run2:
            return None

        from ..engine.models import DiagnosticComparison, TestComparisonItem

        # Map results by category
        res1_map = {r.category: r for r in run1.results}
        res2_map = {r.category: r for r in run2.results}

        # Collect all unique categories
        all_cats = list(dict.fromkeys(list(res1_map.keys()) + list(res2_map.keys())))

        resolved_issues: List[str] = []
        new_issues: List[str] = []
        test_items: List[TestComparisonItem] = []

        for cat in all_cats:
            r1 = res1_map.get(cat)
            r2 = res2_map.get(cat)

            name = r2.name if r2 else (r1.name if r1 else cat.value)
            st1 = r1.status.display_name if r1 else "N/A"
            st2 = r2.status.display_name if r2 else "N/A"
            lat1 = r1.latency_ms if r1 else None
            lat2 = r2.latency_ms if r2 else None

            lat_delta = (lat2 - lat1) if (lat1 is not None and lat2 is not None) else None

            # Determine change type and label
            if r1 and r2:
                if r1.status == TestStatus.FAIL and r2.status in (TestStatus.PASS, TestStatus.WARNING):
                    change_type = "RESOLVED"
                    change_label = "✅ Fixed"
                    note = f"Resolved: was failing previously ({r1.detail[:50]}...), now operational."
                    resolved_issues.append(f"{name} is now operational (fixed).")
                elif r1.status == TestStatus.PASS and r2.status in (TestStatus.FAIL, TestStatus.TIMEOUT):
                    change_type = "REGRESSION"
                    change_label = "❌ New Issue"
                    note = f"Regression: passed previously, now failed ({r2.detail[:50]}...)."
                    new_issues.append(f"{name} failed today ({r2.error_message or r2.detail}).")
                elif r1.status in (TestStatus.FAIL, TestStatus.TIMEOUT) and r2.status in (TestStatus.FAIL, TestStatus.TIMEOUT):
                    change_type = "STILL_FAILING"
                    change_label = "⚠️ Still Failing"
                    note = "Persistent issue: test failed in both runs."
                elif r1.status == TestStatus.PASS and r2.status == TestStatus.PASS:
                    if lat_delta is not None and lat_delta > 40:
                        change_type = "SLOWER"
                        change_label = f"⏳ Slower (+{lat_delta}ms)"
                        note = f"Response latency increased from {lat1}ms to {lat2}ms."
                    elif lat_delta is not None and lat_delta < -40:
                        change_type = "FASTER"
                        change_label = f"⚡ Faster ({lat_delta}ms)"
                        note = f"Response latency improved from {lat1}ms to {lat2}ms."
                    else:
                        change_type = "STILL_HEALTHY"
                        change_label = "✅ Healthy"
                        note = "Operating normally across both runs."
                else:
                    change_type = "UNCHANGED"
                    change_label = "Unchanged"
                    note = f"Status: {st1} -> {st2}"
            elif r2:
                change_type = "NEW_TEST"
                change_label = f"New ({st2})"
                note = f"Tested in latest run: {st2}"
            else:
                change_type = "OMITTED"
                change_label = "Omitted"
                note = "Tested in previous run only"

            test_items.append(
                TestComparisonItem(
                    name=name,
                    category=cat.value if hasattr(cat, "value") else str(cat),
                    status1=st1,
                    status2=st2,
                    latency1=lat1,
                    latency2=lat2,
                    latency_delta_ms=lat_delta,
                    change_type=change_type,
                    change_label=change_label,
                    note=note,
                )
            )

        # Compute overall change
        st1_norm = run1.display_status
        st2_norm = run2.display_status

        if resolved_issues and not new_issues:
            overall_change = "IMPROVED"
            summary = (
                f"Network status improved from {st1_norm} to {st2_norm}. "
                f"{len(resolved_issues)} issue(s) resolved since previous test on {run1.started_at[:16].replace('T', ' ')}."
            )
        elif new_issues and not resolved_issues:
            overall_change = "DEGRADED"
            summary = (
                f"Network status degraded from {st1_norm} to {st2_norm}. "
                f"{len(new_issues)} new issue(s) detected compared to previous test on {run1.started_at[:16].replace('T', ' ')}."
            )
        elif resolved_issues and new_issues:
            overall_change = "MIXED"
            summary = (
                f"Mixed results: {len(resolved_issues)} issue(s) resolved, but {len(new_issues)} new issue(s) appeared."
            )
        else:
            overall_change = "UNCHANGED"
            summary = f"Network status is {st2_norm} — unchanged compared to test on {run1.started_at[:16].replace('T', ' ')}."

        return DiagnosticComparison(
            run1_id=run1.run_id,
            run2_id=run2.run_id,
            run1_timestamp=run1.started_at,
            run2_timestamp=run2.started_at,
            run1_status=st1_norm,
            run2_status=st2_norm,
            run1_title=run1.classification_title,
            run2_title=run2.classification_title,
            overall_change=overall_change,
            summary=summary,
            resolved_issues=resolved_issues,
            new_issues=new_issues,
            test_items=test_items,
        )

    def get_latest_comparison(self) -> Optional[DiagnosticComparison]:
        """Compares the most recent diagnostic run with the one preceding it."""
        runs = self.get_history(limit=2)
        if len(runs) < 2:
            return None
        # runs[0] is latest (run2), runs[1] is older (run1)
        return self.compare_runs(run1_id=runs[1].run_id, run2_id=runs[0].run_id)

    def delete_run(self, run_id: int) -> bool:
        """Deletes a diagnostic run and its results."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM diagnostic_runs WHERE id = ?", (run_id,))
            conn.commit()
            return cursor.rowcount > 0

    def clear_history(self) -> None:
        """Clears all historical diagnostic runs."""
        with self._get_connection() as conn:
            conn.execute("DELETE FROM diagnostic_runs")
            conn.commit()
            logger.info("Cleared all diagnostic history")

