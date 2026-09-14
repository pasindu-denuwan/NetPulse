"""
Core Data Models for University Wi-Fi Connectivity Manager.
Defines types, enums, test results, diagnostic runs, history comparisons, and service definitions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional


class TestStatus(str, Enum):
    __test__ = False
    PASS = "PASS"
    FAIL = "FAIL"
    TIMEOUT = "TIMEOUT"
    SKIPPED = "SKIPPED"
    WARNING = "WARNING"

    @property
    def display_name(self) -> str:
        """Returns clear human-readable status name."""
        if self == TestStatus.PASS:
            return "Healthy"
        elif self == TestStatus.WARNING:
            return "Warning"
        elif self in (TestStatus.FAIL, TestStatus.TIMEOUT):
            return "Failed"
        elif self == TestStatus.SKIPPED:
            return "Skipped"
        return self.value


class TestCategory(str, Enum):
    __test__ = False
    NETWORK = "NETWORK"
    PROXY = "PROXY"
    DNS = "DNS"
    HTTPS = "HTTPS"
    TCP = "TCP"
    WEBSOCKET = "WEBSOCKET"
    SERVICE = "SERVICE"


class ClassificationCode(str, Enum):
    LOCAL_OFFLINE = "LOCAL_OFFLINE"
    PROXY_UNREACHABLE = "PROXY_UNREACHABLE"
    DIRECT_INTERNET_ACTIVE = "DIRECT_INTERNET_ACTIVE"
    DNS_FAILURE = "DNS_FAILURE"
    UPSTREAM_INTERNET_DOWN = "UPSTREAM_INTERNET_DOWN"
    TLS_SSL_ERROR = "TLS_SSL_ERROR"
    SERVICE_BLOCKED = "SERVICE_BLOCKED"
    APP_SPECIFIC_ISSUE = "APP_SPECIFIC_ISSUE"
    HEALTHY = "HEALTHY"
    UNKNOWN = "UNKNOWN"


@dataclass
class TestResult:
    """Represents the outcome of an individual diagnostic test module."""
    __test__ = False
    name: str
    category: TestCategory
    status: TestStatus
    detail: str
    latency_ms: Optional[int] = None
    target: Optional[str] = None
    error_message: Optional[str] = None
    what_it_means: Optional[str] = None
    troubleshooting_next_step: Optional[str] = None
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    raw_data: Dict[str, Any] = field(default_factory=dict)

    @property
    def display_status(self) -> str:
        """Standardized display status: Healthy, Warning, Failed, or Skipped."""
        return self.status.display_name

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "category": self.category.value,
            "status": self.status.value,
            "display_status": self.display_status,
            "detail": self.detail,
            "latency_ms": self.latency_ms,
            "target": self.target,
            "error_message": self.error_message,
            "what_it_means": self.what_it_means,
            "troubleshooting_next_step": self.troubleshooting_next_step,
            "timestamp": self.timestamp,
            "raw_data": self.raw_data,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> TestResult:
        return cls(
            name=data["name"],
            category=TestCategory(data["category"]),
            status=TestStatus(data["status"]),
            detail=data.get("detail", ""),
            latency_ms=data.get("latency_ms"),
            target=data.get("target"),
            error_message=data.get("error_message"),
            what_it_means=data.get("what_it_means"),
            troubleshooting_next_step=data.get("troubleshooting_next_step"),
            timestamp=data.get("timestamp", datetime.now().isoformat()),
            raw_data=data.get("raw_data", {}),
        )


@dataclass
class DiagnosticRun:
    """Represents a complete diagnostic session containing multiple test results."""
    started_at: str
    finished_at: str
    overall_status: str  # "HEALTHY", "WARNING" (or "DEGRADED"), "FAILED"
    classification: ClassificationCode
    classification_title: str
    summary: str
    what_failed_and_means: str = ""
    recommendations: List[str] = field(default_factory=list)
    troubleshooting_steps: List[str] = field(default_factory=list)
    it_ticket_snippet: str = ""
    target_service: Optional[str] = None
    proxy_used: str = "192.168.16.2:3128"
    results: List[TestResult] = field(default_factory=list)
    run_id: Optional[int] = None

    @property
    def display_status(self) -> str:
        """Normalized display status: Healthy, Warning, or Failed."""
        st = self.overall_status.upper()
        if st in ("HEALTHY", "PASS"):
            return "Healthy"
        elif st in ("WARNING", "DEGRADED"):
            return "Warning"
        elif st in ("FAILED", "FAIL", "TIMEOUT"):
            return "Failed"
        return self.overall_status

    def to_dict(self) -> Dict[str, Any]:
        return {
            "run_id": self.run_id,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "overall_status": self.overall_status,
            "display_status": self.display_status,
            "classification": self.classification.value,
            "classification_title": self.classification_title,
            "summary": self.summary,
            "what_failed_and_means": self.what_failed_and_means,
            "recommendations": self.recommendations,
            "troubleshooting_steps": self.troubleshooting_steps,
            "it_ticket_snippet": self.it_ticket_snippet,
            "target_service": self.target_service,
            "proxy_used": self.proxy_used,
            "results": [r.to_dict() for r in self.results],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> DiagnosticRun:
        return cls(
            run_id=data.get("run_id"),
            started_at=data["started_at"],
            finished_at=data["finished_at"],
            overall_status=data["overall_status"],
            classification=ClassificationCode(data["classification"]),
            classification_title=data.get("classification_title", ""),
            summary=data.get("summary", ""),
            what_failed_and_means=data.get("what_failed_and_means", ""),
            recommendations=data.get("recommendations", []),
            troubleshooting_steps=data.get("troubleshooting_steps", []),
            it_ticket_snippet=data.get("it_ticket_snippet", ""),
            target_service=data.get("target_service"),
            proxy_used=data.get("proxy_used", "192.168.16.2:3128"),
            results=[TestResult.from_dict(r) for r in data.get("results", [])],
        )


@dataclass
class TestComparisonItem:
    """Comparison item for an individual test across two runs."""
    name: str
    category: str
    status1: str
    status2: str
    latency1: Optional[int]
    latency2: Optional[int]
    latency_delta_ms: Optional[int]
    change_type: str  # "RESOLVED", "REGRESSION", "STILL_FAILING", "STILL_HEALTHY", "FASTER", "SLOWER", "UNCHANGED"
    change_label: str
    note: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "category": self.category,
            "status1": self.status1,
            "status2": self.status2,
            "latency1": self.latency1,
            "latency2": self.latency2,
            "latency_delta_ms": self.latency_delta_ms,
            "change_type": self.change_type,
            "change_label": self.change_label,
            "note": self.note,
        }


@dataclass
class DiagnosticComparison:
    """Represents a comparative diff between two diagnostic runs."""
    run1_id: Optional[int]
    run2_id: Optional[int]
    run1_timestamp: str
    run2_timestamp: str
    run1_status: str
    run2_status: str
    run1_title: str
    run2_title: str
    overall_change: str  # "IMPROVED", "DEGRADED", "UNCHANGED", "MIXED"
    summary: str
    resolved_issues: List[str] = field(default_factory=list)
    new_issues: List[str] = field(default_factory=list)
    test_items: List[TestComparisonItem] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "run1_id": self.run1_id,
            "run2_id": self.run2_id,
            "run1_timestamp": self.run1_timestamp,
            "run2_timestamp": self.run2_timestamp,
            "run1_status": self.run1_status,
            "run2_status": self.run2_status,
            "run1_title": self.run1_title,
            "run2_title": self.run2_title,
            "overall_change": self.overall_change,
            "summary": self.summary,
            "resolved_issues": self.resolved_issues,
            "new_issues": self.new_issues,
            "test_items": [item.to_dict() for item in self.test_items],
        }


@dataclass
class ServiceDefinition:
    """Represents a pre-defined or custom service for connectivity testing."""
    id: str
    name: str
    category: str
    description: str
    https_hosts: List[str] = field(default_factory=list)
    ws_hosts: List[str] = field(default_factory=list)
    tcp_ports: List[int] = field(default_factory=lambda: [443])

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "category": self.category,
            "description": self.description,
            "https_hosts": self.https_hosts,
            "ws_hosts": self.ws_hosts,
            "tcp_ports": self.tcp_ports,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> ServiceDefinition:
        return cls(
            id=data["id"],
            name=data["name"],
            category=data.get("category", "General"),
            description=data.get("description", ""),
            https_hosts=data.get("https_hosts", []),
            ws_hosts=data.get("ws_hosts", []),
            tcp_ports=data.get("tcp_ports", [443]),
        )
