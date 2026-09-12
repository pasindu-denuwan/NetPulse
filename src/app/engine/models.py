"""
Core Data Models for University Wi-Fi Connectivity Manager.
Defines types, enums, test results, diagnostic runs, and service definitions.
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
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    raw_data: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "category": self.category.value,
            "status": self.status.value,
            "detail": self.detail,
            "latency_ms": self.latency_ms,
            "target": self.target,
            "error_message": self.error_message,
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
            timestamp=data.get("timestamp", datetime.now().isoformat()),
            raw_data=data.get("raw_data", {}),
        )


@dataclass
class DiagnosticRun:
    """Represents a complete diagnostic session containing multiple test results."""
    started_at: str
    finished_at: str
    overall_status: str  # "HEALTHY", "DEGRADED", "FAILED"
    classification: ClassificationCode
    classification_title: str
    summary: str
    recommendations: List[str] = field(default_factory=list)
    it_ticket_snippet: str = ""
    target_service: Optional[str] = None
    proxy_used: str = "192.168.16.2:3128"
    results: List[TestResult] = field(default_factory=list)
    run_id: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "run_id": self.run_id,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "overall_status": self.overall_status,
            "classification": self.classification.value,
            "classification_title": self.classification_title,
            "summary": self.summary,
            "recommendations": self.recommendations,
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
            recommendations=data.get("recommendations", []),
            it_ticket_snippet=data.get("it_ticket_snippet", ""),
            target_service=data.get("target_service"),
            proxy_used=data.get("proxy_used", "192.168.16.2:3128"),
            results=[TestResult.from_dict(r) for r in data.get("results", [])],
        )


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
