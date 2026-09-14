"""
Native Desktop GUI for University Wi-Fi Connectivity Manager using Python Standard Library Tkinter.
Zero external GUI dependencies; immune to browser proxy interception.
Features multiple curated, human-crafted color themes with real-time switching.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from ..data.db import DatabaseManager
from ..data.settings_store import SettingsStore
from ..engine.diagnostic_engine import DiagnosticEngineRunner
from ..engine.models import (
    ClassificationCode,
    DiagnosticRun,
    ServiceDefinition,
    TestCategory,
    TestResult,
    TestStatus,
)
from ..report.report_builder import ReportBuilder
from ..tests_net.proxy_check import ProxyCheck
from ..tests_net.service_check import ServiceCheck
from ..utils.config import APP_DISPLAY_NAME, APP_VERSION
from ..utils.win_proxy import (
    detect_active_network_mode,
    get_windows_system_proxy,
    set_windows_system_proxy_enabled,
)

logger = logging.getLogger("UniWiFiManager.TkGUI")

# Curated, bespoke color themes (no generic AI purple)
THEMES = {
    "Emerald Mint (Dark)": {
        "bg": "#11141A",
        "surface": "#181D26",
        "surface_alt": "#212836",
        "border": "#2C3547",
        "text": "#F3F7FA",
        "text_muted": "#8A99AD",
        "primary": "#10B981",
        "primary_hover": "#059669",
        "primary_text": "#FFFFFF",
        "success": "#10B981",
        "success_bg": "#064E3B",
        "success_text": "#34D399",
        "warning": "#F59E0B",
        "warning_bg": "#78350F",
        "warning_text": "#FBBF24",
        "danger": "#EF4444",
        "danger_bg": "#7F1D1D",
        "danger_text": "#F87171",
    },
    "Sapphire Slate (Dark)": {
        "bg": "#0B0F19",
        "surface": "#121A2B",
        "surface_alt": "#1A253D",
        "border": "#253456",
        "text": "#F8FAFC",
        "text_muted": "#8EA0B8",
        "primary": "#3B82F6",
        "primary_hover": "#2563EB",
        "primary_text": "#FFFFFF",
        "success": "#10B981",
        "success_bg": "#064E3B",
        "success_text": "#34D399",
        "warning": "#F59E0B",
        "warning_bg": "#78350F",
        "warning_text": "#FCD34D",
        "danger": "#EF4444",
        "danger_bg": "#7F1D1D",
        "danger_text": "#FCA5A5",
    },
    "Ocean Blue (Dark)": {
        "bg": "#0A0F1A",
        "surface": "#111B2E",
        "surface_alt": "#182742",
        "border": "#23375C",
        "text": "#F0F6FC",
        "text_muted": "#8B9BB4",
        "primary": "#2563EB",
        "primary_hover": "#1D4ED8",
        "primary_text": "#FFFFFF",
        "success": "#10B981",
        "success_bg": "#064E3B",
        "success_text": "#34D399",
        "warning": "#F59E0B",
        "warning_bg": "#78350F",
        "warning_text": "#FBBF24",
        "danger": "#EF4444",
        "danger_bg": "#7F1D1D",
        "danger_text": "#F87171",
    },
    "Solar Amber (Dark)": {
        "bg": "#121214",
        "surface": "#1C1C20",
        "surface_alt": "#26262D",
        "border": "#363640",
        "text": "#FFFDF5",
        "text_muted": "#A3A39E",
        "primary": "#F59E0B",
        "primary_hover": "#D97706",
        "primary_text": "#000000",
        "success": "#10B981",
        "success_bg": "#064E3B",
        "success_text": "#34D399",
        "warning": "#F59E0B",
        "warning_bg": "#78350F",
        "warning_text": "#FCD34D",
        "danger": "#EF4444",
        "danger_bg": "#7F1D1D",
        "danger_text": "#FCA5A5",
    },
    "Cyberpunk Midnight (Dark)": {
        "bg": "#070B12",
        "surface": "#0E1524",
        "surface_alt": "#152037",
        "border": "#1E3052",
        "text": "#E2E8F0",
        "text_muted": "#7A8EAE",
        "primary": "#06B6D4",
        "primary_hover": "#0891B2",
        "primary_text": "#070B12",
        "success": "#10B981",
        "success_bg": "#042F2E",
        "success_text": "#2DD4BF",
        "warning": "#FBBF24",
        "warning_bg": "#713F12",
        "warning_text": "#FDE68A",
        "danger": "#F43F5E",
        "danger_bg": "#881337",
        "danger_text": "#FDA4AF",
    },
    "Sunset Charcoal (Dark)": {
        "bg": "#121214",
        "surface": "#1A1A1E",
        "surface_alt": "#24242B",
        "border": "#363640",
        "text": "#FFFDF5",
        "text_muted": "#9C9CA6",
        "primary": "#F97316",
        "primary_hover": "#EA580C",
        "primary_text": "#FFFFFF",
        "success": "#10B981",
        "success_bg": "#064E3B",
        "success_text": "#34D399",
        "warning": "#F59E0B",
        "warning_bg": "#78350F",
        "warning_text": "#FCD34D",
        "danger": "#EF4444",
        "danger_bg": "#7F1D1D",
        "danger_text": "#FCA5A5",
    },
    "Nordic Clean (Light)": {
        "bg": "#F4F6F9",
        "surface": "#FFFFFF",
        "surface_alt": "#E9ECEF",
        "border": "#CBD5E1",
        "text": "#0F172A",
        "text_muted": "#64748B",
        "primary": "#059669",
        "primary_hover": "#047857",
        "primary_text": "#FFFFFF",
        "success": "#059669",
        "success_bg": "#D1FAE5",
        "success_text": "#065F46",
        "warning": "#D97706",
        "warning_bg": "#FEF3C7",
        "warning_text": "#92400E",
        "danger": "#DC2626",
        "danger_bg": "#FEE2E2",
        "danger_text": "#991B1B",
    },
    "Minimal Pearl (Light)": {
        "bg": "#F8FAFC",
        "surface": "#FFFFFF",
        "surface_alt": "#EEF2F6",
        "border": "#CBD5E1",
        "text": "#0F172A",
        "text_muted": "#64748B",
        "primary": "#2563EB",
        "primary_hover": "#1D4ED8",
        "primary_text": "#FFFFFF",
        "success": "#059669",
        "success_bg": "#D1FAE5",
        "success_text": "#065F46",
        "warning": "#D97706",
        "warning_bg": "#FEF3C7",
        "warning_text": "#92400E",
        "danger": "#DC2626",
        "danger_bg": "#FEE2E2",
        "danger_text": "#991B1B",
    },
}




class TkDiagnosticApp(tk.Tk):
    def __init__(self, db: DatabaseManager, settings: SettingsStore):
        super().__init__()
        self.db = db
        self.settings = settings
        self.services_catalog = ServiceCheck.load_services_catalog()
        self.current_run: DiagnosticRun | None = None
        self._is_running = False

        self.current_theme_name = "Sapphire Slate (Dark)"
        self.C = THEMES[self.current_theme_name]


        self.title(f"{APP_DISPLAY_NAME} v{APP_VERSION}")
        self.geometry("1000x720")
        self.minsize(840, 600)
        self.configure(bg=self.C["bg"])

        self._build_ui()
        self._apply_theme()

    def _apply_theme(self) -> None:
        self.C = THEMES[self.current_theme_name]
        self.configure(bg=self.C["bg"])

        # Update header
        self.header.config(bg=self.C["surface"])
        self.brand_frame.config(bg=self.C["surface"])
        self.icon_lbl.config(bg=self.C["surface"], fg=self.C["primary"])
        self.title_lbl.config(bg=self.C["surface"], fg=self.C["text"])
        self.sub_lbl.config(bg=self.C["surface"], fg=self.C["text_muted"])
        self.badge_frame.config(bg=self.C["success_bg"], highlightbackground=self.C["success"])
        self.badge_lbl.config(bg=self.C["success_bg"], fg=self.C["success_text"])

        # Update tabs
        self.tab_dash.config(bg=self.C["bg"])
        self.tab_settings.config(bg=self.C["bg"])
        self.tab_history.config(bg=self.C["bg"])

        # Update network banner
        self.net_banner.config(bg=self.C["surface"], highlightbackground=self.C["border"])
        self.net_banner_title.config(bg=self.C["surface"], fg=self.C["text"])
        self.lbl_net_mode_status.config(bg=self.C["surface"], fg=self.C["text_muted"])
        self.btn_dash_autofix.config(bg=self.C["primary"], fg=self.C["primary_text"])
        self.btn_dash_mobile.config(bg=self.C["surface_alt"], fg=self.C["success_text"])
        self.btn_dash_campus.config(bg=self.C["surface_alt"], fg=self.C["primary"])


        # Update controls
        self.ctrl_frame.config(bg=self.C["surface"], highlightbackground=self.C["border"])
        self.row1.config(bg=self.C["surface"])
        self.btn_run_full.config(bg=self.C["primary"], fg=self.C["primary_text"], activebackground=self.C["primary_hover"])
        self.btn_test_svc.config(bg=self.C["surface_alt"], fg=self.C["text"], activebackground=self.C["border"])
        self.lbl_target.config(bg=self.C["surface"], fg=self.C["text_muted"])
        self.proxy_status_lbl.config(bg=self.C["surface"], fg=self.C["text_muted"])
        self.custom_entry.config(bg=self.C["surface_alt"], fg=self.C["text"], highlightbackground=self.C["border"])


        # Update verdict
        if not self.current_run:
            self.verdict_frame.config(bg=self.C["surface"], highlightbackground=self.C["border"])
            self.verdict_title.config(bg=self.C["surface"], fg=self.C["text"])
            self.verdict_desc.config(bg=self.C["surface"], fg=self.C["text_muted"])

        # Update cards
        self.cards_container.config(bg=self.C["bg"])
        for cat, c in self.cards.items():
            c["frame"].config(bg=self.C["surface"], highlightbackground=self.C["border"])
            c["top"].config(bg=self.C["surface"])
            c["title"].config(bg=self.C["surface"], fg=self.C["text"])
            c["badge"].config(bg=self.C["surface_alt"], fg=self.C["text_muted"])
            c["detail"].config(bg=self.C["surface"], fg=self.C["text_muted"])

        # Update settings tab
        self.p_card.config(bg=self.C["surface"], highlightbackground=self.C["border"])
        self.p_title.config(bg=self.C["surface"], fg=self.C["text"])
        self.p_desc.config(bg=self.C["surface"], fg=self.C["text_muted"])
        self.fields.config(bg=self.C["surface"])
        self.lbl_host.config(bg=self.C["surface"], fg=self.C["text"])
        self.lbl_port.config(bg=self.C["surface"], fg=self.C["text"])
        self.entry_host.config(bg=self.C["surface_alt"], fg=self.C["text"], highlightbackground=self.C["border"])
        self.entry_port.config(bg=self.C["surface_alt"], fg=self.C["text"], highlightbackground=self.C["border"])
        self.btn_save.config(bg=self.C["primary"], fg=self.C["primary_text"])
        self.btn_test_p.config(bg=self.C["surface_alt"], fg=self.C["text"])
        self.btn_reset_p.config(bg=self.C["surface_alt"], fg=self.C["text"])
        self.lbl_proxy_test.config(bg=self.C["surface"])

        self.w_card.config(bg=self.C["surface"], highlightbackground=self.C["border"])
        self.w_title.config(bg=self.C["surface"], fg=self.C["text"])
        self.lbl_win_proxy.config(bg=self.C["surface"], fg=self.C["text_muted"])

        # Update history tab
        self.h_card.config(bg=self.C["surface"], highlightbackground=self.C["border"])
        self.top_h.config(bg=self.C["surface"])
        self.h_title.config(bg=self.C["surface"], fg=self.C["text"])
        self.btn_refresh.config(bg=self.C["surface_alt"], fg=self.C["text"])

        # Re-render run if one was loaded
        if self.current_run:
            self._update_ui_with_run(self.current_run)

    def _build_ui(self) -> None:
        # Header bar
        self.header = tk.Frame(self, bg=self.C["surface"], height=56)
        self.header.pack(fill=tk.X, side=tk.TOP)

        self.brand_frame = tk.Frame(self.header, bg=self.C["surface"])
        self.brand_frame.pack(side=tk.LEFT, padx=16, pady=8)

        self.icon_lbl = tk.Label(self.brand_frame, text="🌐", font=("Segoe UI", 15), bg=self.C["surface"], fg=self.C["primary"])
        self.icon_lbl.pack(side=tk.LEFT, padx=(0, 8))

        self.title_lbl = tk.Label(self.brand_frame, text="UniWiFi Manager", font=("Segoe UI", 12, "bold"), bg=self.C["surface"], fg=self.C["text"])
        self.title_lbl.pack(side=tk.LEFT)

        self.sub_lbl = tk.Label(self.brand_frame, text=" | Campus Network Diagnostics", font=("Segoe UI", 10), bg=self.C["surface"], fg=self.C["text_muted"])
        self.sub_lbl.pack(side=tk.LEFT)

        # Right side: Theme Selector + Badge
        right_frame = tk.Frame(self.header, bg=self.C["surface"])
        right_frame.pack(side=tk.RIGHT, padx=16, pady=8)

        tk.Label(right_frame, text="🎨 Theme:", font=("Segoe UI", 9), bg=self.C["surface"], fg=self.C["text_muted"]).pack(side=tk.LEFT, padx=(0, 4))
        self.theme_var = tk.StringVar(value=self.current_theme_name)
        self.theme_combo = ttk.Combobox(right_frame, textvariable=self.theme_var, values=list(THEMES.keys()), state="readonly", width=18)
        self.theme_combo.pack(side=tk.LEFT, padx=(0, 12))
        self.theme_combo.bind("<<ComboboxSelected>>", self._on_theme_changed)

        self.badge_frame = tk.Frame(right_frame, bg=self.C["success_bg"], highlightbackground=self.C["success"], highlightthickness=1, padx=8, pady=3)
        self.badge_frame.pack(side=tk.LEFT)
        self.badge_lbl = tk.Label(self.badge_frame, text="🛡️ APPROVED PROXY", font=("Segoe UI", 9, "bold"), bg=self.C["success_bg"], fg=self.C["success_text"])
        self.badge_lbl.pack()

        # Notebook Tabs
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=16, pady=12)

        self.tab_dash = tk.Frame(self.notebook, bg=self.C["bg"])
        self.tab_settings = tk.Frame(self.notebook, bg=self.C["bg"])
        self.tab_history = tk.Frame(self.notebook, bg=self.C["bg"])

        self.notebook.add(self.tab_dash, text="  📊 Diagnostic Dashboard  ")
        self.notebook.add(self.tab_settings, text="  ⚙️ Proxy Settings  ")
        self.notebook.add(self.tab_history, text="  📜 History & Reports  ")

        self._build_dashboard_tab()
        self._build_settings_tab()
        self._build_history_tab()

    def _build_dashboard_tab(self) -> None:
        # Quick Network Mode Switcher Banner (Campus vs Mobile/Home)
        self.net_banner = tk.Frame(
            self.tab_dash,
            bg=self.C["surface"],
            highlightbackground=self.C["border"],
            highlightthickness=1,
            padx=14,
            pady=10,
        )
        self.net_banner.pack(fill=tk.X, pady=(0, 10))

        net_left = tk.Frame(self.net_banner, bg=self.C["surface"])
        net_left.pack(side=tk.LEFT, fill=tk.Y)

        self.net_banner_title = tk.Label(
            net_left,
            text="📡 Network Environment & 1-Click Mode Switcher",
            font=("Segoe UI", 10, "bold"),
            bg=self.C["surface"],
            fg=self.C["text"],
        )
        self.net_banner_title.pack(anchor=tk.W)

        self.lbl_net_mode_status = tk.Label(
            net_left,
            text="Detecting network status...",
            font=("Segoe UI", 9),
            bg=self.C["surface"],
            fg=self.C["text_muted"],
        )
        self.lbl_net_mode_status.pack(anchor=tk.W, pady=(2, 0))

        net_right = tk.Frame(self.net_banner, bg=self.C["surface"])
        net_right.pack(side=tk.RIGHT)

        self.btn_dash_autofix = tk.Button(
            net_right,
            text="⚡ Auto-Detect & Fix",
            font=("Segoe UI", 9, "bold"),
            bg=self.C["primary"],
            fg=self.C["primary_text"],
            relief=tk.FLAT,
            padx=12,
            pady=5,
            cursor="hand2",
            command=self._auto_detect_and_fix,
        )
        self.btn_dash_autofix.pack(side=tk.LEFT, padx=(0, 8))

        self.btn_dash_mobile = tk.Button(
            net_right,
            text="📱 Mobile Mode (Proxy OFF)",
            font=("Segoe UI", 9, "bold"),
            bg=self.C["surface_alt"],
            fg=self.C["success_text"],
            relief=tk.FLAT,
            padx=10,
            pady=5,
            cursor="hand2",
            command=self._set_home_proxy_mode,
        )
        self.btn_dash_mobile.pack(side=tk.LEFT, padx=(0, 8))

        self.btn_dash_campus = tk.Button(
            net_right,
            text="🏫 Campus Mode (Proxy ON)",
            font=("Segoe UI", 9, "bold"),
            bg=self.C["surface_alt"],
            fg=self.C["primary"],
            relief=tk.FLAT,
            padx=10,
            pady=5,
            cursor="hand2",
            command=self._set_campus_proxy_mode,
        )
        self.btn_dash_campus.pack(side=tk.LEFT)


        self.ctrl_frame = tk.Frame(self.tab_dash, bg=self.C["surface"], highlightbackground=self.C["border"], highlightthickness=1, padx=14, pady=12)
        self.ctrl_frame.pack(fill=tk.X, pady=(0, 10))

        self.row1 = tk.Frame(self.ctrl_frame, bg=self.C["surface"])
        self.row1.pack(fill=tk.X)


        self.btn_run_full = tk.Button(
            self.row1,
            text="▶  Run Full Diagnostic",
            font=("Segoe UI", 10, "bold"),
            bg=self.C["primary"],
            fg=self.C["primary_text"],
            relief=tk.FLAT,
            padx=14,
            pady=6,
            cursor="hand2",
            command=self._start_full_diagnostic,
        )
        self.btn_run_full.pack(side=tk.LEFT, padx=(0, 14))

        self.lbl_target = tk.Label(self.row1, text="Test Target:", bg=self.C["surface"], fg=self.C["text_muted"], font=("Segoe UI", 10))
        self.lbl_target.pack(side=tk.LEFT, padx=(0, 6))

        svc_options = ["Full General Suite"] + [f"{s.name} ({s.category})" for s in self.services_catalog] + ["Custom Domain / IP..."]
        self.svc_var = tk.StringVar(value="Full General Suite")
        self.svc_combo = ttk.Combobox(self.row1, textvariable=self.svc_var, values=svc_options, state="readonly", width=26)
        self.svc_combo.pack(side=tk.LEFT, padx=(0, 8))
        self.svc_combo.bind("<<ComboboxSelected>>", self._on_service_select)

        self.custom_entry = tk.Entry(self.row1, bg=self.C["surface_alt"], fg=self.C["text"], insertbackground=self.C["text"], relief=tk.FLAT, highlightbackground=self.C["border"], highlightthickness=1, width=20)

        self.btn_test_svc = tk.Button(
            self.row1,
            text="Test Target",
            font=("Segoe UI", 9, "bold"),
            bg=self.C["surface_alt"],
            fg=self.C["text"],
            relief=tk.FLAT,
            padx=10,
            pady=5,
            cursor="hand2",
            command=self._start_service_diagnostic,
        )
        self.btn_test_svc.pack(side=tk.LEFT, padx=(0, 10))

        self.prog_bar = ttk.Progressbar(self.ctrl_frame, mode="indeterminate")

        self.proxy_status_lbl = tk.Label(self.ctrl_frame, text=f"Approved Proxy: {self.settings.proxy_url}", bg=self.C["surface"], fg=self.C["text_muted"], font=("Segoe UI", 9))
        self.proxy_status_lbl.pack(anchor=tk.W, pady=(8, 0))

        # Verdict Banner
        self.verdict_frame = tk.Frame(self.tab_dash, bg=self.C["surface"], highlightbackground=self.C["border"], highlightthickness=1, padx=14, pady=10)
        self.verdict_frame.pack(fill=tk.X, pady=(0, 10))

        self.verdict_title = tk.Label(self.verdict_frame, text="System Ready for Diagnostics", font=("Segoe UI", 11, "bold"), bg=self.C["surface"], fg=self.C["text"])
        self.verdict_title.pack(anchor=tk.W)

        self.verdict_desc = tk.Label(
            self.verdict_frame,
            text="Click 'Run Full Diagnostic' above to analyze local network link, university proxy (192.168.16.2:3128), DNS resolver, HTTPS/TLS integrity, and WebSocket capabilities.",
            font=("Segoe UI", 9),
            bg=self.C["surface"],
            fg=self.C["text_muted"],
            wraplength=900,
            justify=tk.LEFT,
        )
        self.verdict_desc.pack(anchor=tk.W, pady=(2, 0))

        # 6 Status Cards Grid
        self.cards_container = tk.Frame(self.tab_dash, bg=self.C["bg"])
        self.cards_container.pack(fill=tk.BOTH, expand=True)

        self.cards = {}
        card_defs = [
            ("NETWORK", "🌐 Local Network Adapter", 0, 0),
            ("PROXY", "🛡️ University Proxy", 0, 1),
            ("DNS", "🔍 DNS Resolution", 0, 2),
            ("HTTPS", "🔒 HTTPS & TLS Security", 1, 0),
            ("WEBSOCKET", "💬 WebSocket Tunnel", 1, 1),
            ("TCP", "⚡ TCP Port Reachability", 1, 2),
        ]

        for cat, title, row, col in card_defs:
            f = tk.Frame(self.cards_container, bg=self.C["surface"], highlightbackground=self.C["border"], highlightthickness=1, padx=12, pady=10)
            f.grid(row=row, column=col, sticky="nsew", padx=4, pady=4)
            self.cards_container.grid_columnconfigure(col, weight=1)
            self.cards_container.grid_rowconfigure(row, weight=1)

            top = tk.Frame(f, bg=self.C["surface"])
            top.pack(fill=tk.X)

            t_lbl = tk.Label(top, text=title, font=("Segoe UI", 10, "bold"), bg=self.C["surface"], fg=self.C["text"])
            t_lbl.pack(side=tk.LEFT)
            badge = tk.Label(top, text="READY", font=("Consolas", 8, "bold"), bg=self.C["surface_alt"], fg=self.C["text_muted"], padx=6, pady=1)
            badge.pack(side=tk.RIGHT)

            det = tk.Label(f, text="Waiting for diagnostic test...", font=("Segoe UI", 8), bg=self.C["surface"], fg=self.C["text_muted"], wraplength=260, justify=tk.LEFT)
            det.pack(anchor=tk.NW, pady=(6, 0))

            self.cards[cat] = {"badge": badge, "detail": det, "frame": f, "top": top, "title": t_lbl}

        # Recommendations Box
        self.recs_frame = tk.Frame(self.tab_dash, bg=self.C["surface"], highlightbackground=self.C["border"], highlightthickness=1, padx=12, pady=10)
        self.recs_header = tk.Label(self.recs_frame, text="💡 Recommended Actions & Self-Help Fixes", font=("Segoe UI", 10, "bold"), bg=self.C["surface"], fg=self.C["warning_text"])
        self.recs_header.pack(anchor=tk.W)

        self.recs_body = tk.Label(self.recs_frame, text="", font=("Segoe UI", 9), bg=self.C["surface"], fg=self.C["text"], wraplength=900, justify=tk.LEFT)
        self.recs_body.pack(anchor=tk.W, pady=(4, 8))

        act_row = tk.Frame(self.recs_frame, bg=self.C["surface"])
        act_row.pack(fill=tk.X)

        tk.Button(act_row, text="📋 Copy IT Ticket", font=("Segoe UI", 9, "bold"), bg=self.C["primary"], fg=self.C["primary_text"], relief=tk.FLAT, padx=10, pady=4, cursor="hand2", command=self._copy_ticket).pack(side=tk.LEFT, padx=(0, 8))
        tk.Button(act_row, text="📄 Export PDF Report", font=("Segoe UI", 9), bg=self.C["surface_alt"], fg=self.C["text"], relief=tk.FLAT, padx=10, pady=4, cursor="hand2", command=self._export_pdf).pack(side=tk.LEFT, padx=(0, 8))
        tk.Button(act_row, text="💾 Export JSON", font=("Segoe UI", 9), bg=self.C["surface_alt"], fg=self.C["text"], relief=tk.FLAT, padx=10, pady=4, cursor="hand2", command=self._export_json).pack(side=tk.LEFT)

    def _build_settings_tab(self) -> None:
        self.p_card = tk.Frame(self.tab_settings, bg=self.C["surface"], highlightbackground=self.C["border"], highlightthickness=1, padx=18, pady=16)
        self.p_card.pack(fill=tk.X, pady=(0, 12))

        self.p_title = tk.Label(self.p_card, text="🛡️ Approved University Proxy Configuration", font=("Segoe UI", 12, "bold"), bg=self.C["surface"], fg=self.C["text"])
        self.p_title.pack(anchor=tk.W)
        self.p_desc = tk.Label(self.p_card, text="Configure the IP address and port of the university proxy server. All tests route strictly through this target.", font=("Segoe UI", 9), bg=self.C["surface"], fg=self.C["text_muted"])
        self.p_desc.pack(anchor=tk.W, pady=(2, 12))

        self.fields = tk.Frame(self.p_card, bg=self.C["surface"])
        self.fields.pack(fill=tk.X)

        self.lbl_host = tk.Label(self.fields, text="Proxy Host / IP:", bg=self.C["surface"], fg=self.C["text"])
        self.lbl_host.grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.entry_host = tk.Entry(self.fields, bg=self.C["surface_alt"], fg=self.C["text"], insertbackground=self.C["text"], relief=tk.FLAT, highlightbackground=self.C["border"], highlightthickness=1, width=24)
        self.entry_host.insert(0, self.settings.proxy_host)
        self.entry_host.grid(row=0, column=1, padx=(0, 20))

        self.lbl_port = tk.Label(self.fields, text="Port:", bg=self.C["surface"], fg=self.C["text"])
        self.lbl_port.grid(row=0, column=2, sticky="w", padx=(0, 8))
        self.entry_port = tk.Entry(self.fields, bg=self.C["surface_alt"], fg=self.C["text"], insertbackground=self.C["text"], relief=tk.FLAT, highlightbackground=self.C["border"], highlightthickness=1, width=8)
        self.entry_port.insert(0, str(self.settings.proxy_port))
        self.entry_port.grid(row=0, column=3)

        btn_row = tk.Frame(self.p_card, bg=self.C["surface"])
        btn_row.pack(fill=tk.X, pady=(14, 0))

        self.btn_save = tk.Button(btn_row, text="💾 Save Changes", font=("Segoe UI", 9, "bold"), bg=self.C["primary"], fg=self.C["primary_text"], relief=tk.FLAT, padx=12, pady=5, cursor="hand2", command=self._save_settings)
        self.btn_save.pack(side=tk.LEFT, padx=(0, 8))

        self.btn_test_p = tk.Button(btn_row, text="⚡ Test Proxy Reachability", font=("Segoe UI", 9), bg=self.C["surface_alt"], fg=self.C["text"], relief=tk.FLAT, padx=10, pady=5, cursor="hand2", command=self._test_proxy_reachability)
        self.btn_test_p.pack(side=tk.LEFT, padx=(0, 8))

        self.btn_reset_p = tk.Button(btn_row, text="🔄 Reset Defaults (192.168.16.2:3128)", font=("Segoe UI", 9), bg=self.C["surface_alt"], fg=self.C["text"], relief=tk.FLAT, padx=10, pady=5, cursor="hand2", command=self._reset_settings)
        self.btn_reset_p.pack(side=tk.LEFT)

        self.lbl_proxy_test = tk.Label(btn_row, text="", bg=self.C["surface"], font=("Segoe UI", 9))
        self.lbl_proxy_test.pack(side=tk.LEFT, padx=10)

        # Windows OS Proxy Comparison & 1-Click Switcher
        self.w_card = tk.Frame(self.tab_settings, bg=self.C["surface"], highlightbackground=self.C["border"], highlightthickness=1, padx=18, pady=16)
        self.w_card.pack(fill=tk.X)

        self.w_title = tk.Label(self.w_card, text="🪟 Windows OS Proxy Mode & Switcher", font=("Segoe UI", 12, "bold"), bg=self.C["surface"], fg=self.C["text"])
        self.w_title.pack(anchor=tk.W)
        self.lbl_win_proxy = tk.Label(self.w_card, text="Reading Windows settings...", font=("Segoe UI", 9), bg=self.C["surface"], fg=self.C["text_muted"], justify=tk.LEFT)
        self.lbl_win_proxy.pack(anchor=tk.W, pady=(6, 8))

        # Proxy Mode Switch Buttons
        w_btn_row = tk.Frame(self.w_card, bg=self.C["surface"])
        w_btn_row.pack(anchor=tk.W, pady=(4, 0))

        self.btn_set_home = tk.Button(
            w_btn_row,
            text="🏠 Home Wi-Fi Mode (Disable Proxy)",
            font=("Segoe UI", 9, "bold"),
            bg=self.C["success_bg"],
            fg=self.C["success_text"],
            relief=tk.FLAT,
            padx=12,
            pady=5,
            cursor="hand2",
            command=self._set_home_proxy_mode,
        )
        self.btn_set_home.pack(side=tk.LEFT, padx=(0, 10))

        self.btn_set_campus = tk.Button(
            w_btn_row,
            text="🏫 Campus Wi-Fi Mode (Enable 192.168.16.2:3128)",
            font=("Segoe UI", 9, "bold"),
            bg=self.C["surface_alt"],
            fg=self.C["primary"],
            relief=tk.FLAT,
            padx=12,
            pady=5,
            cursor="hand2",
            command=self._set_campus_proxy_mode,
        )
        self.btn_set_campus.pack(side=tk.LEFT)

        self._refresh_win_proxy_info()

    def _build_history_tab(self) -> None:
        self.h_card = tk.Frame(self.tab_history, bg=self.C["surface"], highlightbackground=self.C["border"], highlightthickness=1, padx=14, pady=12)
        self.h_card.pack(fill=tk.BOTH, expand=True)

        self.top_h = tk.Frame(self.h_card, bg=self.C["surface"])
        self.top_h.pack(fill=tk.X, pady=(0, 10))

        self.h_title = tk.Label(self.top_h, text="📜 Past Diagnostic Runs", font=("Segoe UI", 12, "bold"), bg=self.C["surface"], fg=self.C["text"])
        self.h_title.pack(side=tk.LEFT)

        btn_box = tk.Frame(self.top_h, bg=self.C["surface"])
        btn_box.pack(side=tk.RIGHT)

        self.btn_compare_prev = tk.Button(
            btn_box,
            text="⚡ Compare Today vs Previous",
            font=("Segoe UI", 9, "bold"),
            bg=self.C["primary"],
            fg=self.C["primary_text"],
            relief=tk.FLAT,
            padx=10,
            pady=4,
            cursor="hand2",
            command=self._compare_with_previous,
        )
        self.btn_compare_prev.pack(side=tk.LEFT, padx=(0, 6))

        self.btn_compare_sel = tk.Button(
            btn_box,
            text="⚖️ Compare Selected",
            font=("Segoe UI", 9),
            bg=self.C["surface_alt"],
            fg=self.C["text"],
            relief=tk.FLAT,
            padx=10,
            pady=4,
            cursor="hand2",
            command=self._compare_selected_history_runs,
        )
        self.btn_compare_sel.pack(side=tk.LEFT, padx=(0, 6))

        self.btn_refresh = tk.Button(btn_box, text="🔄 Refresh", font=("Segoe UI", 9), bg=self.C["surface_alt"], fg=self.C["text"], relief=tk.FLAT, padx=10, pady=4, command=self._load_history)
        self.btn_refresh.pack(side=tk.LEFT)

        cols = ("id", "date", "status", "diagnosis", "target", "proxy")
        self.tree = ttk.Treeview(self.h_card, columns=cols, show="headings", height=12)
        self.tree.heading("id", text="ID")
        self.tree.heading("date", text="Date & Time")
        self.tree.heading("status", text="Status")
        self.tree.heading("diagnosis", text="Diagnosis / Root Cause")
        self.tree.heading("target", text="Target")
        self.tree.heading("proxy", text="Proxy Tested")

        self.tree.column("id", width=50, anchor=tk.CENTER)
        self.tree.column("date", width=140)
        self.tree.column("status", width=90, anchor=tk.CENTER)
        self.tree.column("diagnosis", width=320)
        self.tree.column("target", width=120)
        self.tree.column("proxy", width=120)
        self.tree.pack(fill=tk.BOTH, expand=True)

        self._load_history()

    def _on_theme_changed(self, event=None) -> None:
        self.current_theme_name = self.theme_var.get()
        self._apply_theme()

    def _on_service_select(self, event=None) -> None:
        val = self.svc_var.get()
        if val == "Custom Domain / IP...":
            self.custom_entry.pack(side=tk.LEFT, padx=(0, 8))
        else:
            self.custom_entry.pack_forget()

    def _start_full_diagnostic(self) -> None:
        self._run_async(service_def=None, custom_target=None)

    def _start_service_diagnostic(self) -> None:
        val = self.svc_var.get()
        if val == "Custom Domain / IP...":
            host = self.custom_entry.get().strip()
            if not host:
                messagebox.showwarning("Input Required", "Please enter a domain or IP to test.")
                return
            self._run_async(service_def=None, custom_target=host)
        elif val == "Full General Suite":
            self._run_async(service_def=None, custom_target=None)
        else:
            svc = next((s for s in self.services_catalog if s.name in val), None)
            self._run_async(service_def=svc, custom_target=None)

    def _run_async(self, service_def: ServiceDefinition | None, custom_target: str | None) -> None:
        if self._is_running:
            return
        self._is_running = True
        self.btn_run_full.config(state=tk.DISABLED, text="⏳ Testing...")
        self.btn_test_svc.config(state=tk.DISABLED)
        self.prog_bar.pack(fill=tk.X, pady=(6, 0))
        self.prog_bar.start(10)
        self.recs_frame.pack_forget()

        for cat, c in self.cards.items():
            c["badge"].config(text="RUNNING", bg=self.C["warning_bg"], fg=self.C["warning_text"])
            c["detail"].config(text="Running diagnostic probe...")

        def _worker():
            runner = DiagnosticEngineRunner(
                proxy_host=self.settings.proxy_host,
                proxy_port=self.settings.proxy_port,
                timeout=self.settings.timeout_seconds,
                target_service=service_def,
                custom_target=custom_target,
            )
            run = runner.run_diagnostics()
            run_id = self.db.save_diagnostic_run(run)
            run.run_id = run_id
            self.after(0, lambda: self._on_diagnostic_complete(run))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_diagnostic_complete(self, run: DiagnosticRun) -> None:
        self._is_running = False
        self.current_run = run
        self.btn_run_full.config(state=tk.NORMAL, text="▶  Run Full Diagnostic")
        self.btn_test_svc.config(state=tk.NORMAL)
        self.prog_bar.stop()
        self.prog_bar.pack_forget()
        self._update_ui_with_run(run)
        self._load_history()

    def _update_ui_with_run(self, run: DiagnosticRun) -> None:
        st = run.display_status
        is_healthy = st == "Healthy"
        is_warning = st == "Warning"
        bg_col = self.C["success_bg"] if is_healthy else (self.C["warning_bg"] if is_warning else self.C["danger_bg"])
        fg_col = self.C["success_text"] if is_healthy else (self.C["warning_text"] if is_warning else self.C["danger_text"])

        self.verdict_frame.config(bg=bg_col)
        self.verdict_title.config(text=f"[{st.upper()}] {run.classification_title}", bg=bg_col, fg=fg_col)
        
        desc_text = run.summary
        if run.what_failed_and_means:
            desc_text += f"\n\n{run.what_failed_and_means}"
        self.verdict_desc.config(text=desc_text, bg=bg_col, fg=self.C["text"])

        for r in run.results:
            cat = r.category.value
            if cat in self.cards:
                c = self.cards[cat]
                if run.classification == ClassificationCode.DIRECT_INTERNET_ACTIVE and r.category == TestCategory.PROXY:
                    c["badge"].config(text="NOT REQUIRED", bg=self.C["surface_alt"], fg=self.C["success_text"])
                    c["detail"].config(text=f"University proxy ({run.proxy_used}) is not needed on Mobile/Home Wi-Fi. Direct internet is active.")
                else:
                    b_st = r.display_status
                    b_bg = self.C["success_bg"] if b_st == "Healthy" else (self.C["warning_bg"] if b_st == "Warning" else self.C["danger_bg"])
                    b_fg = self.C["success_text"] if b_st == "Healthy" else (self.C["warning_text"] if b_st == "Warning" else self.C["danger_text"])
                    lat = f" ({r.latency_ms}ms)" if r.latency_ms is not None else ""
                    c["badge"].config(text=f"{b_st.upper()}{lat}", bg=b_bg, fg=b_fg)
                    
                    card_det = r.detail
                    if r.what_it_means:
                        card_det += f"\n• What it means: {r.what_it_means}"
                    if r.troubleshooting_next_step and r.status != TestStatus.PASS:
                        card_det += f"\n• Next step: {r.troubleshooting_next_step}"
                    c["detail"].config(text=card_det)

        steps = run.troubleshooting_steps or run.recommendations
        if steps:
            rec_str = "\n".join(f"• {x}" for x in steps)
            self.recs_body.config(text=rec_str)
            self.recs_frame.pack(fill=tk.X, pady=(10, 0))

    def _compare_with_previous(self) -> None:
        comp = self.db.get_latest_comparison()
        if not comp:
            messagebox.showinfo("Comparison", "Need at least 2 diagnostic runs in history to perform a comparison.\nRun another test first.")
            return
        self._show_comparison_dialog(comp)

    def _compare_selected_history_runs(self) -> None:
        selected = self.tree.selection()
        if len(selected) != 2:
            messagebox.showinfo("Select 2 Runs", "Please select exactly 2 rows in the history table (hold Ctrl to select two).")
            return
        vals1 = self.tree.item(selected[0], "values")
        vals2 = self.tree.item(selected[1], "values")
        id1 = int(str(vals1[0]).lstrip("#"))
        id2 = int(str(vals2[0]).lstrip("#"))
        r1 = min(id1, id2)
        r2 = max(id1, id2)
        comp = self.db.compare_runs(r1, r2)
        if comp:
            self._show_comparison_dialog(comp)
        else:
            messagebox.showerror("Error", "Could not load selected runs for comparison.")

    def _show_comparison_dialog(self, comp) -> None:
        dlg = tk.Toplevel(self)
        dlg.title(f"Diagnostic Comparison: Run #{comp.run1_id} vs #{comp.run2_id}")
        dlg.geometry("780x520")
        dlg.configure(bg=self.C["bg"])

        f = tk.Frame(dlg, bg=self.C["surface"], padx=14, pady=12)
        f.pack(fill=tk.BOTH, expand=True, padx=12, pady=12)

        tk.Label(f, text=f"📊 Comparison: Run #{comp.run1_id} ({comp.run1_status}) ➔ Run #{comp.run2_id} ({comp.run2_status})", font=("Segoe UI", 12, "bold"), bg=self.C["surface"], fg=self.C["text"]).pack(anchor=tk.W)
        tk.Label(f, text=f"Overall Change: {comp.overall_change} • Baseline: {comp.run1_timestamp[:19].replace('T', ' ')}", font=("Segoe UI", 9), bg=self.C["surface"], fg=self.C["text_muted"]).pack(anchor=tk.W, pady=(2, 6))

        tk.Label(f, text=comp.summary, font=("Segoe UI", 9), bg=self.C["surface_alt"], fg=self.C["text"], wraplength=720, justify=tk.LEFT, padx=8, pady=6).pack(fill=tk.X, pady=(0, 10))

        # Comparison Treeview
        cols = ("name", "st1", "st2", "delta", "note")
        ctree = ttk.Treeview(f, columns=cols, show="headings", height=8)
        ctree.heading("name", text="Diagnostic Layer")
        ctree.heading("st1", text="Baseline (Run 1)")
        ctree.heading("st2", text="Latest (Run 2)")
        ctree.heading("delta", text="Status & Latency Delta")
        ctree.heading("note", text="Analysis")

        ctree.column("name", width=180)
        ctree.column("st1", width=90, anchor=tk.CENTER)
        ctree.column("st2", width=90, anchor=tk.CENTER)
        ctree.column("delta", width=160)
        ctree.column("note", width=200)
        ctree.pack(fill=tk.BOTH, expand=True)

        for item in comp.test_items:
            lat_delta = f" ({item.latency_delta_ms:+d}ms)" if item.latency_delta_ms is not None else ""
            delta_str = f"{item.change_label}{lat_delta}"
            ctree.insert("", tk.END, values=(item.name, item.status1, item.status2, delta_str, item.note))

        btn_box = tk.Frame(f, bg=self.C["surface"])
        btn_box.pack(fill=tk.X, pady=(10, 0))

        def _export_comp_txt():
            out = Path.home() / f"UniWiFi_Comparison_{comp.run1_id}_vs_{comp.run2_id}.txt"
            ReportBuilder.build_comparison_report(comp, out)
            messagebox.showinfo("Exported", f"Comparison report saved to:\n{out}")

        tk.Button(btn_box, text="💾 Export Comparison Report", font=("Segoe UI", 9, "bold"), bg=self.C["primary"], fg=self.C["primary_text"], relief=tk.FLAT, padx=10, pady=4, command=_export_comp_txt).pack(side=tk.LEFT)
        tk.Button(btn_box, text="Close", font=("Segoe UI", 9), bg=self.C["surface_alt"], fg=self.C["text"], relief=tk.FLAT, padx=10, pady=4, command=dlg.destroy).pack(side=tk.RIGHT)

    def _copy_ticket(self) -> None:
        if self.current_run:
            self.clipboard_clear()
            self.clipboard_append(self.current_run.it_ticket_snippet)
            messagebox.showinfo("Copied", "IT Support Ticket copied to clipboard!")

    def _export_pdf(self) -> None:
        if not self.current_run:
            return
        out_path = Path.home() / f"UniWiFi_Report_Run_{self.current_run.run_id or 1}.pdf"
        try:
            ReportBuilder.build_pdf_report(self.current_run, out_path)
            messagebox.showinfo("Report Exported", f"PDF Report saved to:\n{out_path}")
        except Exception as e:
            messagebox.showerror("Export Failed", str(e))

    def _export_json(self) -> None:
        if not self.current_run:
            return
        out_path = Path.home() / f"UniWiFi_Report_Run_{self.current_run.run_id or 1}.json"
        try:
            ReportBuilder.build_json_report(self.current_run, out_path)
            messagebox.showinfo("Report Exported", f"JSON Report saved to:\n{out_path}")
        except Exception as e:
            messagebox.showerror("Export Failed", str(e))

    def _save_settings(self) -> None:
        h = self.entry_host.get().strip()
        p = self.entry_port.get().strip()
        try:
            self.settings.proxy_host = h
            self.settings.proxy_port = int(p)
            self.settings.save()
            self.proxy_status_lbl.config(text=f"Approved Proxy: {self.settings.proxy_url}")
            messagebox.showinfo("Settings Saved", "Proxy settings saved successfully.")
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def _test_proxy_reachability(self) -> None:
        h = self.entry_host.get().strip()
        p = int(self.entry_port.get().strip())
        self.lbl_proxy_test.config(text="Testing...", fg=self.C["warning_text"])
        self.update()

        def _test():
            res = ProxyCheck(timeout=3.0).run(h, p)
            if res.status == TestStatus.PASS:
                self.after(0, lambda: self.lbl_proxy_test.config(text=f"✅ Reachable ({res.latency_ms}ms)", fg=self.C["success_text"]))
            else:
                self.after(0, lambda: self.lbl_proxy_test.config(text="❌ Unreachable", fg=self.C["danger_text"]))

        threading.Thread(target=_test, daemon=True).start()

    def _reset_settings(self) -> None:
        self.settings.reset_to_defaults()
        self.entry_host.delete(0, tk.END)
        self.entry_host.insert(0, self.settings.proxy_host)
        self.entry_port.delete(0, tk.END)
        self.entry_port.insert(0, str(self.settings.proxy_port))
        self.proxy_status_lbl.config(text=f"Approved Proxy: {self.settings.proxy_url}")
        messagebox.showinfo("Reset", "Proxy reset to default 192.168.16.2:3128")

    def _set_home_proxy_mode(self) -> None:
        success, msg = set_windows_system_proxy_enabled(False)
        self._refresh_win_proxy_info()
        if success:
            messagebox.showinfo("Home Wi-Fi Mode", "✅ Windows proxy disabled successfully.\nDirect internet (Home Wi-Fi / Hotspot) is active.")
        else:
            messagebox.showerror("Error", msg)

    def _set_campus_proxy_mode(self) -> None:
        success, msg = set_windows_system_proxy_enabled(True, self.settings.proxy_url_netloc)
        self._refresh_win_proxy_info()
        if success:
            messagebox.showinfo("Campus Wi-Fi Mode", f"✅ Windows proxy enabled for {self.settings.proxy_url_netloc}.\nCampus network routing is active.")
        else:
            messagebox.showerror("Error", msg)

    def _auto_detect_and_fix(self) -> None:
        det = detect_active_network_mode(self.settings.proxy_host, self.settings.proxy_port)
        if det["needs_action"]:
            if det["action_type"] == "disable_proxy":
                set_windows_system_proxy_enabled(False)
                self._refresh_win_proxy_info()
                messagebox.showinfo(
                    "Auto-Fixed for Mobile Hotspot",
                    "Detected Mobile Hotspot / Home Wi-Fi.\n\n"
                    "Windows Proxy has been automatically DISABLED.\n"
                    "Your internet, WhatsApp, and browsers now connect directly!"
                )
            elif det["action_type"] == "enable_proxy":
                set_windows_system_proxy_enabled(True, self.settings.proxy_url_netloc)
                self._refresh_win_proxy_info()
                messagebox.showinfo(
                    "Auto-Fixed for Campus Wi-Fi",
                    f"Detected University Wi-Fi (Proxy reachable).\n\n"
                    f"Windows Proxy has been automatically ENABLED for {self.settings.proxy_url_netloc}.\n"
                    "Campus routing is active!"
                )
        else:
            self._refresh_win_proxy_info()
            messagebox.showinfo(
                "Network & Proxy In Sync",
                f"{det['env_label']}\n\n"
                f"{det['message']}"
            )

    def _refresh_win_proxy_info(self) -> None:
        p = get_windows_system_proxy()
        if p["enabled"]:
            self.lbl_win_proxy.config(
                text=f"🏫 Mode: CAMPUS PROXY ENABLED (Pointing to {p['server']})\n"
                     f"Status: Traffic routes through university proxy. Use this on Campus Wi-Fi.",
                fg=self.C["primary"],
            )
            self.lbl_net_mode_status.config(
                text=f"Windows Proxy is ON ({p['server']}). If on Mobile Hotspot, click 'Mobile Hotspot Mode'.",
                fg=self.C["warning_text"],
            )
        else:
            self.lbl_win_proxy.config(
                text="🏠 Mode: DIRECT INTERNET (Windows Proxy Disabled)\n"
                     "Status: Direct connection active. Use this on Home Wi-Fi / Hotspot (Antigravity & apps work directly).",
                fg=self.C["success_text"],
            )
            self.lbl_net_mode_status.config(
                text="Direct Internet is Active (Windows Proxy OFF). Perfect for Mobile Hotspot & Home Wi-Fi.",
                fg=self.C["success_text"],
            )

    def _load_history(self) -> None:
        for row in self.tree.get_children():
            self.tree.delete(row)
        runs = self.db.get_history(limit=50)
        for r in runs:
            self.tree.insert("", tk.END, values=(
                f"#{r.run_id}",
                r.started_at[:19].replace("T", " "),
                r.display_status,
                r.classification_title,
                r.target_service or "Full Suite",
                r.proxy_used,
            ))


def start_tk_gui(db: DatabaseManager, settings: SettingsStore) -> None:
    app = TkDiagnosticApp(db, settings)
    app.mainloop()

