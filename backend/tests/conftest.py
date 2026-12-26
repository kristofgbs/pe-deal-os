"""Pytest configuration — schone DB-status voor elke test (geen cross-test vervuiling)."""

import os
import pytest

import db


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
]


@pytest.fixture(autouse=True)
def clean_db():
    """Zorg dat schema bestaat en wis alle data-rijen voor/na elke test."""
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
