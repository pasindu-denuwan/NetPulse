-- Database Schema for University Wi-Fi Connectivity Manager

CREATE TABLE IF NOT EXISTS diagnostic_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    overall_status TEXT NOT NULL,
    classification TEXT NOT NULL,
    classification_title TEXT NOT NULL,
    summary TEXT,
    recommendations TEXT,  -- JSON encoded array of strings
    it_ticket_snippet TEXT,
    target_service TEXT,
    proxy_used TEXT
);

CREATE TABLE IF NOT EXISTS test_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    status TEXT NOT NULL,
    latency_ms INTEGER,
    detail TEXT,
    target TEXT,
    error_message TEXT,
    timestamp TEXT NOT NULL,
    raw_data TEXT,  -- JSON encoded dictionary
    FOREIGN KEY (run_id) REFERENCES diagnostic_runs (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_test_results_run_id ON test_results (run_id);
CREATE INDEX IF NOT EXISTS idx_diagnostic_runs_started_at ON diagnostic_runs (started_at DESC);
