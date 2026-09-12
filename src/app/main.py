"""
Application Entry Point for University Wi-Fi Connectivity Manager.
Supports Native Desktop Window, PySide6, Integrated Web Dashboard, and CLI mode.
"""

from __future__ import annotations

import logging
import os
import sys
import traceback

# Ensure loopback traffic is never intercepted by Windows proxy
os.environ["NO_PROXY"] = "*"
os.environ["no_proxy"] = "*"
os.environ["HTTP_PROXY"] = ""
os.environ["HTTPS_PROXY"] = ""

from .data.db import DatabaseManager
from .data.settings_store import SettingsStore
from .utils.config import APP_DISPLAY_NAME
from .utils.logging_config import setup_logging

logger = setup_logging(logging.INFO)


def global_exception_handler(exc_type, exc_value, exc_traceback):
    """Logs uncaught exceptions to rotating file."""
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
        return

    tb_lines = traceback.format_exception(exc_type, exc_value, exc_traceback)
    err_text = "".join(tb_lines)
    logger.critical(f"Uncaught Application Exception:\n{err_text}")


def main() -> int:
    sys.excepthook = global_exception_handler

    logger.info("Initializing %s...", APP_DISPLAY_NAME)

    # Initialize Core Stores
    settings = SettingsStore()
    db = DatabaseManager()

    args = sys.argv[1:]

    # 1. CLI Mode
    if "--cli" in args:
        from .engine.diagnostic_engine import DiagnosticEngineRunner
        runner = DiagnosticEngineRunner(
            proxy_host=settings.proxy_host,
            proxy_port=settings.proxy_port,
            timeout=settings.timeout_seconds,
        )
        print(f"\n--- Running Full Diagnostic for {settings.proxy_url} ---")
        run = runner.run_diagnostics()
        db.save_diagnostic_run(run)
        print(f"\nVerdict: [{run.overall_status}] {run.classification_title}")
        print(f"Summary: {run.summary}")
        for r in run.results:
            lat = f"({r.latency_ms}ms)" if r.latency_ms is not None else ""
            print(f"  [{r.status.value:<7}] {r.name:<30} {lat} -> {r.detail}")
        return 0

    # 2. Web Browser Dashboard Mode
    if "--web" in args:
        from .gui.web_server import start_web_server
        start_web_server(db, settings)
        return 0

    # 3. Native Desktop GUI (Native Windows Window, zero-dependency, immune to proxy)
    try:
        from .gui.tk_gui import start_tk_gui
        start_tk_gui(db, settings)
        return 0
    except Exception as e:
        logger.warning(f"Tkinter GUI encountered error: {e}, falling back to PySide6/Web...")

    # 4. Fallback: PySide6
    try:
        from PySide6.QtWidgets import QApplication
        from .gui.main_window import MainWindow

        app = QApplication(sys.argv)
        window = MainWindow(db, settings)
        window.show()
        return app.exec()
    except Exception:
        pass

    # 5. Fallback: Browser Web Server
    from .gui.web_server import start_web_server
    start_web_server(db, settings)
    return 0


if __name__ == "__main__":
    sys.exit(main())
