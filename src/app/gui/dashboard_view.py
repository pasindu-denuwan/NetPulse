"""
Dashboard View for University Wi-Fi Connectivity Manager.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ...data.db import DatabaseManager
from ...data.settings_store import SettingsStore
from ...engine.diagnostic_engine import DiagnosticWorker
from ...engine.models import (
    ClassificationCode,
    DiagnosticRun,
    ServiceDefinition,
    TestCategory,
    TestResult,
    TestStatus,
)
from ...report.report_builder import ReportBuilder
from ...tests_net.service_check import ServiceCheck
from .widgets.log_viewer import LogViewerWidget
from .widgets.result_detail_dialog import ResultDetailDialog
from .widgets.status_card import StatusCard

logger = logging.getLogger("UniWiFiManager.Dashboard")


class DashboardView(QWidget):
    """Main dashboard tab with status cards, action controls, and live diagnostics."""

    diagnostic_finished_signal = Signal(object)  # Emits DiagnosticRun to sync with History

    def __init__(self, db: DatabaseManager, settings: SettingsStore, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.db = db
        self.settings = settings
        self.services_catalog: List[ServiceDefinition] = ServiceCheck.load_services_catalog()
        self.worker: Optional[DiagnosticWorker] = None
        self.last_run: Optional[DiagnosticRun] = None

        self._init_ui()

    def _init_ui(self) -> None:
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        # 1. Action & Controls Header Card
        controls_card = QFrame()
        controls_card.setProperty("class", "cardFrame")
        c_layout = QVBoxLayout(controls_card)
        c_layout.setSpacing(12)

        # Row 1: Buttons and Service Dropdown
        row1 = QHBoxLayout()
        row1.setSpacing(10)

        self.run_full_btn = QPushButton("▶  Run Full Diagnostic")
        self.run_full_btn.setProperty("class", "primaryBtn")
        self.run_full_btn.setMinimumHeight(40)
        self.run_full_btn.clicked.connect(self._start_full_diagnostic)
        row1.addWidget(self.run_full_btn)

        row1.addSpacing(16)

        svc_lbl = QLabel("Test Specific Service:")
        svc_lbl.setStyleSheet("color: #94A3B8; font-weight: 500;")
        row1.addWidget(svc_lbl)

        self.service_combo = QComboBox()
        self.service_combo.setMinimumWidth(180)
        self.service_combo.addItem("Select Service...", None)
        for svc in self.services_catalog:
            self.service_combo.addItem(f"{svc.name} ({svc.category})", svc)
        self.service_combo.addItem("Custom Domain / IP...", "CUSTOM")
        self.service_combo.currentIndexChanged.connect(self._on_service_selected)
        row1.addWidget(self.service_combo)

        self.custom_input = QLineEdit()
        self.custom_input.setPlaceholderText("e.g. canvas.university.edu")
        self.custom_input.setMinimumWidth(160)
        self.custom_input.setVisible(False)
        row1.addWidget(self.custom_input)

        self.test_svc_btn = QPushButton("Test Service")
        self.test_svc_btn.setProperty("class", "secondaryBtn")
        self.test_svc_btn.setMinimumHeight(40)
        self.test_svc_btn.clicked.connect(self._start_service_diagnostic)
        row1.addWidget(self.test_svc_btn)

        row1.addStretch()

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setProperty("class", "dangerBtn")
        self.cancel_btn.setVisible(False)
        self.cancel_btn.clicked.connect(self._cancel_diagnostic)
        row1.addWidget(self.cancel_btn)

        c_layout.addLayout(row1)

        # Row 2: Progress & Current Step indicator
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(False)
        c_layout.addWidget(self.progress_bar)

        self.status_msg_lbl = QLabel("Approved Proxy: " + self.settings.proxy_url)
        self.status_msg_lbl.setStyleSheet("color: #94A3B8; font-size: 12px;")
        c_layout.addWidget(self.status_msg_lbl)

        layout.addWidget(controls_card)

        # 2. Diagnostic Verdict Banner (Dynamic styling)
        self.verdict_frame = QFrame()
        self.verdict_frame.setObjectName("verdictBanner")
        self.verdict_frame.setProperty("class", "cardFrame")
        v_layout = QVBoxLayout(self.verdict_frame)
        v_layout.setContentsMargins(16, 14, 16, 14)
        v_layout.setSpacing(6)

        self.verdict_title = QLabel("System Diagnostic Ready")
        self.verdict_title.setStyleSheet("font-size: 16px; font-weight: 700; color: #F8FAFC;")
        v_layout.addWidget(self.verdict_title)

        self.verdict_desc = QLabel(
            "Click 'Run Full Diagnostic' above to analyze your local adapter, university proxy reachability, "
            "DNS resolver, HTTPS/TLS integrity, and WebSocket capabilities."
        )
        self.verdict_desc.setWordWrap(True)
        self.verdict_desc.setStyleSheet("color: #94A3B8; font-size: 13px; line-height: 18px;")
        v_layout.addWidget(self.verdict_desc)

        layout.addWidget(self.verdict_frame)

        # 3. Status Cards Grid (6 primary cards)
        cards_grid = QGridLayout()
        cards_grid.setSpacing(12)

        self.card_net = StatusCard("Local Network Adapter", TestCategory.NETWORK)
        self.card_proxy = StatusCard("University Proxy", TestCategory.PROXY)
        self.card_dns = StatusCard("DNS Resolution", TestCategory.DNS)
        self.card_https = StatusCard("HTTPS & TLS Security", TestCategory.HTTPS)
        self.card_ws = StatusCard("WebSocket Handshake", TestCategory.WEBSOCKET)
        self.card_tcp = StatusCard("TCP Port Reachability", TestCategory.TCP)

        # Connect card clicks to detail dialog
        for card in (self.card_net, self.card_proxy, self.card_dns, self.card_https, self.card_ws, self.card_tcp):
            card.clicked.connect(self._on_card_clicked)

        cards_grid.addWidget(self.card_net, 0, 0)
        cards_grid.addWidget(self.card_proxy, 0, 1)
        cards_grid.addWidget(self.card_dns, 0, 2)
        cards_grid.addWidget(self.card_https, 1, 0)
        cards_grid.addWidget(self.card_ws, 1, 1)
        cards_grid.addWidget(self.card_tcp, 1, 2)

        layout.addLayout(cards_grid)

        # 4. Troubleshooting Recommendations & Action Box
        self.recs_card = QFrame()
        self.recs_card.setProperty("class", "cardFrame")
        self.recs_card.setVisible(False)
        r_layout = QVBoxLayout(self.recs_card)
        r_layout.setSpacing(10)

        recs_header = QLabel("💡 Recommended Actions & Self-Help Fixes")
        recs_header.setStyleSheet("font-size: 14px; font-weight: 600; color: #FBBF24;")
        r_layout.addWidget(recs_header)

        self.recs_list_lbl = QLabel("")
        self.recs_list_lbl.setWordWrap(True)
        self.recs_list_lbl.setStyleSheet("color: #E2E8F0; font-size: 12px; line-height: 18px;")
        r_layout.addWidget(self.recs_list_lbl)

        # Quick Actions Row
        actions_row = QHBoxLayout()
        actions_row.setSpacing(10)

        self.copy_ticket_btn = QPushButton("📋 Copy IT Support Ticket")
        self.copy_ticket_btn.setProperty("class", "primaryBtn")
        self.copy_ticket_btn.clicked.connect(self._copy_it_ticket)
        actions_row.addWidget(self.copy_ticket_btn)

        self.export_pdf_btn = QPushButton("📄 Export PDF Report")
        self.export_pdf_btn.setProperty("class", "secondaryBtn")
        self.export_pdf_btn.clicked.connect(self._export_pdf)
        actions_row.addWidget(self.export_pdf_btn)

        self.view_details_btn = QPushButton("🔍 View Full Breakdown")
        self.view_details_btn.setProperty("class", "secondaryBtn")
        self.view_details_btn.clicked.connect(self._open_details_dialog)
        actions_row.addWidget(self.view_details_btn)

        actions_row.addStretch()
        r_layout.addLayout(actions_row)

        layout.addWidget(self.recs_card)

        # 5. Live Log Console
        self.log_viewer = LogViewerWidget()
        layout.addWidget(self.log_viewer)

        scroll.setWidget(container)
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(scroll)

    def _on_service_selected(self, index: int) -> None:
        data = self.service_combo.currentData()
        self.custom_input.setVisible(data == "CUSTOM")

    def _start_full_diagnostic(self) -> None:
        self._start_diagnostic_flow(target_service=None, custom_target=None)

    def _start_service_diagnostic(self) -> None:
        data = self.service_combo.currentData()
        if data == "CUSTOM":
            custom_host = self.custom_input.text().strip()
            if not custom_host:
                QMessageBox.warning(self, "Input Required", "Please enter a domain or IP address to test.")
                return
            self._start_diagnostic_flow(target_service=None, custom_target=custom_host)
        elif isinstance(data, ServiceDefinition):
            self._start_diagnostic_flow(target_service=data, custom_target=None)
        else:
            QMessageBox.information(self, "Select Service", "Please choose a service from the dropdown or click 'Run Full Diagnostic'.")

    def _start_diagnostic_flow(
        self,
        target_service: Optional[ServiceDefinition] = None,
        custom_target: Optional[str] = None,
    ) -> None:
        # Reset card states
        for card in (self.card_net, self.card_proxy, self.card_dns, self.card_https, self.card_ws, self.card_tcp):
            card.reset_state()

        self.recs_card.setVisible(False)
        self.run_full_btn.setEnabled(False)
        self.test_svc_btn.setEnabled(False)
        self.cancel_btn.setVisible(True)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(5)

        self.verdict_title.setText("Running Diagnostics...")
        self.verdict_title.setStyleSheet("font-size: 16px; font-weight: 700; color: #FBBF24;")
        self.verdict_desc.setText("Testing connectivity through approved proxy " + self.settings.proxy_url + "...")
        self.verdict_frame.setStyleSheet("background-color: #1E293B; border-color: #F59E0B;")

        # Start worker thread
        self.worker = DiagnosticWorker(
            proxy_host=self.settings.proxy_host,
            proxy_port=self.settings.proxy_port,
            timeout=self.settings.timeout_seconds,
            target_service=target_service,
            custom_target=custom_target,
        )
        self.worker.step_started.connect(self._on_step_started)
        self.worker.step_completed.connect(self._on_step_completed)
        self.worker.finished_run.connect(self._on_run_finished)
        self.worker.error_occurred.connect(self._on_run_error)
        self.worker.start()

    def _cancel_diagnostic(self) -> None:
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.status_msg_lbl.setText("Cancelling diagnostic run...")

    @Slot(str, int, int)
    def _on_step_started(self, label: str, current: int, total: int) -> None:
        self.status_msg_lbl.setText(f"Step {current}/{total}: {label}")
        pct = int(((current - 1) / total) * 100)
        self.progress_bar.setValue(max(5, pct))

    @Slot(object, int, int)
    def _on_step_completed(self, tr: TestResult, current: int, total: int) -> None:
        pct = int((current / total) * 100)
        self.progress_bar.setValue(pct)

        # Update matching status card
        if tr.category == TestCategory.NETWORK:
            self.card_net.set_result(tr)
        elif tr.category == TestCategory.PROXY:
            self.card_proxy.set_result(tr)
        elif tr.category == TestCategory.DNS:
            self.card_dns.set_result(tr)
        elif tr.category == TestCategory.HTTPS:
            self.card_https.set_result(tr)
        elif tr.category == TestCategory.WEBSOCKET:
            self.card_ws.set_result(tr)
        elif tr.category == TestCategory.TCP:
            self.card_tcp.set_result(tr)

    @Slot(object)
    def _on_run_finished(self, run: DiagnosticRun) -> None:
        self.last_run = run
        self.progress_bar.setValue(100)
        self.progress_bar.setVisible(False)
        self.cancel_btn.setVisible(False)
        self.run_full_btn.setEnabled(True)
        self.test_svc_btn.setEnabled(True)

        # Save to database
        try:
            run_id = self.db.save_diagnostic_run(run)
            run.run_id = run_id
            self.status_msg_lbl.setText(f"Diagnostic completed and saved (Run #{run_id}).")
        except Exception as e:
            logger.error(f"Failed to save run to SQLite: {e}")
            self.status_msg_lbl.setText("Diagnostic completed.")

        # Update Verdict Banner
        st = run.overall_status
        if st == "HEALTHY":
            color = "#10B981"
            bg = "#064E3B"
            border = "#059669"
        elif st == "DEGRADED":
            color = "#F59E0B"
            bg = "#78350F"
            border = "#D97706"
        else:
            color = "#EF4444"
            bg = "#7F1D1D"
            border = "#DC2626"

        self.verdict_title.setText(f"[{st}] {run.classification_title}")
        self.verdict_title.setStyleSheet(f"font-size: 16px; font-weight: 700; color: {color};")
        self.verdict_desc.setText(run.summary)
        self.verdict_frame.setStyleSheet(f"background-color: {bg}; border: 1px solid {border}; border-radius: 12px;")

        # Update Recommendations Box
        if run.recommendations:
            rec_text = "<br/>".join(f"• {r}" for r in run.recommendations)
            self.recs_list_lbl.setText(rec_text)
            self.recs_card.setVisible(True)

        self.diagnostic_finished_signal.emit(run)

    @Slot(str)
    def _on_run_error(self, err_msg: str) -> None:
        self.progress_bar.setVisible(False)
        self.cancel_btn.setVisible(False)
        self.run_full_btn.setEnabled(True)
        self.test_svc_btn.setEnabled(True)
        self.status_msg_lbl.setText(f"Diagnostic error: {err_msg}")
        QMessageBox.critical(self, "Diagnostic Error", f"An unexpected error occurred:\n{err_msg}")

    def _on_card_clicked(self, result: TestResult) -> None:
        if self.last_run:
            self._open_details_dialog()

    def _open_details_dialog(self) -> None:
        if self.last_run:
            dialog = ResultDetailDialog(self.last_run, self)
            dialog.exec()

    def _copy_it_ticket(self) -> None:
        if self.last_run:
            clipboard = QApplication.clipboard()
            clipboard.setText(self.last_run.it_ticket_snippet)
            QMessageBox.information(self, "Copied", "IT Support Ticket snippet copied to clipboard!")

    def _export_pdf(self) -> None:
        if not self.last_run:
            return

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Diagnostic Report (PDF)",
            f"UniWiFi_Report_{self.last_run.classification.value}.pdf",
            "PDF Files (*.pdf)",
        )
        if file_path:
            try:
                saved = ReportBuilder.build_pdf_report(self.last_run, Path(file_path))
                QMessageBox.information(self, "Export Successful", f"Diagnostic report exported to:\n{saved}")
            except Exception as e:
                QMessageBox.critical(self, "Export Failed", f"Could not generate PDF: {e}")
