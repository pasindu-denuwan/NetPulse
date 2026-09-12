"""
Built-in Zero-Dependency Web UI Server for University Wi-Fi Connectivity Manager.
Runs on Python standard library http.server (multi-threaded, instant response).
"""

from __future__ import annotations

import http.server
import json
import logging
from pathlib import Path
import socketserver
import sys
import threading
import urllib.parse
import webbrowser

from ..data.db import DatabaseManager
from ..data.settings_store import SettingsStore
from ..engine.diagnostic_engine import DiagnosticEngineRunner
from ..engine.models import ServiceDefinition
from ..report.report_builder import ReportBuilder
from ..tests_net.service_check import ServiceCheck
from ..utils.config import APP_DISPLAY_NAME, APP_VERSION
from ..utils.win_proxy import (
    compare_with_configured_proxy,
    detect_active_network_mode,
    get_windows_system_proxy,
    set_windows_system_proxy_enabled,
)

logger = logging.getLogger("UniWiFiManager.WebServer")

PORT = 8765


class ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class DiagnosticWebHandler(http.server.BaseHTTPRequestHandler):
    db: DatabaseManager
    settings: SettingsStore

    def log_message(self, format, *args):
        # Suppress standard request spam
        pass

    def _send_json(self, data: any, status_code: int = 200) -> None:
        payload = json.dumps(data).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(payload)

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Connection", "close")
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        if path == "/favicon.ico":
            self.send_response(204)
            self.send_header("Connection", "close")
            self.end_headers()
            return

        if path == "/" or path == "/index.html":
            self._serve_html()
        elif path == "/api/status":
            win_match, win_note = compare_with_configured_proxy(
                self.settings.proxy_host, self.settings.proxy_port
            )
            self._send_json({
                "app_name": APP_DISPLAY_NAME,
                "version": APP_VERSION,
                "proxy_host": self.settings.proxy_host,
                "proxy_port": self.settings.proxy_port,
                "proxy_url": self.settings.proxy_url,
                "timeout_seconds": self.settings.timeout_seconds,
                "windows_proxy": get_windows_system_proxy(),
                "windows_matches": win_match,
                "windows_note": win_note,
                "services": [s.to_dict() for s in ServiceCheck.load_services_catalog()],
            })
        elif path == "/api/history":
            runs = self.db.get_history(limit=50)
            self._send_json([r.to_dict() for r in runs])
        elif path == "/api/report/pdf":
            run_id = int(query.get("run_id", [0])[0])
            run = self.db.get_run_by_id(run_id) if run_id else None
            if not run:
                runs = self.db.get_history(limit=1)
                run = runs[0] if runs else None

            if run:
                tmp_pdf = Path(__file__).parent.parent / "report_temp.pdf"
                ReportBuilder.build_pdf_report(run, tmp_pdf)
                with open(tmp_pdf, "rb") as f:
                    pdf_bytes = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "application/pdf")
                self.send_header("Content-Disposition", f"attachment; filename=UniWiFi_Report_{run.run_id}.pdf")
                self.send_header("Content-Length", str(len(pdf_bytes)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(pdf_bytes)
            else:
                self._send_json({"error": "Run not found"}, 404)
        elif path == "/api/report/json":
            run_id = int(query.get("run_id", [0])[0])
            run = self.db.get_run_by_id(run_id) if run_id else None
            if run:
                self._send_json(run.to_dict())
            else:
                self._send_json({"error": "Run not found"}, 404)
        else:
            self._send_json({"error": "Not Found"}, 404)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"
        data = json.loads(body) if body else {}

        if parsed.path == "/api/run-diagnostic":
            target_svc_id = data.get("service_id")
            custom_target = data.get("custom_target")

            svc_def = None
            if target_svc_id:
                for s in ServiceCheck.load_services_catalog():
                    if s.id == target_svc_id:
                        svc_def = s
                        break

            runner = DiagnosticEngineRunner(
                proxy_host=self.settings.proxy_host,
                proxy_port=self.settings.proxy_port,
                timeout=self.settings.timeout_seconds,
                target_service=svc_def,
                custom_target=custom_target,
            )

            run = runner.run_diagnostics()
            run_id = self.db.save_diagnostic_run(run)
            run.run_id = run_id

            self._send_json(run.to_dict())

        elif parsed.path == "/api/settings":
            if "proxy_host" in data:
                self.settings.proxy_host = data["proxy_host"]
            if "proxy_port" in data:
                self.settings.proxy_port = int(data["proxy_port"])
            if "timeout_seconds" in data:
                self.settings.timeout_seconds = float(data["timeout_seconds"])
            self.settings.save()
            self._send_json({"status": "saved", "proxy_url": self.settings.proxy_url})

        elif parsed.path == "/api/settings/reset":
            self.settings.reset_to_defaults()
            self._send_json({"status": "reset", "proxy_url": self.settings.proxy_url})

        elif parsed.path == "/api/windows-proxy-toggle":
            enable = data.get("enabled", False)
            srv = self.settings.proxy_url_netloc if enable else None
            success, msg = set_windows_system_proxy_enabled(enable, srv)
            self._send_json({
                "success": success,
                "message": msg,
                "windows_proxy": get_windows_system_proxy(),
            })

        elif parsed.path == "/api/auto-detect-fix":
            det = detect_active_network_mode(self.settings.proxy_host, self.settings.proxy_port)
            if det["needs_action"]:
                if det["action_type"] == "disable_proxy":
                    set_windows_system_proxy_enabled(False)
                    msg = "Detected Mobile Hotspot / Home Wi-Fi. Windows Proxy has been automatically DISABLED."
                else:
                    set_windows_system_proxy_enabled(True, self.settings.proxy_url_netloc)
                    msg = f"Detected Campus Wi-Fi. Windows Proxy has been automatically ENABLED for {self.settings.proxy_url_netloc}."
            else:
                msg = f"Network and Proxy are already synchronized: {det['message']}"

            self._send_json({
                "detection": det,
                "message": msg,
                "windows_proxy": get_windows_system_proxy(),
            })

        else:
            self._send_json({"error": "Endpoint not found"}, 404)



    def _serve_html(self):
        html = f"""<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{APP_DISPLAY_NAME}</title>
  <style>
    :root, [data-theme="sapphire"] {
      --bg: #0B0F19;
      --surface: #121A2B;
      --surface-elevated: #1A253D;
      --surface-border: #253456;
      --surface-hover: #223252;
      --text: #F8FAFC;
      --text-muted: #8EA0B8;
      --primary: #3B82F6;
      --primary-hover: #2563EB;
      --cobalt: #3B82F6;
      --cobalt-gradient: linear-gradient(135deg, #3B82F6 0%, #1D4ED8 100%);
      --success: #10B981;
      --success-text: #34D399;
      --success-bg: rgba(16, 185, 129, 0.14);
      --success-border: rgba(16, 185, 129, 0.35);
      --warning: #F59E0B;
      --warning-text: #FCD34D;
      --warning-bg: rgba(245, 158, 11, 0.14);
      --warning-border: rgba(245, 158, 11, 0.35);
      --danger: #EF4444;
      --danger-text: #FCA5A5;
      --danger-bg: rgba(239, 68, 68, 0.14);
      --danger-border: rgba(239, 68, 68, 0.35);
      --radius: 8px;
    }

    [data-theme="cyberpunk"] {
      --bg: #070B12;
      --surface: #0E1524;
      --surface-elevated: #152037;
      --surface-border: #1E3052;
      --surface-hover: #1F3358;
      --text: #E2E8F0;
      --text-muted: #7A8EAE;
      --primary: #06B6D4;
      --primary-hover: #0891B2;
      --cobalt: #06B6D4;
      --cobalt-gradient: linear-gradient(135deg, #06B6D4 0%, #0284C7 100%);
      --success: #10B981;
      --success-text: #2DD4BF;
      --success-bg: rgba(16, 185, 129, 0.14);
      --success-border: rgba(16, 185, 129, 0.35);
      --warning: #FBBF24;
      --warning-text: #FDE68A;
      --warning-bg: rgba(251, 191, 36, 0.14);
      --warning-border: rgba(251, 191, 36, 0.35);
      --danger: #F43F5E;
      --danger-text: #FDA4AF;
      --danger-bg: rgba(244, 63, 94, 0.14);
      --danger-border: rgba(244, 63, 94, 0.35);
    }

    [data-theme="sunset"] {
      --bg: #121214;
      --surface: #1A1A1E;
      --surface-elevated: #24242B;
      --surface-border: #363640;
      --surface-hover: #2E2E38;
      --text: #FFFDF5;
      --text-muted: #9C9CA6;
      --primary: #F97316;
      --primary-hover: #EA580C;
      --cobalt: #F97316;
      --cobalt-gradient: linear-gradient(135deg, #F97316 0%, #DC2626 100%);
      --success: #10B981;
      --success-text: #34D399;
      --success-bg: rgba(16, 185, 129, 0.14);
      --success-border: rgba(16, 185, 129, 0.35);
      --warning: #F59E0B;
      --warning-text: #FCD34D;
      --warning-bg: rgba(245, 158, 11, 0.14);
      --warning-border: rgba(245, 158, 11, 0.35);
      --danger: #EF4444;
      --danger-text: #FCA5A5;
      --danger-bg: rgba(239, 68, 68, 0.14);
      --danger-border: rgba(239, 68, 68, 0.35);
    }

    [data-theme="forest"] {
      --bg: #0A120E;
      --surface: #101D17;
      --surface-elevated: #172A21;
      --surface-border: #213D30;
      --surface-hover: #1E372B;
      --text: #F0FDF4;
      --text-muted: #86A394;
      --primary: #10B981;
      --primary-hover: #059669;
      --cobalt: #10B981;
      --cobalt-gradient: linear-gradient(135deg, #10B981 0%, #047857 100%);
      --success: #10B981;
      --success-text: #34D399;
      --success-bg: rgba(16, 185, 129, 0.14);
      --success-border: rgba(16, 185, 129, 0.35);
      --warning: #F59E0B;
      --warning-text: #FCD34D;
      --warning-bg: rgba(245, 158, 11, 0.14);
      --warning-border: rgba(245, 158, 11, 0.35);
      --danger: #EF4444;
      --danger-text: #FCA5A5;
      --danger-bg: rgba(239, 68, 68, 0.14);
      --danger-border: rgba(239, 68, 68, 0.35);
    }

    [data-theme="light"] {
      --bg: #F8FAFC;
      --surface: #FFFFFF;
      --surface-elevated: #EEF2F6;
      --surface-border: #CBD5E1;
      --surface-hover: #E2E8F0;
      --text: #0F172A;
      --text-muted: #64748B;
      --primary: #2563EB;
      --primary-hover: #1D4ED8;
      --cobalt: #2563EB;
      --cobalt-gradient: linear-gradient(135deg, #2563EB 0%, #1E40AF 100%);
      --success: #059669;
      --success-text: #065F46;
      --success-bg: rgba(5, 150, 105, 0.1);
      --success-border: rgba(5, 150, 105, 0.25);
      --warning: #D97706;
      --warning-text: #92400E;
      --warning-bg: rgba(217, 119, 6, 0.1);
      --warning-border: rgba(217, 119, 6, 0.25);
      --danger: #DC2626;
      --danger-text: #991B1B;
      --danger-bg: rgba(220, 38, 38, 0.1);
      --danger-border: rgba(220, 38, 38, 0.25);
    }


    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
      background-color: var(--bg);
      color: var(--text);
      min-height: 100vh;
      display: flex;
      flex-direction: column;
      line-height: 1.5;
    }}

    header {{
      background-color: var(--surface);
      border-bottom: 1px solid var(--surface-border);
      padding: 14px 24px;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }}
    .brand {{
      display: flex;
      align-items: center;
      gap: 12px;
    }}
    .brand-icon {{
      background: var(--cobalt-gradient);
      width: 36px;
      height: 36px;
      border-radius: 8px;
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 18px;
    }}
    .brand-title {{ font-size: 16px; font-weight: 700; color: var(--text); }}
    .brand-subtitle {{ font-size: 11px; color: var(--text-muted); }}
    
    .header-right {{
      display: flex;
      align-items: center;
      gap: 12px;
    }}
    .badge-compliance {{
      background: var(--success-bg);
      color: var(--success-text);
      border: 1px solid var(--success-border);
      padding: 4px 10px;
      border-radius: 4px;
      font-size: 11px;
      font-weight: 700;
    }}
    .theme-toggle {{
      background: var(--surface-elevated);
      border: 1px solid var(--surface-border);
      color: var(--text-muted);
      border-radius: 6px;
      padding: 6px 12px;
      cursor: pointer;
      font-size: 12px;
      font-weight: 600;
    }}

    .main-container {{
      max-width: 1120px;
      margin: 0 auto;
      padding: 24px 20px;
      width: 100%;
      display: flex;
      flex-direction: column;
      gap: 18px;
    }}

    .hero-card {{
      background-color: var(--surface);
      border: 1px solid var(--surface-border);
      border-radius: var(--radius);
      padding: 20px;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }}
    .controls-row {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      align-items: center;
    }}

    .btn {{
      padding: 10px 18px;
      border-radius: 6px;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
      border: none;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-family: inherit;
      text-decoration: none;
      transition: opacity 0.15s;
    }}
    .btn-primary {{
      background: var(--cobalt-gradient);
      color: #FFFFFF;
    }}
    .btn-primary:hover {{ opacity: 0.9; }}
    .btn-primary:disabled {{ opacity: 0.5; cursor: not-allowed; }}
    
    .btn-secondary {{
      background-color: var(--surface-elevated);
      color: var(--text);
      border: 1px solid var(--surface-border);
    }}
    .btn-secondary:hover {{ background-color: var(--surface-hover); }}

    select, input[type="text"], input[type="number"] {{
      background: var(--surface-elevated);
      border: 1px solid var(--surface-border);
      color: var(--text);
      padding: 9px 12px;
      border-radius: 6px;
      font-size: 13px;
      font-family: inherit;
    }}
    select:focus, input:focus {{ outline: none; border-color: var(--primary); }}

    .progress-bar-container {{
      width: 100%;
      background: var(--surface-elevated);
      border-radius: 4px;
      height: 8px;
      overflow: hidden;
      display: none;
    }}
    .progress-bar-fill {{
      height: 100%;
      width: 0%;
      background: var(--cobalt-gradient);
      transition: width 0.3s ease;
    }}

    .verdict-banner {{
      border-radius: var(--radius);
      padding: 16px 20px;
      border: 1px solid var(--surface-border);
      background: var(--surface);
    }}
    .verdict-banner.HEALTHY {{ background: var(--success-bg); border-color: var(--success-border); }}
    .verdict-banner.DEGRADED {{ background: var(--warning-bg); border-color: var(--warning-border); }}
    .verdict-banner.FAILED {{ background: var(--danger-bg); border-color: var(--danger-border); }}

    .cards-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
      gap: 14px;
    }}
    .status-card {{
      background: var(--surface);
      border: 1px solid var(--surface-border);
      border-radius: var(--radius);
      padding: 16px;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }}
    .card-head {{
      display: flex;
      justify-content: space-between;
      align-items: center;
    }}
    .card-title {{
      font-size: 13.5px;
      font-weight: 700;
      color: var(--text);
    }}
    .badge {{
      padding: 2px 8px;
      border-radius: 4px;
      font-size: 11px;
      font-weight: 700;
      text-transform: uppercase;
      font-family: monospace;
    }}
    .badge.PASS {{ background: var(--success-bg); color: var(--success-text); border: 1px solid var(--success-border); }}
    .badge.FAIL {{ background: var(--danger-bg); color: var(--danger-text); border: 1px solid var(--danger-border); }}
    .badge.TIMEOUT {{ background: var(--danger-bg); color: var(--danger-text); border: 1px solid var(--danger-border); }}
    .badge.WARNING {{ background: var(--warning-bg); color: var(--warning-text); border: 1px solid var(--warning-border); }}
    .badge.SKIPPED {{ background: var(--surface-elevated); color: var(--text-muted); border: 1px solid var(--surface-border); }}
    .badge.READY {{ background: var(--surface-elevated); color: var(--text-muted); border: 1px solid var(--surface-border); }}
    .card-detail {{ font-size: 12px; color: var(--text-muted); line-height: 1.5; }}
    
    .ticket-box {{
      background: #060910;
      border: 1px solid var(--surface-border);
      border-radius: 6px;
      padding: 12px;
      font-family: monospace;
      font-size: 11.5px;
      color: #E2E8F0;
      white-space: pre-wrap;
      max-height: 200px;
      overflow-y: auto;
    }}

    .tabs {{ display: flex; gap: 6px; border-bottom: 1px solid var(--surface-border); padding-bottom: 8px; }}
    .tab-btn {{
      background: none;
      border: none;
      color: var(--text-muted);
      font-size: 13.5px;
      font-weight: 600;
      padding: 8px 14px;
      cursor: pointer;
      border-radius: 6px;
    }}
    .tab-btn.active {{
      background: var(--surface-elevated);
      color: var(--text);
      border: 1px solid var(--surface-border);
    }}
    .tab-content {{ display: none; }}
    .tab-content.active {{ display: flex; flex-direction: column; gap: 14px; }}
    
    table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
    th, td {{ padding: 10px 14px; text-align: left; border-bottom: 1px solid var(--surface-border); }}
    th {{ color: var(--text-muted); font-size: 11px; text-transform: uppercase; font-weight: 600; }}
  </style>
</head>
<body>
  <header>
    <div class="brand">
      <div class="brand-icon">🌐</div>
      <div>
        <div class="brand-title">{APP_DISPLAY_NAME}</div>
        <div class="brand-subtitle">Campus Proxy Diagnostics & IT Escalation Tool</div>
      </div>
    </div>
    <div class="header-right">
      <div class="badge-compliance">🛡️ APPROVED PROXY • NON-BYPASS</div>
      <div style="display: flex; align-items: center; gap: 6px;">
        <span style="font-size: 12px; color: var(--text-muted);">🎨 Theme:</span>
        <select id="themeSelector" class="theme-toggle" onchange="changeWebTheme(this.value)">
          <option value="sapphire">💎 Sapphire Slate (Dark)</option>
          <option value="cyberpunk">⚡ Cyberpunk Midnight</option>
          <option value="sunset">🌅 Sunset Charcoal</option>
          <option value="forest">🌲 Forest Jade</option>
          <option value="light">☀️ Minimal Pearl (Light)</option>
        </select>
      </div>
    </div>
  </header>


  <div class="main-container">
    <div class="tabs">
      <button class="tab-btn active" onclick="switchTab('dashboard')">📊 Diagnostic Dashboard</button>
      <button class="tab-btn" onclick="switchTab('settings')">⚙️ Proxy Settings</button>
      <button class="tab-btn" onclick="switchTab('history')">📜 History & Reports</button>
    </div>

    <!-- TAB 1: DASHBOARD -->
    <div id="tab-dashboard" class="tab-content active">
      <div class="hero-card" style="display: flex; flex-direction: row; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px;">
        <div>
          <div style="font-size: 13.5px; font-weight: 700; color: var(--text);">📡 Network Environment & Mode Switcher</div>
          <div id="webNetModeStatus" style="font-size: 12px; color: var(--text-muted); margin-top: 2px;">Checking Windows proxy state...</div>
        </div>
        <div style="display: flex; gap: 8px; flex-wrap: wrap;">
          <button class="btn btn-primary" style="font-weight: 700;" onclick="autoDetectAndFix()">⚡ Auto-Detect & Fix</button>
          <button class="btn btn-secondary" style="color: var(--success-text); font-weight: 700;" onclick="toggleWindowsProxyMode(false)">📱 Mobile Mode (Proxy OFF)</button>
          <button class="btn btn-secondary" style="color: var(--primary); font-weight: 700;" onclick="toggleWindowsProxyMode(true)">🏫 Campus Mode (Proxy ON)</button>
        </div>
      </div>


      <div class="hero-card">
        <div class="controls-row">
          <button id="runBtn" class="btn btn-primary" onclick="runDiagnostic()">
            <span>▶</span> Run Full Diagnostic
          </button>

          <div style="display: flex; align-items: center; gap: 8px;">
            <span style="font-size: 13px; color: var(--text-muted);">Test Target:</span>
            <select id="serviceSelect" onchange="toggleCustomInput()">
              <option value="">Full General Suite</option>
            </select>
            <input type="text" id="customInput" placeholder="e.g. canvas.instructure.com" style="display: none;">
            <button class="btn btn-secondary" onclick="runDiagnostic(true)">Test Service</button>
          </div>
        </div>
        <div class="progress-bar-container" id="progressBar">
          <div class="progress-bar-fill" id="progressFill"></div>
        </div>
        <div id="proxyIndicator" style="font-size: 12px; color: var(--text-muted);">Approved Proxy: 192.168.16.2:3128</div>
      </div>

      <div id="verdictBanner" class="verdict-banner">
        <h3 id="verdictTitle" style="font-size: 15px; margin-bottom: 4px;">System Ready for Diagnostics</h3>
        <p id="verdictDesc" style="font-size: 13px; color: var(--text-muted);">
          Click 'Run Full Diagnostic' above to analyze local network link, university proxy (192.168.16.2:3128), DNS resolver, HTTPS/TLS integrity, and WebSocket capabilities.
        </p>
      </div>

      <div class="cards-grid">
        <div class="status-card" id="card-NETWORK">
          <div class="card-head">
            <span class="card-title">🌐 Local Network Adapter</span>
            <span class="badge READY" id="badge-NETWORK">READY</span>
          </div>
          <div class="card-detail" id="detail-NETWORK">Checks IPv4 adapter link state.</div>
        </div>
        <div class="status-card" id="card-PROXY">
          <div class="card-head">
            <span class="card-title">🛡️ University Proxy</span>
            <span class="badge READY" id="badge-PROXY">READY</span>
          </div>
          <div class="card-detail" id="detail-PROXY">Tests TCP reachability and HTTP CONNECT probe.</div>
        </div>
        <div class="status-card" id="card-DNS">
          <div class="card-head">
            <span class="card-title">🔍 DNS Resolution</span>
            <span class="badge READY" id="badge-DNS">READY</span>
          </div>
          <div class="card-detail" id="detail-DNS">Tests domain resolution vs public DNS.</div>
        </div>
        <div class="status-card" id="card-HTTPS">
          <div class="card-head">
            <span class="card-title">🔒 HTTPS & TLS Security</span>
            <span class="badge READY" id="badge-HTTPS">READY</span>
          </div>
          <div class="card-detail" id="detail-HTTPS">Tests proxied HTTPS requests and SSL certificates.</div>
        </div>
        <div class="status-card" id="card-WEBSOCKET">
          <div class="card-head">
            <span class="card-title">💬 WebSocket Tunnel</span>
            <span class="badge READY" id="badge-WEBSOCKET">READY</span>
          </div>
          <div class="card-detail" id="detail-WEBSOCKET">Tests WSS upgrade (WhatsApp/Discord gateway).</div>
        </div>
        <div class="status-card" id="card-TCP">
          <div class="card-head">
            <span class="card-title">⚡ TCP Ports</span>
            <span class="badge READY" id="badge-TCP">READY</span>
          </div>
          <div class="card-detail" id="detail-TCP">Tests standard communication ports.</div>
        </div>
      </div>

      <div id="recsBox" class="hero-card" style="display: none;">
        <h4 style="color: var(--warning-text); margin-bottom: 6px; font-size: 14px;">💡 Recommended Actions & Self-Help Fixes</h4>
        <div id="recsList" style="font-size: 13px; line-height: 1.6; margin-bottom: 12px;"></div>
        <div class="controls-row">
          <button class="btn btn-primary" onclick="copyTicket()">📋 Copy IT Support Ticket</button>
          <a id="pdfDownloadLink" class="btn btn-secondary" href="/api/report/pdf" target="_blank">📄 Download PDF Report</a>
        </div>
        <div style="margin-top: 12px;">
          <h5 style="color: var(--text-muted); font-size: 11px; text-transform: uppercase; margin-bottom: 4px;">IT Support Ticket Block</h5>
          <div id="ticketSnippet" class="ticket-box"></div>
        </div>
      </div>
    </div>

    <!-- TAB 2: SETTINGS -->
    <div id="tab-settings" class="tab-content">
      <div class="hero-card">
        <h3>🛡️ Approved University Proxy Configuration</h3>
        <p style="font-size: 13px; color: var(--text-muted);">
          Configure the IP address and port of the campus proxy. Probes will route exclusively through this target.
        </p>
        <div style="display: flex; gap: 14px; margin-top: 10px;">
          <div style="flex: 2;">
            <label style="font-size: 12px; color: var(--text-muted); display: block; margin-bottom: 4px;">Proxy Host / IP:</label>
            <input type="text" id="setHost" value="192.168.16.2" style="width: 100%;">
          </div>
          <div style="flex: 1;">
            <label style="font-size: 12px; color: var(--text-muted); display: block; margin-bottom: 4px;">Port:</label>
            <input type="number" id="setPort" value="3128" style="width: 100%;">
          </div>
        </div>
        <div class="controls-row" style="margin-top: 12px;">
          <button class="btn btn-primary" onclick="saveSettings()">💾 Save Proxy Settings</button>
          <button class="btn btn-secondary" onclick="resetSettings()">🔄 Reset to Defaults (192.168.16.2:3128)</button>
        </div>
      </div>
      <div class="hero-card">
        <h3>🪟 Windows OS Proxy Status (Read-Only)</h3>
        <p id="winProxyDesc" style="font-size: 13px; color: var(--text-muted); line-height: 1.5;">Checking Windows proxy status...</p>
      </div>
    </div>

    <!-- TAB 3: HISTORY -->
    <div id="tab-history" class="tab-content">
      <div class="hero-card">
        <div style="display: flex; justify-content: space-between; align-items: center;">
          <h3>📜 Past Diagnostic Runs</h3>
          <button class="btn btn-secondary" onclick="loadHistory()">🔄 Refresh</button>
        </div>
        <div style="overflow-x: auto; margin-top: 10px;">
          <table>
            <thead>
              <tr>
                <th>ID</th>
                <th>Date & Time</th>
                <th>Status</th>
                <th>Diagnosis</th>
                <th>Target</th>
                <th>Report</th>
              </tr>
            </thead>
            <tbody id="historyTbody">
              <tr><td colspan="6" style="text-align: center; color: var(--text-muted);">Click Refresh to load history.</td></tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>

  <script>
    let currentRun = null;

    function toggleTheme() {{
      const html = document.documentElement;
      const current = html.getAttribute('data-theme') || 'dark';
      const next = current === 'dark' ? 'light' : 'dark';
      html.setAttribute('data-theme', next);
      document.getElementById('themeBtn').innerText = next === 'dark' ? '☀️ Light' : '🌙 Dark';
    }}

    async function init() {{
      try {{
        const res = await fetch('/api/status');
        const data = await res.json();
        document.getElementById('proxyIndicator').innerText = `Configured Proxy: ${{data.proxy_host}}:${{data.proxy_port}} (${{data.windows_note}})`;
        document.getElementById('setHost').value = data.proxy_host;
        document.getElementById('setPort').value = data.proxy_port;

        const isProxyOn = data.windows_proxy && data.windows_proxy.enabled;
        const netStatusEl = document.getElementById('webNetModeStatus');
        if (netStatusEl) {
          netStatusEl.innerHTML = isProxyOn
            ? `Windows Proxy is <b style="color: var(--primary);">ENABLED</b> (${data.windows_proxy.server}). Use this on <b>Campus Wi-Fi</b>.`
            : `Windows Proxy is <b style="color: var(--success-text);">DISABLED</b> (Direct Connection). Active for <b>Mobile Hotspot & Home Wi-Fi</b>.`;
        }

        document.getElementById('winProxyDesc').innerHTML = isProxyOn
          ? `Windows system proxy is <b style="color: var(--success-text);">ENABLED</b> pointing to <code>${data.windows_proxy.server}</code>.`
          : `Windows system proxy is <b style="color: var(--danger-text);">DISABLED</b> in Windows Settings.`;


        const select = document.getElementById('serviceSelect');
        select.innerHTML = '<option value="">Full General Suite</option>';
        if (data.services) {{
          data.services.forEach(s => {{
            const opt = document.createElement('option');
            opt.value = s.id;
            opt.innerText = `${{s.name}} (${{s.category}})`;
            select.appendChild(opt);
          }});
        }}
        const customOpt = document.createElement('option');
        customOpt.value = 'CUSTOM';
        customOpt.innerText = 'Custom Domain...';
        select.appendChild(customOpt);
      }} catch (e) {{
        console.log('Status init error:', e);
      }}
    }}

    function toggleCustomInput() {{
      const select = document.getElementById('serviceSelect');
      const customInput = document.getElementById('customInput');
      customInput.style.display = select.value === 'CUSTOM' ? 'inline-block' : 'none';
    }}

    async function runDiagnostic(isService = false) {{
      const runBtn = document.getElementById('runBtn');
      const progBar = document.getElementById('progressBar');
      const progFill = document.getElementById('progressFill');
      
      runBtn.disabled = true;
      runBtn.innerText = '⏳ Running Diagnostics...';
      progBar.style.display = 'block';
      progFill.style.width = '30%';

      const select = document.getElementById('serviceSelect');
      let svcId = select.value === 'CUSTOM' ? null : select.value;
      let customTarget = select.value === 'CUSTOM' ? document.getElementById('customInput').value.trim() : null;

      // Animate progress simulation while network checks run
      const progInterval = setInterval(() => {{
        const current = parseInt(progFill.style.width) || 30;
        if (current < 85) progFill.style.width = (current + 15) + '%';
      }}, 500);

      try {{
        const res = await fetch('/api/run-diagnostic', {{
          method: 'POST',
          headers: {{ 'Content-Type': 'application/json' }},
          body: JSON.stringify({{ service_id: svcId, custom_target: customTarget }})
        }});
        const run = await res.json();
        clearInterval(progInterval);
        progFill.style.width = '100%';
        currentRun = run;
        displayRun(run);
      }} catch (e) {{
        clearInterval(progInterval);
        alert('Diagnostic run error: ' + e);
      }} finally {{
        setTimeout(() => {{ progBar.style.display = 'none'; progFill.style.width = '0%'; }}, 400);
        runBtn.disabled = false;
        runBtn.innerText = '▶ Run Full Diagnostic';
      }}
    }}

    function displayRun(run) {{
      const banner = document.getElementById('verdictBanner');
      banner.className = 'verdict-banner ' + run.overall_status;
      document.getElementById('verdictTitle').innerText = `[${{run.overall_status}}] ${{run.classification_title}}`;
      document.getElementById('verdictDesc').innerText = run.summary;

      if (run.results) {{
        run.results.forEach(r => {{
          const badge = document.getElementById('badge-' + r.category);
          const detail = document.getElementById('detail-' + r.category);
          if (badge) {{
            if (run.classification === 'DIRECT_INTERNET_ACTIVE' && r.category === 'PROXY') {{
              badge.className = 'badge PASS';
              badge.innerText = 'NOT REQUIRED';
            }} else {{
              badge.className = 'badge ' + r.status;
              badge.innerText = r.latency_ms ? `${{r.status}} (${{r.latency_ms}}ms)` : r.status;
            }}
          }}
          if (detail) {{
            if (run.classification === 'DIRECT_INTERNET_ACTIVE' && r.category === 'PROXY') {{
              detail.innerText = `University proxy (${{run.proxy_used}}) is not needed on Mobile/Home Wi-Fi. Direct internet is active.`;
            }} else {{
              detail.innerText = r.detail + (r.error_message ? ' [Error: ' + r.error_message + ']' : '');
            }}
          }}
        }});
      }}


      if (run.recommendations && run.recommendations.length > 0) {{
        document.getElementById('recsList').innerHTML = run.recommendations.map(r => `• ${{r}}`).join('<br/>');
        document.getElementById('ticketSnippet').innerText = run.it_ticket_snippet;
        document.getElementById('pdfDownloadLink').href = `/api/report/pdf?run_id=${{run.run_id}}`;
        document.getElementById('recsBox').style.display = 'block';
      }}
    }}

    function copyTicket() {{
      if (currentRun) {{
        navigator.clipboard.writeText(currentRun.it_ticket_snippet);
        alert('IT Support Ticket copied to clipboard!');
      }}
    }}

    async function saveSettings() {{
      const host = document.getElementById('setHost').value.trim();
      const port = parseInt(document.getElementById('setPort').value);
      await fetch('/api/settings', {{
        method: 'POST',
        headers: {{ 'Content-Type': 'application/json' }},
        body: JSON.stringify({{ proxy_host: host, proxy_port: port }})
      }});
      alert('Settings saved!');
      init();
    }}

    async function resetSettings() {
      await fetch('/api/settings/reset', { method: 'POST' });
      alert('Settings reset to defaults!');
      init();
    }

    async function toggleWindowsProxyMode(enabled) {
      try {
        const res = await fetch('/api/windows-proxy-toggle', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ enabled: enabled })
        });
        const data = await res.json();
        alert(data.message || (enabled ? 'Campus Mode Enabled' : 'Mobile Hotspot Mode Enabled'));
        init();
      } catch (e) {
        alert('Failed to switch mode: ' + e);
      }
    }

    async function autoDetectAndFix() {
      try {
        const res = await fetch('/api/auto-detect-fix', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({})
        });
        const data = await res.json();
        alert(data.message);
        init();
      } catch (e) {
        alert('Auto-detect error: ' + e);
      }
    }



    async function loadHistory() {{
      try {{
        const res = await fetch('/api/history');
        const runs = await res.json();
        const tbody = document.getElementById('historyTbody');
        if (!runs || runs.length === 0) {{
          tbody.innerHTML = '<tr><td colspan="6" style="text-align: center; color: var(--text-muted);">No runs recorded yet.</td></tr>';
          return;
        }}
        tbody.innerHTML = runs.map(r => `
          <tr>
            <td>#${{r.run_id}}</td>
            <td>${{r.started_at.slice(0, 19).replace('T', ' ')}}</td>
            <td><span class="badge ${{r.overall_status}}">${{r.overall_status}}</span></td>
            <td>${{r.classification_title}}</td>
            <td>${{r.target_service || 'Full Suite'}}</td>
            <td><a class="btn btn-secondary" style="padding: 3px 8px; font-size: 11px;" href="/api/report/pdf?run_id=${{r.run_id}}" target="_blank">PDF</a></td>
          </tr>
        `).join('');
      }} catch (e) {{
        console.log('History load error:', e);
      }}
    }}

    function changeWebTheme(themeName) {
      document.documentElement.setAttribute('data-theme', themeName);
      try { localStorage.setItem('uniwifi_theme', themeName); } catch (e) {}
    }

    function switchTab(name) {
      document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
      document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
      document.getElementById('tab-' + name).classList.add('active');
      event.target.classList.add('active');
      if (name === 'history') loadHistory();
    }

    window.onload = () => {
      try {
        const savedTheme = localStorage.getItem('uniwifi_theme') || 'sapphire';
        document.documentElement.setAttribute('data-theme', savedTheme);
        const sel = document.getElementById('themeSelector');
        if (sel) sel.value = savedTheme;
      } catch (e) {}
      init();
    };
  </script>

</body>
</html>
"""
        payload = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(payload)


def start_web_server(db: DatabaseManager, settings: SettingsStore, port: int = PORT) -> None:
    """Starts local multi-threaded web server and opens in browser."""
    DiagnosticWebHandler.db = db
    DiagnosticWebHandler.settings = settings

    server = ThreadingHTTPServer(("127.0.0.1", port), DiagnosticWebHandler)
    logger.info(f"Started Web Diagnostic Dashboard at http://127.0.0.1:{port}")
    print(f"\n" + "=" * 60)
    print(f"  {APP_DISPLAY_NAME}")
    print(f"  Local Dashboard: http://127.0.0.1:{port}")
    print(f"=" * 60 + "\n")

    # Open in browser automatically
    threading.Timer(0.5, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()
