"""
Unit tests for the decoupled Web UI Server: static file delivery and REST API endpoints.
"""

import http.client
import json
from pathlib import Path
import threading
import time

from src.app.data.db import DatabaseManager
from src.app.data.settings_store import SettingsStore
from src.app.gui.web_server import (
    DiagnosticWebHandler,
    ThreadingHTTPServer,
    get_web_static_dir,
)


def test_static_files_exist():
    """Verify that the separated frontend files exist in the expected directory."""
    static_dir = get_web_static_dir()
    assert static_dir.exists(), f"Static directory {static_dir} should exist"
    assert (static_dir / "index.html").exists(), "index.html should exist"
    assert (static_dir / "css" / "style.css").exists(), "style.css should exist"
    assert (static_dir / "js" / "app.js").exists(), "app.js should exist"

    # Verify content in frontend files
    html_content = (static_dir / "index.html").read_text(encoding="utf-8")
    assert '<link rel="stylesheet" href="/css/style.css">' in html_content
    assert '<script src="/js/app.js"></script>' in html_content

    css_content = (static_dir / "css" / "style.css").read_text(encoding="utf-8")
    assert "--cobalt-gradient" in css_content
    assert "[data-theme=\"sapphire\"]" in css_content

    js_content = (static_dir / "js" / "app.js").read_text(encoding="utf-8")
    assert "async function runDiagnostic" in js_content
    assert "async function init" in js_content


def test_web_server_static_and_api(tmp_path):
    """Test HTTP server serving static files and API responses using direct HTTPConnection."""
    db_file = tmp_path / "test_web.db"
    settings_file = tmp_path / "test_settings.json"

    db = DatabaseManager(db_path=db_file)
    settings = SettingsStore(settings_file=settings_file)

    DiagnosticWebHandler.db = db
    DiagnosticWebHandler.settings = settings

    # Find a free port by binding to 0
    server = ThreadingHTTPServer(("127.0.0.1", 0), DiagnosticWebHandler)
    host, port = server.server_address

    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    time.sleep(0.05)

    try:
        # 1. Test GET / (index.html)
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/")
        res = conn.getresponse()
        assert res.status == 200
        assert "text/html" in res.getheader("Content-Type", "")
        body = res.read().decode("utf-8")
        assert "<title>University Wi-Fi Connectivity Manager</title>" in body
        assert "/css/style.css" in body
        conn.close()

        # 2. Test GET /css/style.css
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/css/style.css")
        res = conn.getresponse()
        assert res.status == 200
        assert "text/css" in res.getheader("Content-Type", "")
        css_body = res.read().decode("utf-8")
        assert "--bg:" in css_body
        conn.close()

        # 3. Test GET /js/app.js
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/js/app.js")
        res = conn.getresponse()
        assert res.status == 200
        assert "application/javascript" in res.getheader("Content-Type", "")
        js_body = res.read().decode("utf-8")
        assert "runDiagnostic" in js_body
        conn.close()

        # 4. Test GET /api/status
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/api/status")
        res = conn.getresponse()
        assert res.status == 200
        status_data = json.loads(res.read().decode("utf-8"))
        assert "proxy_host" in status_data
        assert "proxy_port" in status_data
        conn.close()

        # 5. Test GET /api/history
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/api/history")
        res = conn.getresponse()
        assert res.status == 200
        hist_data = json.loads(res.read().decode("utf-8"))
        assert isinstance(hist_data, list)
        conn.close()

        # 6. Test 404 for non-existent static file
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/nonexistent.xyz")
        res = conn.getresponse()
        assert res.status == 404
        conn.close()

    finally:
        server.shutdown()
        server.server_close()
