# University Wi-Fi Connectivity Manager (UniWiFiManager)

A modern Windows desktop application (Python 3.12 + PySide6 / Qt) that helps students diagnose why an app or website isn't working on the university network. It checks the local network, the university proxy, DNS, HTTPS, TCP, and WebSocket connectivity in a fixed, approved configuration, classifies failures with an explainable decision tree, and produces a clean report a student can hand to IT — or use themselves to fix a local misconfiguration.

---

## 🛡️ Important Scope & Ethical Compliance Statement

> [!IMPORTANT]
> **Zero-Bypass Policy:**
> This software is **strictly a diagnostic and troubleshooting tool**.
> - It **never** bypasses, evades, tunnels around, or hides traffic from the university's approved proxy or firewall.
> - It **never** installs VPN tunnels, modifies system routing tables, or attempts exploit techniques.
> - All network probes are transparent, read-only diagnostic requests routed directly through the university's configured proxy (`192.168.16.2:3128` by default).

---

## 🚀 Key Features

- **One-Click Full Diagnostic:** Probes the entire connectivity stack in sequence:
  1. Local Network Adapter & IPv4 Link State
  2. University Proxy Server Reachability & HTTP CONNECT probe (`192.168.16.2:3128`)
  3. Campus DNS Resolution (System resolver vs Public DNS comparison)
  4. HTTPS & TLS Handshake / SSL Certificate Integrity
  5. WebSocket Tunneling & Handshake Gateway (`wss://`)
  6. TCP Port Reachability (ports 80, 443, 5222, etc.)
- **Named Service Diagnostics:** Pre-configured catalog to test specific popular services (WhatsApp Web, Canvas LMS, GitHub, Microsoft Teams, Zoom, Discord, Google Workspace) or arbitrary custom domains.
- **8-Branch Decision Tree Classifier:** Classifies failure into distinct, actionable categories:
  - `LOCAL_OFFLINE` — Local Wi-Fi / Ethernet adapter disconnected
  - `PROXY_UNREACHABLE` — Device connected to Wi-Fi, but internal proxy server is unreachable or timed out
  - `DNS_FAILURE` — Proxy is reachable, but domain resolution failed
  - `UPSTREAM_INTERNET_DOWN` — Proxy is reachable and DNS resolves, but upstream ISP gateway is down
  - `TLS_SSL_ERROR` — Certificate validation failed (e.g. missing campus Root CA or SSL inspection mismatch)
  - `SERVICE_BLOCKED` — HTTP 403 Forbidden or proxy policy block page
  - `APP_SPECIFIC_ISSUE` — Proxy filters WebSocket upgrade headers or non-HTTP ports
  - `HEALTHY` — All network and proxy layers operational
- **Actionable Self-Help Recommendations:** Clear step-by-step guidance tailored to the exact failure mode.
- **Professional Multi-Format IT Escalation Reports:**
  - **PDF Report** generated via ReportLab with tables, latency badges, and root cause summary.
  - **IT Support Ticket** plain text format ready to copy-paste into Jira, Zendesk, or email.
  - **Structured JSON Export** for automated ingestion.
- **SQLite History & Audit:** Persistent local history of all diagnostic runs with instant search, drill-down modal, and re-export.
- **Windows Proxy Synchronization (Read-Only):** Checks Windows Registry (`Internet Settings`) to alert users if the Windows system proxy is disabled or mismatched with the university proxy.
- **Privacy First:** No packet capture, no credentials stored, no telemetry, all data stays local in `%LOCALAPPDATA%\UniWiFiManager`.

---

## 🏗️ System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                 PySide6 Modern GUI Layer                    │
│  ┌─────────────────┬───────────────────┬─────────────────┐  │
│  │ Dashboard View  │   Settings View   │  History View   │  │
│  └─────────────────┴───────────────────┴─────────────────┘  │
└──────────────────────────────┬──────────────────────────────┘
                               │ (Qt Signals / Worker Thread)
┌──────────────────────────────▼──────────────────────────────┐
│                    Diagnostic Engine                        │
│   • Step orchestration (Network → Proxy → DNS → HTTPS → WS) │
│   • Timeout & short-circuit management                      │
│   • Progress signaling & live step logging                  │
└──────────────┬───────────────────────────────┬──────────────┘
               │                               │
