"""
Main Window for University Wi-Fi Connectivity Manager.
"""

from __future__ import annotations

import logging
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ...data.db import DatabaseManager
from ...data.settings_store import SettingsStore
from ...utils.config import APP_DISPLAY_NAME, APP_VERSION, get_resources_dir
from .dashboard_view import DashboardView
from .history_view import HistoryView
from .settings_view import SettingsView

logger = logging.getLogger("UniWiFiManager.MainWindow")


class MainWindow(QMainWindow):
    """Primary application window with sidebar navigation and view stack."""

    def __init__(self, db: DatabaseManager, settings: SettingsStore):
        super().__init__()
        self.db = db
        self.settings = settings

        self.setWindowTitle(f"{APP_DISPLAY_NAME} v{APP_VERSION}")
        self.resize(1100, 740)
        self.setMinimumSize(920, 600)

        self._init_ui()
        self._apply_theme()

    def _init_ui(self) -> None:
        central_widget = QWidget(self)
        central_widget.setObjectName("centralWidget")
        self.setCentralWidget(central_widget)

        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # 1. Sidebar Frame
        sidebar = QFrame()
        sidebar.setObjectName("sidebarFrame")
        sidebar.setFixedWidth(240)
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(16, 20, 16, 20)
        sb_layout.setSpacing(12)

        # App Brand Header
        app_title = QLabel("UniWiFi Manager")
        app_title.setStyleSheet("font-size: 17px; font-weight: 800; color: #FFFFFF; letter-spacing: -0.5px;")
        sb_layout.addWidget(app_title)

        app_sub = QLabel("Campus Proxy Diagnostics")
        app_sub.setStyleSheet("font-size: 11px; color: #94A3B8; margin-top: -6px;")
        sb_layout.addWidget(app_sub)

        # Scope badge
        badge_lbl = QLabel("🛡️ NON-BYPASS COMPLIANT")
        badge_lbl.setStyleSheet(
            "background-color: #064E3B; color: #34D399; font-size: 10px; font-weight: 700; "
            "border: 1px solid #059669; border-radius: 6px; padding: 3px 6px; margin-top: 4px;"
        )
        badge_lbl.setAlignment(Qt.AlignCenter)
        sb_layout.addWidget(badge_lbl)

        sb_layout.addSpacing(16)

        # Navigation Button Group
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)

        self.btn_dashboard = QPushButton("📊  Dashboard")
        self.btn_dashboard.setProperty("class", "navBtn")
        self.btn_dashboard.setCheckable(True)
        self.btn_dashboard.setChecked(True)
        self.nav_group.addButton(self.btn_dashboard, 0)
        sb_layout.addWidget(self.btn_dashboard)

        self.btn_settings = QPushButton("⚙️  Proxy Settings")
        self.btn_settings.setProperty("class", "navBtn")
        self.btn_settings.setCheckable(True)
        self.nav_group.addButton(self.btn_settings, 1)
        sb_layout.addWidget(self.btn_settings)

        self.btn_history = QPushButton("📜  Diagnostic History")
        self.btn_history.setProperty("class", "navBtn")
        self.btn_history.setCheckable(True)
        self.nav_group.addButton(self.btn_history, 2)
        sb_layout.addWidget(self.btn_history)

        self.nav_group.idClicked.connect(self._on_nav_clicked)

        sb_layout.addStretch()

        # Sidebar Footer: Active Proxy & Version
        self.proxy_status_badge = QLabel(f"Proxy: {self.settings.proxy_host}:{self.settings.proxy_port}")
        self.proxy_status_badge.setWordWrap(True)
        self.proxy_status_badge.setStyleSheet(
            "background-color: #0F172A; color: #94A3B8; font-size: 11px; "
            "border: 1px solid #334155; border-radius: 6px; padding: 8px;"
        )
        sb_layout.addWidget(self.proxy_status_badge)

        version_lbl = QLabel(f"Version {APP_VERSION}")
        version_lbl.setStyleSheet("color: #64748B; font-size: 11px; text-align: center;")
        version_lbl.setAlignment(Qt.AlignCenter)
        sb_layout.addWidget(version_lbl)

        main_layout.addWidget(sidebar)

        # 2. Main Stacked Content Views
        self.stack = QStackedWidget()

        self.dashboard_view = DashboardView(self.db, self.settings)
        self.settings_view = SettingsView(self.settings)
        self.history_view = HistoryView(self.db)

        # Wire settings updates to live views
        self.settings_view.settings_updated.connect(self._on_settings_updated)
        # Wire diagnostic completion to refresh history
        self.dashboard_view.diagnostic_finished_signal.connect(lambda _: self.history_view.refresh_history())

        self.stack.addWidget(self.dashboard_view)
        self.stack.addWidget(self.settings_view)
        self.stack.addWidget(self.history_view)

        main_layout.addWidget(self.stack)

    def _on_nav_clicked(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        if index == 2:  # History view
            self.history_view.refresh_history()

    def _on_settings_updated(self) -> None:
        self.proxy_status_badge.setText(f"Proxy: {self.settings.proxy_host}:{self.settings.proxy_port}")
        self.dashboard_view.status_msg_lbl.setText("Approved Proxy: " + self.settings.proxy_url)

    def _apply_theme(self) -> None:
        theme_path = get_resources_dir() / "styles" / "theme.qss"
        if theme_path.exists():
            try:
                with open(theme_path, "r", encoding="utf-8") as f:
                    self.setStyleSheet(f.read())
            except Exception as e:
                logger.error(f"Failed to load theme: {e}")
