"""
Built-in Zero-Dependency Web UI Server for University Wi-Fi Connectivity Manager.
Runs on Python standard library http.server (multi-threaded, instant response).
Serves decoupled static frontend assets (HTML, CSS, JS) and handles backend REST API routes.
"""

from __future__ import annotations

import http.server
import json
import logging
import mimetypes
import os
from pathlib import Path
import socketserver
import sys
import threading
import urllib.parse
import webbrowser
from typing import Any, Dict, Optional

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


MIME_TYPES: Dict[str, str] = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".pdf": "application/pdf",
    ".txt": "text/plain; charset=utf-8",
}


def get_web_static_dir() -> Path:
    """
    Locates the web frontend static files directory.
    Compatible with standard Python execution and PyInstaller frozen binaries.
    """
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        meipass = Path(sys._MEIPASS)
        # Check potential PyInstaller bundle locations
        candidates = [
            meipass / "gui" / "web",
            meipass / "src" / "app" / "gui" / "web",
            meipass / "web",
        ]
        for c in candidates:
            if c.exists():
                return c

    return Path(__file__).parent / "web"


class ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class DiagnosticWebHandler(http.server.BaseHTTPRequestHandler):
    db: DatabaseManager
    settings: SettingsStore

    def log_message(self, format: str, *args: Any) -> None:
        # Suppress standard request spam in stdout
        pass

    def _send_json(self, data: Any, status_code: int = 200) -> None:
        payload = json.dumps(data).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(payload)

    def _serve_static_file(self, rel_path: str) -> None:
        """
        Serves static frontend files (HTML, CSS, JS, etc.) safely from the web directory.
        """
        static_dir = get_web_static_dir().resolve()
        
        # Clean relative path
        rel_path = rel_path.lstrip("/")
        if not rel_path or rel_path == "index.html":
            file_path = static_dir / "index.html"
        else:
            file_path = (static_dir / rel_path).resolve()

        # Prevent directory traversal
        try:
            file_path.relative_to(static_dir)
        except ValueError:
            self._send_json({"error": "Forbidden"}, 403)
            return

        if not file_path.exists() or not file_path.is_file():
            self._send_json({"error": "File Not Found"}, 404)
            return

        # Determine MIME type
        mime_type = MIME_TYPES.get(file_path.suffix.lower())
        if not mime_type:
            mime_type, _ = mimetypes.guess_type(str(file_path))
            if not mime_type:
                mime_type = "application/octet-stream"
            elif "text" in mime_type:
                mime_type += "; charset=utf-8"

        try:
            with open(file_path, "rb") as f:
                content = f.read()

            self.send_response(200)
            self.send_header("Content-Type", mime_type)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(content)
        except Exception as e:
            logger.error(f"Error serving static file {file_path}: {e}")
            self._send_json({"error": f"Internal Server Error: {e}"}, 500)

    def do_OPTIONS(self) -> None:
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Connection", "close")
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        if path == "/favicon.ico":
            self.send_response(204)
            self.send_header("Connection", "close")
            self.end_headers()
            return

        # REST API Endpoints
        if path == "/api/status":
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
        elif path == "/api/services":
            self._send_json([s.to_dict() for s in ServiceCheck.load_services_catalog()])
        elif path == "/api/history":
            runs = self.db.get_history(limit=50)
            self._send_json([r.to_dict() for r in runs])
        elif path == "/api/history/compare":
            r1_id = int(query.get("run1", [0])[0])
            r2_id = int(query.get("run2", [0])[0])
            if r1_id and r2_id:
                comp = self.db.compare_runs(r1_id, r2_id)
                if comp:
                    self._send_json(comp.to_dict())
                else:
                    self._send_json({"error": "Could not compare specified runs"}, 404)
            else:
                self._send_json({"error": "Both run1 and run2 query parameters are required"}, 400)
        elif path == "/api/history/latest-comparison":
            comp = self.db.get_latest_comparison()
            if comp:
                self._send_json(comp.to_dict())
            else:
                self._send_json({"error": "Insufficient history for comparison (need at least 2 runs)"}, 404)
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
        elif path == "/api/report/ticket":
            run_id = int(query.get("run_id", [0])[0])
            run = self.db.get_run_by_id(run_id) if run_id else None
            if not run:
                runs = self.db.get_history(limit=1)
                run = runs[0] if runs else None
            if run:
                ticket_str = ReportBuilder.build_text_report(run)
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(ticket_str.encode("utf-8"))))
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(ticket_str.encode("utf-8"))
            else:
                self._send_json({"error": "Run not found"}, 404)
        elif path == "/api/report/json":
            run_id = int(query.get("run_id", [0])[0])
            run = self.db.get_run_by_id(run_id) if run_id else None
            if run:
                self._send_json(run.to_dict())
            else:
                self._send_json({"error": "Run not found"}, 404)
        elif path == "/api/report/comparison-txt":
            r1_id = int(query.get("run1", [0])[0])
            r2_id = int(query.get("run2", [0])[0])
            if r1_id and r2_id:
                comp = self.db.compare_runs(r1_id, r2_id)
                if comp:
                    txt = ReportBuilder.build_comparison_report(comp)
                    self.send_response(200)
                    self.send_header("Content-Type", "text/plain; charset=utf-8")
                    self.send_header("Content-Length", str(len(txt.encode("utf-8"))))
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(txt.encode("utf-8"))
                    return
            self._send_json({"error": "Could not build comparison report"}, 404)
        else:
            # Static File Handling
            self._serve_static_file(path)

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"
        try:
            data = json.loads(body) if body else {}
        except json.JSONDecodeError:
            data = {}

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


def start_web_server(db: DatabaseManager, settings: SettingsStore, port: int = PORT) -> None:
    """Starts local multi-threaded web server and opens in browser."""
    DiagnosticWebHandler.db = db
    DiagnosticWebHandler.settings = settings

    server = ThreadingHTTPServer(("127.0.0.1", port), DiagnosticWebHandler)
    logger.info(f"Started Web Diagnostic Dashboard at http://127.0.0.1:{port}")
    print("\n" + "=" * 60)
    print(f"  {APP_DISPLAY_NAME}")
    print(f"  Local Dashboard: http://127.0.0.1:{port}")
    print("=" * 60 + "\n")

    # Open in browser automatically
    threading.Timer(0.5, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()
