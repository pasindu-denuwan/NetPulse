"""
BaseCheck abstract class and common networking utilities.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
import logging
import time
from typing import Optional, Tuple

from ..engine.models import TestCategory, TestResult, TestStatus

logger = logging.getLogger("UniWiFiManager.Checks")


class BaseCheck(ABC):
    """Abstract base class for all diagnostic test modules."""

    name: str = "Base Check"
    category: TestCategory = TestCategory.NETWORK

    def __init__(self, timeout: float = 4.0):
        self.timeout = timeout

    @abstractmethod
    def run(self, proxy_host: str, proxy_port: int, target: Optional[str] = None) -> TestResult:
        """Executes the test and returns a TestResult."""
        pass

    def _measure_time(self, func, *args, **kwargs) -> Tuple[int, any]:
        """Runs a function and returns elapsed time in milliseconds and function result."""
        start = time.perf_counter()
        res = func(*args, **kwargs)
        elapsed_ms = int((time.perf_counter() - start) * 1000)
        return max(1, elapsed_ms), res