┌──────────────▼──────────────┐ ┌──────────────▼──────────────┐
│   Modular Network Checks    │ │   Decision Tree Classifier  │
│ • NetworkCheck (psutil/sock)│ │ • Evaluates TestResults     │
│ • ProxyCheck (TCP/CONNECT)  │ │ • Identifies root cause     │
│ • DnsCheck (system/public)  │ │ • Generates recommendations │
│ • HttpsCheck (TLS/certs)    │ └──────────────┬──────────────┘
│ • TcpCheck & WebSocketCheck │                │
│ • ServiceCheck (WhatsApp/etc)│                ▼
└──────────────┬──────────────┘ ┌─────────────────────────────┐
               │                │  Report & Persistence Layer │
               │                │ • SQLite (runs & results)   │
               └───────────────►│ • SettingsStore (JSON/cfg)  │
                                │ • PDF / JSON / TXT Builder  │
                                └─────────────────────────────┘
```

---

## 📦 Project Structure

```
uni-wifi-manager/
├── src/
│   ├── app/
│   │   ├── main.py                     # App entry point & global exception handler
│   │   ├── gui/                        # PySide6 modern UI components
│   │   │   ├── main_window.py          # Primary window with sidebar navigation
│   │   │   ├── dashboard_view.py       # Live dashboard with status cards
│   │   │   ├── settings_view.py        # Proxy settings and OS comparison
│   │   │   ├── history_view.py         # SQLite history table & exports
│   │   │   └── widgets/
│   │   │       ├── status_card.py      # Interactive status card
│   │   │       ├── log_viewer.py       # Live test log console
│   │   │       └── result_detail_dialog.py # Full drilldown modal
│   │   ├── engine/
│   │   │   ├── diagnostic_engine.py    # Test runner & QThread worker
│   │   │   ├── classifier.py           # 8-branch root-cause classifier
│   │   │   └── models.py               # Enums, TestResult, DiagnosticRun
│   │   ├── tests_net/                  # Network diagnostic check modules
│   │   │   ├── base_check.py           # Abstract BaseCheck class
│   │   │   ├── network_check.py        # Adapter state & IPv4 link
│   │   │   ├── proxy_check.py          # Proxy TCP & CONNECT probe
│   │   │   ├── dns_check.py            # DNS resolver & comparison
│   │   │   ├── https_check.py          # Proxied HTTPS & TLS verification
│   │   │   ├── tcp_check.py            # Raw TCP port test
│   │   │   ├── websocket_check.py      # WebSocket WSS handshake probe
│   │   │   └── service_check.py        # Service orchestrator (WhatsApp, etc.)
│   │   ├── data/
│   │   │   ├── db.py                   # SQLite manager
│   │   │   ├── settings_store.py       # JSON runtime settings store
│   │   │   └── schema.sql              # Database schema
│   │   ├── report/
│   │   │   └── report_builder.py       # PDF, JSON, and TXT report builder
│   │   ├── resources/
│   │   │   ├── services.json           # Catalog of pre-configured services
│   │   │   └── styles/
│   │   │       └── theme.qss           # Modern dark theme stylesheet
│   │   └── utils/
│   │       ├── config.py               # App paths and constants
│   │       ├── logging_config.py       # Rotating privacy-safe logger
│   │       └── win_proxy.py            # Read-only WinReg proxy inspection
├── tests/
│   ├── unit/
│   │   ├── test_models.py              # Data serialization tests
│   │   ├── test_classifier.py          # Table-driven classifier branch tests
│   │   ├── test_checks.py              # Mocked network check unit tests
│   │   ├── test_settings_store.py      # Settings persistence tests
│   │   ├── test_db.py                  # SQLite CRUD tests
│   │   └── test_report_builder.py      # PDF/JSON/TXT export tests
│   └── integration/
│       └── test_engine.py              # Diagnostic pipeline & short-circuit tests
├── build.spec                          # PyInstaller Windows build spec
├── requirements.txt                    # Python dependencies
├── pyproject.toml                      # Project metadata & test configuration
└── .github/workflows/ci.yml            # CI test matrix (Windows & Ubuntu)
```

---

## 🛠️ Setup & Installation

### 1. Prerequisites
- Python 3.11 or 3.12 (64-bit recommended)
- Windows 10 or Windows 11

### 2. Clone & Install Dependencies
```powershell
# Clone repository
git clone https://github.com/your-username/uni-wifi-manager.git
cd uni-wifi-manager

# Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install requirements
pip install -r requirements.txt
```

### 3. Run the Application
```powershell
python -m src.app.main
```

---

## 🧪 Running the Test Suite

Run the full pytest suite:
```powershell
pytest tests/ -v
```

Run only classifier decision branch tests:
```powershell
pytest tests/unit/test_classifier.py -v
```

Run report generation tests:
```powershell
pytest tests/unit/test_report_builder.py -v
```

---

## 📦 Packaging for Windows (.exe)

To build a standalone Windows executable:
```powershell
pip install pyinstaller
pyinstaller build.spec
```
The compiled single-file application will be created in `dist/UniWiFiManager.exe`.

---

## 📄 License
This project is licensed under the MIT License.
