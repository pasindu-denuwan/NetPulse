"""
Detailed Diagnostic Result Dialog.
"""

from __future__ import annotations

import json
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ...engine.models import DiagnosticRun, TestResult


class ResultDetailDialog(QDialog):
    """Modal dialog displaying comprehensive details and IT ticket for a run."""

    def __init__(self, run: DiagnosticRun, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.run = run
        self.setWindowTitle(f"Diagnostic Details — Run #{run.run_id or 'Current'}")
        self.resize(720, 560)
        self._init_ui()

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(18, 18, 18, 18)
        main_layout.setSpacing(14)

        # Header Info Frame
        header_frame = QFrame()
        header_frame.setProperty("class", "cardFrame")
        h_layout = QVBoxLayout(header_frame)
        h_layout.setSpacing(6)

        status_color = "#34D399" if self.run.overall_status == "HEALTHY" else ("#FBBF24" if self.run.overall_status == "DEGRADED" else "#F87171")
        title_lbl = QLabel(f"<font color='{status_color}'><b>[{self.run.overall_status}] {self.run.classification_title}</b></font>")
        title_lbl.setStyleSheet("font-size: 16px; font-weight: 700;")
        h_layout.addWidget(title_lbl)

        meta_lbl = QLabel(
            f"<b>Tested Proxy:</b> {self.run.proxy_used} &nbsp;|&nbsp; "
            f"<b>Scope:</b> {self.run.target_service or 'Full Diagnostic'} &nbsp;|&nbsp; "
            f"<b>Time:</b> {self.run.started_at[:19].replace('T', ' ')}"
        )
        meta_lbl.setStyleSheet("color: #94A3B8; font-size: 12px;")
        h_layout.addWidget(meta_lbl)

        summary_lbl = QLabel(f"<b>Summary:</b> {self.run.summary}")
        summary_lbl.setWordWrap(True)
        summary_lbl.setStyleSheet("color: #E2E8F0; font-size: 12px; margin-top: 4px;")
        h_layout.addWidget(summary_lbl)

        # What Failed & What It Means + Next Steps in Header / Summary
        if self.run.what_failed_and_means:
            wm_lbl = QLabel(f"<b>💡 What This Means:</b> {self.run.what_failed_and_means}")
            wm_lbl.setWordWrap(True)
            wm_lbl.setStyleSheet("color: #67E8F9; font-size: 12px; margin-top: 2px;")
            h_layout.addWidget(wm_lbl)

        main_layout.addWidget(header_frame)

        # Tabs: Step Breakdown / Troubleshooting / IT Ticket / Raw JSON
        tabs = QTabWidget()

        # Tab 1: Steps & Checks
        steps_tab = QWidget()
        st_layout = QVBoxLayout(steps_tab)
        steps_text = QPlainTextEdit()
        steps_text.setReadOnly(True)
        steps_lines = []
        for r in self.run.results:
            lat = f"({r.latency_ms} ms)" if r.latency_ms is not None else ""
            steps_lines.append(f"[{r.display_status.upper():<7}] {r.name} {lat}")
            steps_lines.append(f"  Category: {r.category.value}")
            steps_lines.append(f"  Detail:   {r.detail}")
            if r.what_it_means:
                steps_lines.append(f"  Meaning:  {r.what_it_means}")
            if r.troubleshooting_next_step:
                steps_lines.append(f"  Action:   {r.troubleshooting_next_step}")
            if r.error_message:
                steps_lines.append(f"  Error:    {r.error_message}")
            if r.raw_data:
                steps_lines.append(f"  Raw:      {json.dumps(r.raw_data)}")
            steps_lines.append("-" * 50)
        steps_text.setPlainText("\n".join(steps_lines))
        st_layout.addWidget(steps_text)
        tabs.addTab(steps_tab, "Test Steps & Meaning")

        # Tab 2: Troubleshooting Next Steps
        tb_tab = QWidget()
        tb_layout = QVBoxLayout(tb_tab)
        tb_text = QPlainTextEdit()
        tb_text.setReadOnly(True)
        tb_lines = ["PRIORITIZED TROUBLESHOOTING NEXT STEPS:", "=" * 50]
        if self.run.troubleshooting_steps:
            for idx, step in enumerate(self.run.troubleshooting_steps, 1):
                tb_lines.append(f"Step {idx}: {step}\n")
        elif self.run.recommendations:
            for idx, rec in enumerate(self.run.recommendations, 1):
                tb_lines.append(f"Step {idx}: {rec}\n")
        else:
            tb_lines.append("All tests passed healthy! No troubleshooting required.")
        tb_text.setPlainText("\n".join(tb_lines))
        tb_layout.addWidget(tb_text)
        tabs.addTab(tb_tab, "Troubleshooting Steps")

        # Tab 3: IT Ticket Snippet
        ticket_tab = QWidget()
        tt_layout = QVBoxLayout(ticket_tab)
        ticket_text = QPlainTextEdit()
        ticket_text.setReadOnly(True)
        ticket_text.setPlainText(self.run.it_ticket_snippet)
        tt_layout.addWidget(ticket_text)
        tabs.addTab(ticket_tab, "IT Support Ticket")

        # Tab 4: Raw JSON Data
        json_tab = QWidget()
        jt_layout = QVBoxLayout(json_tab)
        json_text = QPlainTextEdit()
        json_text.setReadOnly(True)
        json_text.setPlainText(json.dumps(self.run.to_dict(), indent=2))
        jt_layout.addWidget(json_text)
        tabs.addTab(json_tab, "JSON Data")

        main_layout.addWidget(tabs)

        # Footer Buttons
        footer = QHBoxLayout()
        copy_ticket_btn = QPushButton("📋 Copy IT Ticket to Clipboard")
        copy_ticket_btn.setProperty("class", "primaryBtn")
        copy_ticket_btn.clicked.connect(self._copy_ticket)
        footer.addWidget(copy_ticket_btn)

        footer.addStretch()

        close_btn = QPushButton("Close")
        close_btn.setProperty("class", "secondaryBtn")
        close_btn.clicked.connect(self.accept)
        footer.addWidget(close_btn)

        main_layout.addLayout(footer)

    def _copy_ticket(self) -> None:
        clipboard = QApplication.clipboard()
        clipboard.setText(self.run.it_ticket_snippet)

