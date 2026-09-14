"""
Diagnostic History View.
Displays previous diagnostic runs, inspection modal, and multi-format report exports.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ...data.db import DatabaseManager
from ...engine.models import DiagnosticComparison, DiagnosticRun
from ...report.report_builder import ReportBuilder
from .widgets.result_detail_dialog import ResultDetailDialog

logger = logging.getLogger("UniWiFiManager.HistoryView")


class HistoryView(QWidget):
    """View displaying historical diagnostic sessions stored in SQLite."""

    def __init__(self, db: DatabaseManager, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.db = db
        self._runs_cache: List[DiagnosticRun] = []
        self._selected_run: Optional[DiagnosticRun] = None

        self._init_ui()
        self.refresh_history()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        # Header Frame: Search + Action Buttons
        header_card = QFrame()
        header_card.setProperty("class", "cardFrame")
        h_layout = QHBoxLayout(header_card)
        h_layout.setContentsMargins(12, 10, 12, 10)
        h_layout.setSpacing(10)

        title = QLabel("📜 Diagnostic History")
        title.setStyleSheet("font-size: 15px; font-weight: 700; color: #F8FAFC;")
        h_layout.addWidget(title)

        h_layout.addSpacing(20)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search history by date, status, diagnosis...")
        self.search_input.setMaximumWidth(260)
        self.search_input.textChanged.connect(self._filter_table)
        h_layout.addWidget(self.search_input)

        refresh_btn = QPushButton("🔄 Refresh")
        refresh_btn.setProperty("class", "secondaryBtn")
        refresh_btn.clicked.connect(self.refresh_history)
        h_layout.addWidget(refresh_btn)

        self.compare_latest_btn = QPushButton("⚡ Compare Today vs Previous")
        self.compare_latest_btn.setProperty("class", "secondaryBtn")
        self.compare_latest_btn.setToolTip("Compare the most recent test run against the previous run")
        self.compare_latest_btn.clicked.connect(self._compare_latest)
        h_layout.addWidget(self.compare_latest_btn)

        h_layout.addStretch()

        self.clear_btn = QPushButton("🗑️ Clear History")
        self.clear_btn.setProperty("class", "dangerBtn")
        self.clear_btn.clicked.connect(self._clear_all_history)
        h_layout.addWidget(self.clear_btn)

        layout.addWidget(header_card)

        # Table of diagnostic runs
        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels([
            "ID",
            "Date & Time",
            "Status",
            "Diagnosis / Root Cause",
            "Target Scope",
            "Proxy Tested",
        ])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeToContents)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.ExtendedSelection)
        self.table.itemSelectionChanged.connect(self._on_row_selected)
        self.table.doubleClicked.connect(self._on_row_double_clicked)
        layout.addWidget(self.table)

        # Action Bar for Selected Run
        self.actions_card = QFrame()
        self.actions_card.setProperty("class", "cardFrame")
        act_layout = QHBoxLayout(self.actions_card)
        act_layout.setContentsMargins(12, 10, 12, 10)
        act_layout.setSpacing(10)

        self.view_btn = QPushButton("🔍 View Full Details")
        self.view_btn.setProperty("class", "primaryBtn")
        self.view_btn.clicked.connect(self._view_selected_details)
        act_layout.addWidget(self.view_btn)

        self.compare_selected_btn = QPushButton("⚖️ Compare Runs")
        self.compare_selected_btn.setProperty("class", "secondaryBtn")
        self.compare_selected_btn.setToolTip("Compare selected runs to see resolved issues, regressions, and latency changes")
        self.compare_selected_btn.clicked.connect(self._compare_selected)
        act_layout.addWidget(self.compare_selected_btn)

        self.pdf_btn = QPushButton("📄 Export PDF")
        self.pdf_btn.setProperty("class", "secondaryBtn")
        self.pdf_btn.clicked.connect(self._export_selected_pdf)
        act_layout.addWidget(self.pdf_btn)

        self.json_btn = QPushButton("💾 Export JSON")
        self.json_btn.setProperty("class", "secondaryBtn")
        self.json_btn.clicked.connect(self._export_selected_json)
        act_layout.addWidget(self.json_btn)

        self.copy_ticket_btn = QPushButton("📋 Copy IT Ticket")
        self.copy_ticket_btn.setProperty("class", "secondaryBtn")
        self.copy_ticket_btn.clicked.connect(self._copy_selected_ticket)
        act_layout.addWidget(self.copy_ticket_btn)

        act_layout.addStretch()

        self.delete_btn = QPushButton("Delete Run")
        self.delete_btn.setProperty("class", "dangerBtn")
        self.delete_btn.clicked.connect(self._delete_selected_run)
        act_layout.addWidget(self.delete_btn)

        layout.addWidget(self.actions_card)
        self._update_action_buttons_state(False)

    def refresh_history(self) -> None:
        try:
            self._runs_cache = self.db.get_history(limit=100)
            self._populate_table(self._runs_cache)
        except Exception as e:
            logger.error(f"Error refreshing history: {e}")

    def _populate_table(self, runs: List[DiagnosticRun]) -> None:
        self.table.setRowCount(len(runs))
        for row, run in enumerate(runs):
            # ID
            id_item = QTableWidgetItem(f"#{run.run_id}")
            id_item.setData(Qt.UserRole, run)
            self.table.setItem(row, 0, id_item)

            # Date
            dt_str = run.started_at[:19].replace("T", " ")
            self.table.setItem(row, 1, QTableWidgetItem(dt_str))

            # Status
            st_item = QTableWidgetItem(run.overall_status)
            if run.overall_status == "HEALTHY":
                st_item.setForeground(Qt.green)
            elif run.overall_status == "DEGRADED":
                st_item.setForeground(Qt.yellow)
            else:
                st_item.setForeground(Qt.red)
            self.table.setItem(row, 2, st_item)

            # Diagnosis Title
            self.table.setItem(row, 3, QTableWidgetItem(run.classification_title))

            # Target
            tgt_str = run.target_service or "Full General Suite"
            self.table.setItem(row, 4, QTableWidgetItem(tgt_str))

            # Proxy
            self.table.setItem(row, 5, QTableWidgetItem(run.proxy_used))

        self._update_action_buttons_state(False)

    def _filter_table(self, text: str) -> None:
        term = text.strip().lower()
        filtered = [
            r for r in self._runs_cache
            if term in str(r.run_id).lower()
            or term in r.started_at.lower()
            or term in r.overall_status.lower()
            or term in r.classification_title.lower()
            or term in (r.target_service or "").lower()
            or term in r.proxy_used.lower()
        ]
        self._populate_table(filtered)

    def _on_row_selected(self) -> None:
        selected_rows = self.table.selectedItems()
        if not selected_rows:
            self._selected_run = None
            self._update_action_buttons_state(False)
            return

        row = selected_rows[0].row()
        id_item = self.table.item(row, 0)
        if id_item:
            self._selected_run = id_item.data(Qt.UserRole)
            self._update_action_buttons_state(True)

    def _on_row_double_clicked(self) -> None:
        self._view_selected_details()

    def _update_action_buttons_state(self, enabled: bool) -> None:
        self.view_btn.setEnabled(enabled)
        self.pdf_btn.setEnabled(enabled)
        self.json_btn.setEnabled(enabled)
        self.copy_ticket_btn.setEnabled(enabled)
        self.delete_btn.setEnabled(enabled)

    def _view_selected_details(self) -> None:
        if self._selected_run:
            dialog = ResultDetailDialog(self._selected_run, self)
            dialog.exec()

    def _export_selected_pdf(self) -> None:
        if not self._selected_run:
            return
        default_name = f"UniWiFi_Report_Run_{self._selected_run.run_id}.pdf"
        file_path, _ = QFileDialog.getSaveFileName(self, "Save PDF Report", default_name, "PDF Files (*.pdf)")
        if file_path:
            try:
                saved = ReportBuilder.build_pdf_report(self._selected_run, Path(file_path))
                QMessageBox.information(self, "Export Successful", f"PDF report saved to:\n{saved}")
            except Exception as e:
                QMessageBox.critical(self, "Export Failed", str(e))

    def _export_selected_json(self) -> None:
        if not self._selected_run:
            return
        default_name = f"UniWiFi_Report_Run_{self._selected_run.run_id}.json"
        file_path, _ = QFileDialog.getSaveFileName(self, "Save JSON Export", default_name, "JSON Files (*.json)")
        if file_path:
            try:
                saved = ReportBuilder.build_json_report(self._selected_run, Path(file_path))
                QMessageBox.information(self, "Export Successful", f"JSON export saved to:\n{saved}")
            except Exception as e:
                QMessageBox.critical(self, "Export Failed", str(e))

    def _copy_selected_ticket(self) -> None:
        if self._selected_run:
            clipboard = QApplication.clipboard()
            clipboard.setText(self._selected_run.it_ticket_snippet)
            QMessageBox.information(self, "Copied", "IT Support Ticket copied to clipboard.")

    def _delete_selected_run(self) -> None:
        if not self._selected_run or not self._selected_run.run_id:
            return
        reply = QMessageBox.question(
            self,
            "Confirm Delete",
            f"Delete diagnostic run #{self._selected_run.run_id}?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self.db.delete_run(self._selected_run.run_id)
            self.refresh_history()

    def _compare_latest(self) -> None:
        comp = self.db.get_latest_comparison()
        if not comp:
            QMessageBox.information(
                self,
                "Comparison",
                "At least 2 diagnostic runs are required in history to compare today's results with previous runs.",
            )
            return
        self._show_comparison_dialog(comp)

    def _compare_selected(self) -> None:
        selected_rows = self.table.selectionModel().selectedRows()
        if len(selected_rows) == 2:
            row1 = selected_rows[0].row()
            row2 = selected_rows[1].row()
            run1 = self.table.item(row1, 0).data(Qt.UserRole)
            run2 = self.table.item(row2, 0).data(Qt.UserRole)
            if run1 and run2 and run1.run_id and run2.run_id:
                # Ensure older run is run1, newer is run2
                id1, id2 = (run1.run_id, run2.run_id) if run1.run_id < run2.run_id else (run2.run_id, run1.run_id)
                comp = self.db.compare_runs(id1, id2)
                if comp:
                    self._show_comparison_dialog(comp)
                    return
        elif len(selected_rows) == 1 and self._selected_run:
            # If 1 selected, compare it against the run before it in cache
            idx = next((i for i, r in enumerate(self._runs_cache) if r.run_id == self._selected_run.run_id), -1)
            if idx != -1 and idx + 1 < len(self._runs_cache):
                prev_run = self._runs_cache[idx + 1]
                if prev_run.run_id and self._selected_run.run_id:
                    comp = self.db.compare_runs(prev_run.run_id, self._selected_run.run_id)
                    if comp:
                        self._show_comparison_dialog(comp)
                        return
            QMessageBox.information(
                self,
                "Comparison",
                "Please select 2 runs from the table to compare them side-by-side.",
            )
            return
        else:
            QMessageBox.information(
                self,
                "Comparison",
                "Please select 2 runs from the table to compare them side-by-side.",
            )

    def _show_comparison_dialog(self, comp: DiagnosticComparison) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle(f"Diagnostic History Comparison (Run #{comp.run1_id} vs Run #{comp.run2_id})")
        dialog.resize(750, 520)

        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)

        header = QLabel(
            f"<b>Comparison:</b> Run #{comp.run1_id} ({comp.run1_date[:16].replace('T', ' ')}) ➜ "
            f"Run #{comp.run2_id} ({comp.run2_date[:16].replace('T', ' ')})<br/>"
            f"<b>Status:</b> {comp.run1_status} ➜ <b>{comp.run2_status}</b>"
        )
        header.setStyleSheet("font-size: 13px; color: #F8FAFC;")
        layout.addWidget(header)

        # Summary box
        summary_lbl = QLabel(f"<b>Summary:</b> {comp.summary}")
        summary_lbl.setWordWrap(True)
        summary_lbl.setStyleSheet("color: #67E8F9; font-size: 12px;")
        layout.addWidget(summary_lbl)

        # Text comparison report
        text_view = QPlainTextEdit()
        text_view.setReadOnly(True)

        lines = [
            f"DIAGNOSTIC RUN COMPARISON REPORT",
            "=" * 60,
            f"Baseline Run: #{comp.run1_id} ({comp.run1_date}) — Status: {comp.run1_status}",
            f"Compared Run: #{comp.run2_id} ({comp.run2_date}) — Status: {comp.run2_status}",
            f"Summary:      {comp.summary}",
            "=" * 60,
        ]

        if comp.resolved_issues:
            lines.append("\n✅ RESOLVED ISSUES / IMPROVEMENTS:")
            for item in comp.resolved_issues:
                lines.append(f"  • {item}")

        if comp.regressions:
            lines.append("\n❌ NEW REGRESSIONS / FAILURES:")
            for item in comp.regressions:
                lines.append(f"  • {item}")

        lines.append("\nDETAILED STEP-BY-STEP COMPARISON:")
        lines.append(f"{'Test Name':<28} | {'Run #' + str(comp.run1_id):<12} | {'Run #' + str(comp.run2_id):<12} | {'Change':<14} | {'Latency Δ'}")
        lines.append("-" * 80)
        for item in comp.items:
            lat_str = f"{item.latency_delta_ms:+d} ms" if item.latency_delta_ms is not None else "N/A"
            lines.append(
                f"{item.name[:28]:<28} | {item.run1_status:<12} | {item.run2_status:<12} | {item.change_type:<14} | {lat_str}"
            )

        text_view.setPlainText("\n".join(lines))
        layout.addWidget(text_view)

        # Buttons
        btn_box = QHBoxLayout()
        export_btn = QPushButton("📄 Export Comparison PDF")
        export_btn.setProperty("class", "secondaryBtn")

        def _export_comp_pdf():
            file_path, _ = QFileDialog.getSaveFileName(
                dialog,
                "Save Comparison PDF",
                f"UniWiFi_Comparison_Run{comp.run1_id}_vs_Run{comp.run2_id}.pdf",
                "PDF Files (*.pdf)",
            )
            if file_path:
                try:
                    ReportBuilder.build_comparison_report(comp, Path(file_path))
                    QMessageBox.information(dialog, "Export Successful", f"Saved comparison PDF to:\n{file_path}")
                except Exception as e:
                    QMessageBox.critical(dialog, "Export Failed", str(e))

        export_btn.clicked.connect(_export_comp_pdf)
        btn_box.addWidget(export_btn)

        btn_box.addStretch()

        close_btn = QPushButton("Close")
        close_btn.setProperty("class", "primaryBtn")
        close_btn.clicked.connect(dialog.accept)
        btn_box.addWidget(close_btn)

        layout.addLayout(btn_box)
        dialog.exec()

    def _clear_all_history(self) -> None:
        reply = QMessageBox.question(
            self,
            "Confirm Clear All",
            "Are you sure you want to delete all diagnostic history?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self.db.clear_history()
            self.refresh_history()
