"""
Proxy Settings and Configuration View.
"""

from __future__ import annotations

import logging
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ...data.settings_store import SettingsStore
from ...tests_net.proxy_check import ProxyCheck
from ...utils.win_proxy import get_windows_system_proxy

logger = logging.getLogger("UniWiFiManager.SettingsView")


class SettingsView(QWidget):
    """Settings view for configuring proxy settings, timeouts, and inspecting OS config."""

    settings_updated = Signal()

    def __init__(self, settings: SettingsStore, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.settings = settings
        self._init_ui()
        self.load_values()

    def _init_ui(self) -> None:
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(18)

        # 1. Approved University Proxy Card
        proxy_card = QFrame()
        proxy_card.setProperty("class", "cardFrame")
        p_layout = QVBoxLayout(proxy_card)
        p_layout.setSpacing(14)

        p_title = QLabel("🛡️ Approved University Proxy Configuration")
        p_title.setStyleSheet("font-size: 15px; font-weight: 700; color: #F8FAFC;")
        p_layout.addWidget(p_title)

        p_desc = QLabel(
            "Configure the IP address and port of the university's approved proxy server. "
            "All diagnostic tests will be routed through this target."
        )
        p_desc.setWordWrap(True)
        p_desc.setStyleSheet("color: #94A3B8; font-size: 12px;")
        p_layout.addWidget(p_desc)

        # Host & Port Inputs Row
        fields_row = QHBoxLayout()
        fields_row.setSpacing(12)

        # Host field
        host_layout = QVBoxLayout()
        host_lbl = QLabel("Proxy IP / Hostname:")
        host_lbl.setStyleSheet("color: #E2E8F0; font-weight: 500;")
        self.host_input = QLineEdit()
        self.host_input.setPlaceholderText("e.g. 192.168.16.2")
        host_layout.addWidget(host_lbl)
        host_layout.addWidget(self.host_input)
        fields_row.addLayout(host_layout, 3)

        # Port field
        port_layout = QVBoxLayout()
        port_lbl = QLabel("Port:")
        port_lbl.setStyleSheet("color: #E2E8F0; font-weight: 500;")
        self.port_spin = QSpinBox()
        self.port_spin.setRange(1, 65535)
        self.port_spin.setValue(3128)
        port_layout.addWidget(port_lbl)
        port_layout.addWidget(self.port_spin)
        fields_row.addLayout(port_layout, 1)

        p_layout.addLayout(fields_row)

        # Test Proxy Button Row
        test_row = QHBoxLayout()
        self.test_proxy_btn = QPushButton("Test Proxy Reachability")
        self.test_proxy_btn.setProperty("class", "secondaryBtn")
        self.test_proxy_btn.clicked.connect(self._test_proxy_reachability)
        test_row.addWidget(self.test_proxy_btn)

        self.proxy_test_status = QLabel("")
        self.proxy_test_status.setStyleSheet("font-size: 12px;")
        test_row.addWidget(self.proxy_test_status)
        test_row.addStretch()

        p_layout.addLayout(test_row)
        layout.addWidget(proxy_card)

        # 2. Windows System Proxy Comparison Card
        win_card = QFrame()
        win_card.setProperty("class", "cardFrame")
        w_layout = QVBoxLayout(win_card)
        w_layout.setSpacing(10)

        w_title = QLabel("🪟 Windows OS Proxy Status (Read-Only Inspection)")
        w_title.setStyleSheet("font-size: 15px; font-weight: 700; color: #F8FAFC;")
        w_layout.addWidget(w_title)

        self.win_status_lbl = QLabel("Inspecting Windows Internet Settings...")
        self.win_status_lbl.setWordWrap(True)
        self.win_status_lbl.setStyleSheet("color: #E2E8F0; font-size: 12px;")
        w_layout.addWidget(self.win_status_lbl)

        win_btn_row = QHBoxLayout()
        self.refresh_win_btn = QPushButton("Refresh OS Status")
        self.refresh_win_btn.setProperty("class", "secondaryBtn")
        self.refresh_win_btn.clicked.connect(self._refresh_windows_proxy_info)
        win_btn_row.addWidget(self.refresh_win_btn)

        self.use_win_proxy_btn = QPushButton("Use OS Proxy in App")
        self.use_win_proxy_btn.setProperty("class", "secondaryBtn")
        self.use_win_proxy_btn.clicked.connect(self._apply_windows_proxy_to_inputs)
        win_btn_row.addWidget(self.use_win_proxy_btn)

        win_btn_row.addStretch()
        w_layout.addLayout(win_btn_row)

        layout.addWidget(win_card)

        # 3. Network Timeouts & Performance Card
        perf_card = QFrame()
        perf_card.setProperty("class", "cardFrame")
        perf_layout = QVBoxLayout(perf_card)
        perf_layout.setSpacing(12)

        perf_title = QLabel("⏱️ Diagnostic Timeouts")
        perf_title.setStyleSheet("font-size: 15px; font-weight: 700; color: #F8FAFC;")
        perf_layout.addWidget(perf_title)

        to_row = QHBoxLayout()
        to_lbl = QLabel("Socket & Request Timeout (seconds):")
        to_lbl.setStyleSheet("color: #E2E8F0;")
        self.timeout_spin = QDoubleSpinBox()
        self.timeout_spin.setRange(0.5, 30.0)
        self.timeout_spin.setSingleStep(0.5)
        self.timeout_spin.setValue(4.0)
        to_row.addWidget(to_lbl)
        to_row.addWidget(self.timeout_spin)
        to_row.addStretch()
        perf_layout.addLayout(to_row)

        layout.addWidget(perf_card)

        # 4. Save & Reset Action Buttons
        actions_row = QHBoxLayout()
        actions_row.setSpacing(12)

        self.save_btn = QPushButton("💾 Save Changes")
        self.save_btn.setProperty("class", "primaryBtn")
        self.save_btn.setMinimumHeight(38)
        self.save_btn.clicked.connect(self._save_settings)
        actions_row.addWidget(self.save_btn)

        self.reset_btn = QPushButton("🔄 Reset to University Defaults")
        self.reset_btn.setProperty("class", "secondaryBtn")
        self.reset_btn.setMinimumHeight(38)
        self.reset_btn.clicked.connect(self._reset_defaults)
        actions_row.addWidget(self.reset_btn)

        actions_row.addStretch()
        layout.addLayout(actions_row)
        layout.addStretch()

        scroll.setWidget(container)
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(scroll)

        self._refresh_windows_proxy_info()

    def load_values(self) -> None:
        self.host_input.setText(self.settings.proxy_host)
        self.port_spin.setValue(self.settings.proxy_port)
        self.timeout_spin.setValue(self.settings.timeout_seconds)

    def _save_settings(self) -> None:
        host = self.host_input.text().strip()
        port = self.port_spin.value()
        timeout = self.timeout_spin.value()

        if not self.settings.is_valid_host(host):
            QMessageBox.warning(self, "Invalid Host", f"'{host}' is not a valid IP address or hostname.")
            return

        try:
            self.settings.proxy_host = host
            self.settings.proxy_port = port
            self.settings.timeout_seconds = timeout
            self.settings.save()
            self.settings_updated.emit()
            QMessageBox.information(self, "Settings Saved", "Proxy settings have been saved successfully.")
        except Exception as e:
            QMessageBox.critical(self, "Error Saving Settings", str(e))

    def _reset_defaults(self) -> None:
        reply = QMessageBox.question(
            self,
            "Confirm Reset",
            "Reset proxy settings back to default (192.168.16.2:3128)?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self.settings.reset_to_defaults()
            self.load_values()
            self.settings_updated.emit()
            self.proxy_test_status.setText("")
            self._refresh_windows_proxy_info()

    def _test_proxy_reachability(self) -> None:
        host = self.host_input.text().strip()
        port = self.port_spin.value()
        timeout = self.timeout_spin.value()

        self.proxy_test_status.setText("Testing connection...")
        self.proxy_test_status.setStyleSheet("color: #FBBF24;")
        QApplication.processEvents()

        checker = ProxyCheck(timeout=timeout)
        result = checker.run(host, port)

        if result.status == "PASS":
            lat = f"{result.latency_ms}ms" if result.latency_ms else ""
            self.proxy_test_status.setText(f"✅ Reachable ({lat}) — {result.detail}")
            self.proxy_test_status.setStyleSheet("color: #34D399; font-weight: 600;")
        else:
            self.proxy_test_status.setText(f"❌ Failed — {result.detail}")
            self.proxy_test_status.setStyleSheet("color: #F87171; font-weight: 600;")

    def _refresh_windows_proxy_info(self) -> None:
        sys_proxy = get_windows_system_proxy()
        if not sys_proxy["is_windows"]:
            self.win_status_lbl.setText("Non-Windows OS. System proxy comparison not applicable.")
            self.use_win_proxy_btn.setEnabled(False)
            return

        if sys_proxy["enabled"]:
            srv = sys_proxy["server"]
            self.win_status_lbl.setText(
                f"<b>Status:</b> Enabled in Windows Settings<br/>"
                f"<b>Configured Server:</b> <code>{srv}</code><br/>"
                f"<i>Apps using system proxy settings will route traffic through this server.</i>"
            )
            self.use_win_proxy_btn.setEnabled(True)
        else:
            self.win_status_lbl.setText(
                "<b>Status:</b> <font color='#F87171'><b>Disabled</b></font> in Windows Settings.<br/>"
                "<i>Windows system proxy is currently turned OFF. Browser/system apps may attempt direct connections and fail on campus Wi-Fi.</i>"
            )
            self.use_win_proxy_btn.setEnabled(False)

    def _apply_windows_proxy_to_inputs(self) -> None:
        sys_proxy = get_windows_system_proxy()
        if sys_proxy["host"]:
            self.host_input.setText(str(sys_proxy["host"]))
        if sys_proxy["port"]:
            self.port_spin.setValue(int(sys_proxy["port"]))
        QMessageBox.information(self, "Applied", "Loaded host and port from Windows Internet Settings. Click 'Save Changes' to apply.")
