"""
Status Card Widget for the Diagnostic Dashboard.
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout

from ...engine.models import TestCategory, TestResult, TestStatus


class StatusCard(QFrame):
    """Visual card displaying the diagnostic state and latency for a test layer."""

    clicked = Signal(object)  # Emits TestResult when clicked

    CATEGORY_ICONS = {
        TestCategory.NETWORK: "🌐",
        TestCategory.PROXY: "🛡️",
        TestCategory.DNS: "🔍",
        TestCategory.HTTPS: "🔒",
        TestCategory.TCP: "⚡",
        TestCategory.WEBSOCKET: "💬",
        TestCategory.SERVICE: "📱",
    }

    def __init__(self, title: str, category: TestCategory, parent: Optional[QFrame] = None):
        super().__init__(parent)
        self.category = category
        self.title_text = title
        self._current_result: Optional[TestResult] = None

        self.setObjectName("statusCard")
        self.setProperty("class", "statusCard cardFrame")
        self.setCursor(Qt.PointingHandCursor)

        self._init_ui()
        self.reset_state()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(8)

        # Header Row: Icon + Title + Status Badge
        header_layout = QHBoxLayout()
        header_layout.setSpacing(8)

        icon_str = self.CATEGORY_ICONS.get(self.category, "🔹")
        self.icon_lbl = QLabel(icon_str)
        self.icon_lbl.setStyleSheet("font-size: 18px;")

        self.title_lbl = QLabel(self.title_text)
        self.title_lbl.setStyleSheet("font-size: 14px; font-weight: 600; color: #F8FAFC;")

        header_layout.addWidget(self.icon_lbl)
        header_layout.addWidget(self.title_lbl)
        header_layout.addStretch()

        self.latency_lbl = QLabel("")
        self.latency_lbl.setStyleSheet("font-size: 11px; color: #94A3B8; font-weight: 500;")
        header_layout.addWidget(self.latency_lbl)

        self.badge_lbl = QLabel("READY")
        self.badge_lbl.setProperty("class", "badgeReady")
        header_layout.addWidget(self.badge_lbl)

        layout.addLayout(header_layout)

        # Body: Detail description
        self.detail_lbl = QLabel("Waiting to run diagnostic...")
        self.detail_lbl.setWordWrap(True)
        self.detail_lbl.setStyleSheet("color: #94A3B8; font-size: 12px; line-height: 16px;")
        layout.addWidget(self.detail_lbl)

    def mousePressEvent(self, event) -> None:
        if self._current_result:
            self.clicked.emit(self._current_result)
        super().mousePressEvent(event)

    def set_running(self, detail: str = "Executing diagnostic check...") -> None:
        self.badge_lbl.setText("RUNNING")
        self.badge_lbl.setProperty("class", "badgeWarn")
        self.badge_lbl.setStyle(self.badge_lbl.style())
        self.latency_lbl.setText("")
        self.detail_lbl.setText(detail)

    def set_result(self, result: TestResult) -> None:
        self._current_result = result
        st = result.status

        # Badge text & style
        if st == TestStatus.PASS:
            self.badge_lbl.setText("PASS")
            self.badge_lbl.setProperty("class", "badgePass")
        elif st == TestStatus.FAIL:
            self.badge_lbl.setText("FAIL")
            self.badge_lbl.setProperty("class", "badgeFail")
        elif st == TestStatus.TIMEOUT:
            self.badge_lbl.setText("TIMEOUT")
            self.badge_lbl.setProperty("class", "badgeFail")
        elif st == TestStatus.WARNING:
            self.badge_lbl.setText("WARNING")
            self.badge_lbl.setProperty("class", "badgeWarn")
        elif st == TestStatus.SKIPPED:
            self.badge_lbl.setText("SKIPPED")
            self.badge_lbl.setProperty("class", "badgeReady")
        else:
            self.badge_lbl.setText(st.value)
            self.badge_lbl.setProperty("class", "badgeReady")

        self.badge_lbl.setStyle(self.badge_lbl.style())

        # Latency
        if result.latency_ms is not None:
            self.latency_lbl.setText(f"{result.latency_ms} ms")
        else:
            self.latency_lbl.setText("")

        # Detail
        detail_msg = result.detail
        if result.error_message and result.error_message not in detail_msg:
            detail_msg += f" (Error: {result.error_message})"
        self.detail_lbl.setText(detail_msg)

    def reset_state(self) -> None:
        self._current_result = None
        self.badge_lbl.setText("READY")
        self.badge_lbl.setProperty("class", "badgeReady")
        self.badge_lbl.setStyle(self.badge_lbl.style())
        self.latency_lbl.setText("")
        self.detail_lbl.setText("Click 'Run Full Diagnostic' or 'Test Service' to start.")
