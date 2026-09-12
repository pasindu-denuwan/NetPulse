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
