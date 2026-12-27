"""Pytest configuration — clean DB state for every test (no cross-test pollution)."""

import os

# Deterministic test environment: mock mode, no access code, before any app import
# (db.py loads the root .env without overriding variables that are already set).
os.environ["APP_PASSWORD"] = ""
os.environ["MOCK_MODE"] = "true"

import pytest  # noqa: E402

import db  # noqa: E402


TABLES = [
    "doc_chunks",
    "audit_logs",
    "agent_runs",
    "portfolio_kpis",
    "scheduled_jobs",
    "approval_actions",
    "contacts",
    "deals",
    "companies",
    # public KMO Overname-Radar tables
    "public_company_cache",
    "report_orders",
    "radar_subscriptions",
    "custom_radar_inquiries",
    "preview_rate_limits",
    "webhook_events",
    "kbo_seed_enterprises",
]


@pytest.fixture(autouse=True)
def clean_db():
    """Make sure the schema exists and wipe all rows before/after every test."""
    db.init_db()
    with db._lock, db._connect() as conn:
        for t in TABLES:
            conn.execute(f"DELETE FROM {t}")
        conn.commit()
    yield
    with db._lock, db._connect() as conn:
        for t in TABLES:
            conn.execute(f"DELETE FROM {t}")
        conn.commit()
