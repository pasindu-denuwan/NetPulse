"""
Diagnostic Engine and Test Orchestration.
Manages sequential test execution, timeout control, dependency short-circuiting, and thread safety.
"""

from __future__ import annotations

from datetime import datetime
import logging
import time
from typing import Callable, List, Optional

try:
    from PySide6.QtCore import QObject, QThread, Signal
    HAVE_QT = True
except ImportError:
    HAVE_QT = False
    class QObject:
        pass
    class Signal:
        def __init__(self, *args):
            pass

from .classifier import Classifier
from .models import (
    ClassificationCode,
    DiagnosticRun,
    ServiceDefinition,
    TestCategory,
    TestResult,
    TestStatus,
)
from ..tests_net.dns_check import DnsCheck
from ..tests_net.https_check import HttpsCheck
from ..tests_net.network_check import NetworkCheck
from ..tests_net.proxy_check import ProxyCheck
from ..tests_net.service_check import ServiceCheck
from ..tests_net.tcp_check import TcpCheck
from ..tests_net.websocket_check import WebSocketCheck

logger = logging.getLogger("UniWiFiManager.Engine")


class DiagnosticEngineRunner:
    """Core test orchestration logic (can run synchronously or inside a worker thread)."""

    def __init__(
        self,
        proxy_host: str = "192.168.16.2",
        proxy_port: int = 3128,
        timeout: float = 4.0,
        target_service: Optional[ServiceDefinition] = None,
        custom_target: Optional[str] = None,
        on_step_start: Optional[Callable[[str, int, int], None]] = None,
        on_step_complete: Optional[Callable[[TestResult, int, int], None]] = None,
    ):
        self.proxy_host = proxy_host
        self.proxy_port = proxy_port
        self.timeout = timeout
        self.target_service = target_service
        self.custom_target = custom_target
        self.on_step_start = on_step_start
        self.on_step_complete = on_step_complete
        self._is_cancelled = False

    def cancel(self) -> None:
        self._is_cancelled = True

    def run_diagnostics(self) -> DiagnosticRun:
        """Executes full multi-layer diagnostic suite and classifies findings."""
        started_at = datetime.now().isoformat()
        results: List[TestResult] = []

        # Define pipeline checks
        steps = [
            ("Checking local network adapter...", NetworkCheck(timeout=self.timeout)),
            ("Testing university proxy reachability...", ProxyCheck(timeout=self.timeout)),
            ("Testing DNS domain resolution...", DnsCheck(timeout=self.timeout)),
            ("Testing HTTPS & TLS certificate through proxy...", HttpsCheck(timeout=self.timeout)),
            ("Testing WebSocket tunneling...", WebSocketCheck(timeout=self.timeout)),
            ("Testing raw TCP connectivity...", TcpCheck(timeout=self.timeout)),
        ]

        # Add Service Check if service is selected or custom target provided
        if self.target_service or self.custom_target:
            svc_name = self.target_service.name if self.target_service else f"Custom: {self.custom_target}"
            steps.append(
                (
                    f"Testing target service ({svc_name})...",
                    ServiceCheck(timeout=self.timeout, service_def=self.target_service),
                )
            )

        total_steps = len(steps)
        short_circuit_reason: Optional[str] = None

        for idx, (step_label, check_module) in enumerate(steps, start=1):
            if self._is_cancelled:
                break

            if self.on_step_start:
                self.on_step_start(step_label, idx, total_steps)

            # Check if previous essential stage failed and we must short-circuit
            if short_circuit_reason:
                tr = TestResult(
                    name=check_module.name,
                    category=check_module.category,
                    status=TestStatus.SKIPPED,
                    detail=f"Skipped because prerequisite check failed: {short_circuit_reason}",
                    target=f"{self.proxy_host}:{self.proxy_port}",
                )
                results.append(tr)
                if self.on_step_complete:
                    self.on_step_complete(tr, idx, total_steps)
                continue

            # Execute actual check
            try:
                target_arg = self.custom_target if isinstance(check_module, ServiceCheck) else None
                res = check_module.run(self.proxy_host, self.proxy_port, target=target_arg)
                results.append(res)
            except Exception as e:
                logger.error(f"Unexpected error in check '{check_module.name}': {e}", exc_info=True)
                res = TestResult(
                    name=check_module.name,
                    category=check_module.category,
                    status=TestStatus.FAIL,
                    detail=f"Test failed with unhandled exception: {str(e)}",
                    error_message=str(e),
                )
                results.append(res)

            if self.on_step_complete:
                self.on_step_complete(res, idx, total_steps)

            # Short-circuit logic: only stop if computer has no local network interface at all
            if isinstance(check_module, NetworkCheck) and res.status == TestStatus.FAIL:
                short_circuit_reason = "No active local network connection (Wi-Fi/Ethernet disconnected)"

        finished_at = datetime.now().isoformat()
        proxy_str = f"{self.proxy_host}:{self.proxy_port}"
        target_name = (
            self.target_service.name if self.target_service else (self.custom_target if self.custom_target else None)
        )

        # Run Classifier
        code, title, status, summary, recs, ticket = Classifier.classify(
            results=results,
            target_service=target_name,
            proxy_used=proxy_str,
        )

        return DiagnosticRun(
            started_at=started_at,
            finished_at=finished_at,
            overall_status=status,
            classification=code,
            classification_title=title,
            summary=summary,
            recommendations=recs,
            it_ticket_snippet=ticket,
            target_service=target_name,
            proxy_used=proxy_str,
            results=results,
        )


if HAVE_QT:
    class DiagnosticWorker(QThread):
        """Qt Worker Thread to run diagnostics asynchronously without freezing the UI."""

        step_started = Signal(str, int, int)      # label, current, total
        step_completed = Signal(object, int, int) # TestResult, current, total
        finished_run = Signal(object)             # DiagnosticRun
        error_occurred = Signal(str)

        def __init__(
            self,
            proxy_host: str,
            proxy_port: int,
            timeout: float = 4.0,
            target_service: Optional[ServiceDefinition] = None,
            custom_target: Optional[str] = None,
        ):
            super().__init__()
            self.runner = DiagnosticEngineRunner(
                proxy_host=proxy_host,
                proxy_port=proxy_port,
                timeout=timeout,
                target_service=target_service,
                custom_target=custom_target,
                on_step_start=lambda lbl, cur, tot: self.step_started.emit(lbl, cur, tot),
                on_step_complete=lambda tr, cur, tot: self.step_completed.emit(tr, cur, tot),
            )

        def run(self) -> None:
            try:
                run_result = self.runner.run_diagnostics()
                self.finished_run.emit(run_result)
            except Exception as e:
                logger.critical(f"Unhandled crash in diagnostic worker: {e}", exc_info=True)
                self.error_occurred.emit(str(e))

        def cancel(self) -> None:
            self.runner.cancel()
else:
    class DiagnosticWorker:
        pass
