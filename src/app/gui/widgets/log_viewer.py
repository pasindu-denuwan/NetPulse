"""
Live Log Viewer Widget for Diagnostics.
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Slot
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from ...utils.logging_config import register_log_callback, unregister_log_callback


class LogViewerWidget(QFrame):
    """Real-time log console widget embedded in dashboard or dialog."""

    def __init__(self, parent: Optional[QFrame] = None):
        super().__init__(parent)
        self.setObjectName("logViewer")
        self.setProperty("class", "cardFrame")

        self._init_ui()
        register_log_callback(self.append_log_message)

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        # Header Row
        header = QHBoxLayout()
        title = QLabel("Live Diagnostic Event Log")
        title.setStyleSheet("font-weight: 600; color: #E2E8F0; font-size: 13px;")
        header.addWidget(title)
        header.addStretch()

        self.filter_input = QLineEdit()
        self.filter_input.setPlaceholderText("Filter logs...")
        self.filter_input.setMaximumWidth(160)
        self.filter_input.textChanged.connect(self._on_filter_changed)
        header.addWidget(self.filter_input)

        clear_btn = QPushButton("Clear")
        clear_btn.setProperty("class", "secondaryBtn")
        clear_btn.setMaximumWidth(60)
        clear_btn.clicked.connect(self.clear_logs)
        header.addWidget(clear_btn)

        layout.addLayout(header)

        # Console text area
        self.console = QPlainTextEdit()
        self.console.setReadOnly(True)
        self.console.setMaximumBlockCount(2000)
        self.console.setStyleSheet("min-height: 120px;")
        layout.addWidget(self.console)

        self._all_logs: list[tuple[str, str]] = []

    def append_log_message(self, level: str, message: str) -> None:
        self._all_logs.append((level, message))
        if self._matches_filter(message):
            self.console.appendPlainText(message)
            self.console.verticalScrollBar().setValue(self.console.verticalScrollBar().maximum())

    def _matches_filter(self, msg: str) -> bool:
        term = self.filter_input.text().strip().lower()
        if not term:
            return True
        return term in msg.lower()

    def _on_filter_changed(self, text: str) -> None:
        self.console.clear()
        for level, msg in self._all_logs:
            if self._matches_filter(msg):
                self.console.appendPlainText(msg)

    def clear_logs(self) -> None:
        self._all_logs.clear()
        self.console.clear()

    def closeEvent(self, event) -> None:
        unregister_log_callback(self.append_log_message)
        super().closeEvent(event)
