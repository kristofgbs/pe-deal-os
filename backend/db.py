"""Layer 5 — Data layer (SQLite deal database + document store + append-only audit log).

All state lives in backend/pe_os.db (stdlib sqlite3). Document files land in
backend/data/docs/ . Every mutating operation appends to audit_logs — there are
no PUT/PATCH/DELETE routes for audit_logs, ever.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sqlite3
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple


def _load_env_files() -> None:
    """Load backend/.env, then repo-root .env, without overriding real env vars.

    db.py is the first module every other backend module imports, so this runs
    before tools.py / model_router.py read their configuration at import time.
    """
    here = os.path.dirname(os.path.abspath(__file__))
    for path in (os.path.join(here, ".env"), os.path.join(os.path.dirname(here), ".env")):
        if not os.path.isfile(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as fh:
                for raw in fh:
                    line = raw.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    key, _, value = line.partition("=")
                    key = key.strip()
                    value = value.strip().strip('"').strip("'")
                    if key and key not in os.environ:
                        os.environ[key] = value
        except OSError:
            pass


_load_env_files()

_BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
# Docker mounts a persistent volume and sets PE_DATA_DIR=/data (and PE_DB_PATH=/data/pe_os.db).
DATA_DIR = os.environ.get("PE_DATA_DIR") or os.path.join(_BACKEND_DIR, "data")
DB_PATH = os.environ.get("PE_DB_PATH") or os.path.join(_BACKEND_DIR, "pe_os.db")
DOCS_DIR = os.path.join(DATA_DIR, "docs")
REPORTS_DIR = os.path.join(DATA_DIR, "reports")
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
ALLOWED_EXTENSIONS = {".txt", ".csv", ".pdf", ".xlsx"}

# --------------------------------------------------------------------------- #
# connection handling
# --------------------------------------------------------------------------- #
_lock = threading.Lock()


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


# --------------------------------------------------------------------------- #
# schema
# --------------------------------------------------------------------------- #
SCHEMA = """
CREATE TABLE IF NOT EXISTS companies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    kbo_number TEXT UNIQUE NOT NULL,
    sector TEXT,
    region TEXT,
    website TEXT,
    nace_code TEXT,
    revenue_eur REAL,
    ebitda_eur REAL,
    net_income_eur REAL,
    debt_eur REAL,
    gazette_notes_json TEXT DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS deals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL REFERENCES companies(id),
    stage TEXT NOT NULL CHECK (stage IN ('sourced','screened','dd','ic','portfolio','passed')),
    score INTEGER NOT NULL CHECK (score BETWEEN 0 AND 100),
    thesis_fit TEXT,
    owner_notes TEXT,
    dd_findings_json TEXT DEFAULT '{}',
    ic_memo_json TEXT DEFAULT '{}',
    ic_redteam_json TEXT DEFAULT '{}',
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (company_id) REFERENCES companies(id)
);

CREATE TABLE IF NOT EXISTS contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL REFERENCES companies(id),
    name TEXT NOT NULL,
    role TEXT,
    email TEXT,
    FOREIGN KEY (company_id) REFERENCES companies(id)
);

CREATE TABLE IF NOT EXISTS approval_actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    deal_id INTEGER REFERENCES deals(id),
    agent_name TEXT NOT NULL,
    action_type TEXT NOT NULL,
    target TEXT NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}',
    reasoning TEXT,
    sensitivity TEXT NOT NULL DEFAULT 'confidential',
    idempotency_key TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected')),
    result_text TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    decided_at TEXT,
    FOREIGN KEY (deal_id) REFERENCES deals(id)
);

CREATE TABLE IF NOT EXISTS agent_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_name TEXT NOT NULL,
    deal_id INTEGER REFERENCES deals(id),
    trigger_type TEXT NOT NULL DEFAULT 'manual',
    idempotency_key TEXT,
    status TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running','success','retrying','failed_permanent')),
    attempts INTEGER NOT NULL DEFAULT 0,
    error_text TEXT,
    trace_json TEXT NOT NULL DEFAULT '{}',
    result_json TEXT NOT NULL DEFAULT '{}',
    started_at TEXT NOT NULL DEFAULT (datetime('now')),
    finished_at TEXT,
    FOREIGN KEY (deal_id) REFERENCES deals(id)
);

CREATE TABLE IF NOT EXISTS scheduled_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    agent_name TEXT NOT NULL,
    interval_minutes INTEGER NOT NULL DEFAULT 60,
    enabled INTEGER NOT NULL DEFAULT 1,
    last_run_at TEXT,
    next_run_at TEXT
);

CREATE TABLE IF NOT EXISTS portfolio_kpis (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    deal_id INTEGER NOT NULL REFERENCES deals(id),
    month TEXT NOT NULL,
    revenue_actual REAL,
    revenue_budget REAL,
    ebitda_actual REAL,
    ebitda_budget REAL,
    cash_eur REAL,
    alert_flag INTEGER NOT NULL DEFAULT 0,
    UNIQUE (deal_id, month),
    FOREIGN KEY (deal_id) REFERENCES deals(id)
);

CREATE TABLE IF NOT EXISTS doc_chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    deal_id INTEGER REFERENCES deals(id),
    filename TEXT NOT NULL,
    sensitivity TEXT NOT NULL DEFAULT 'confidential',
    chunk_idx INTEGER NOT NULL,
    content TEXT NOT NULL,
    -- hash-suffixed name of the stored file, used to detect identical re-uploads
    source_hash TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (deal_id) REFERENCES deals(id)
);

CREATE INDEX IF NOT EXISTS idx_doc_chunks_deal ON doc_chunks(deal_id);
CREATE INDEX IF NOT EXISTS idx_doc_chunks_file ON doc_chunks(filename);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL DEFAULT (datetime('now')),
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    deal_id INTEGER REFERENCES deals(id),
    sensitivity TEXT NOT NULL DEFAULT 'public',
    model_tier TEXT,
    details_json TEXT NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_audit_logs_deal ON audit_logs(deal_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_ts ON audit_logs(ts);

-- ========================================================================== --
-- Public Praes radar tables (the 9 tables above stay untouched)
-- ========================================================================== --
CREATE TABLE IF NOT EXISTS public_company_cache (
    enterprise_number TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    raw_json TEXT NOT NULL DEFAULT '{}',
    normalized_json TEXT NOT NULL DEFAULT '{}',
    fetched_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS report_orders (
    id TEXT PRIMARY KEY,
    enterprise_number TEXT NOT NULL,
    email TEXT NOT NULL,
    lang TEXT NOT NULL DEFAULT 'nl' CHECK (lang IN ('nl','en')),
    status TEXT NOT NULL DEFAULT 'pending_payment'
        CHECK (status IN ('pending_payment','paid_generating','ready','failed','refunded')),
    stripe_session_id TEXT UNIQUE,
    stripe_payment_intent_id TEXT,
    access_token TEXT NOT NULL UNIQUE,
    amount_cents INTEGER NOT NULL DEFAULT 2900,
    currency TEXT NOT NULL DEFAULT 'EUR',
    company_snapshot_json TEXT NOT NULL DEFAULT '{}',
    metrics_json TEXT NOT NULL DEFAULT '{}',
    report_json TEXT NOT NULL DEFAULT '{}',
    pdf_path TEXT,
    xlsx_path TEXT,
    error_message TEXT,
    email_sent_at TEXT,
    instant_delivery_waiver INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_report_orders_status ON report_orders(status);
CREATE INDEX IF NOT EXISTS idx_report_orders_email ON report_orders(email);

CREATE TABLE IF NOT EXISTS radar_subscriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL,
    company_name TEXT,
    lang TEXT NOT NULL DEFAULT 'nl' CHECK (lang IN ('nl','en')),
    stripe_customer_id TEXT,
    stripe_subscription_id TEXT UNIQUE,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending','active','past_due','canceled')),
    sector_nace_codes TEXT NOT NULL DEFAULT '[]',
    region TEXT NOT NULL DEFAULT 'all',
    min_equity_eur REAL,
    min_net_income_eur REAL,
    min_years_active INTEGER,
    sent_enterprises_json TEXT NOT NULL DEFAULT '[]',
    last_run_at TEXT,
    next_run_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    access_token TEXT UNIQUE,
    last_export_path TEXT,
    last_export_at TEXT,
    last_matches_json TEXT NOT NULL DEFAULT '[]',
    last_meta_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_radar_sub_status ON radar_subscriptions(status, next_run_at);

CREATE TABLE IF NOT EXISTS custom_radar_inquiries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    firm TEXT,
    email TEXT NOT NULL,
    criteria_text TEXT NOT NULL,
    lang TEXT NOT NULL DEFAULT 'nl' CHECK (lang IN ('nl','en')),
    status TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new','contacted','won','archived')),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS preview_rate_limits (
    ip_hash TEXT NOT NULL,
    day_key TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (ip_hash, day_key)
);

CREATE TABLE IF NOT EXISTS webhook_events (
    event_id TEXT PRIMARY KEY,
    event_type TEXT,
    processed_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'processed'
);

-- Optional CSV seed list for live sector scans (see backend/scripts/import_kbo_seed.py).
-- Kept separate from the radar tables so provider lookups always stay cheap.
CREATE TABLE IF NOT EXISTS kbo_seed_enterprises (
    enterprise_number TEXT PRIMARY KEY,
    name TEXT,
    nace_code TEXT,
    region TEXT,
    status TEXT DEFAULT 'active',
    municipality TEXT,
    source TEXT,
    updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_kbo_seed_nace ON kbo_seed_enterprises(nace_code);
"""


def init_db() -> None:
    os.makedirs(DOCS_DIR, exist_ok=True)
    os.makedirs(REPORTS_DIR, exist_ok=True)
    with _lock, _connect() as conn:
        conn.executescript(SCHEMA)
        # lightweight migration for databases created before result_json existed
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(agent_runs)").fetchall()}
        if "result_json" not in cols:
            conn.execute("ALTER TABLE agent_runs ADD COLUMN result_json TEXT NOT NULL DEFAULT '{}'")
        doc_cols = {r["name"] for r in conn.execute("PRAGMA table_info(doc_chunks)").fetchall()}
        if "source_hash" not in doc_cols:
            conn.execute("ALTER TABLE doc_chunks ADD COLUMN source_hash TEXT NOT NULL DEFAULT ''")
        radar_cols = {r["name"] for r in conn.execute("PRAGMA table_info(radar_subscriptions)").fetchall()}
        if "last_matches_json" not in radar_cols:
            conn.execute("ALTER TABLE radar_subscriptions ADD COLUMN last_matches_json TEXT NOT NULL DEFAULT '[]'")
        if "last_meta_json" not in radar_cols:
            conn.execute("ALTER TABLE radar_subscriptions ADD COLUMN last_meta_json TEXT NOT NULL DEFAULT '{}'")
        conn.commit()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# --------------------------------------------------------------------------- #
# audit log (append-only)
# --------------------------------------------------------------------------- #
def audit_log(
    actor: str,
    action: str,
    deal_id: Optional[int] = None,
    sensitivity: str = "public",
    model_tier: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
) -> int:
    import json

    details_json = json.dumps(details or {}, ensure_ascii=False)
    with _lock, _connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO audit_logs (actor, action, deal_id, sensitivity, model_tier, details_json)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (actor, action, deal_id, sensitivity, model_tier, details_json),
        )
        conn.commit()
        return cur.lastrowid


def get_audit_logs(limit: int = 200, deal_id: Optional[int] = None) -> List[Dict[str, Any]]:
    import json

    with _lock, _connect() as conn:
        if deal_id is not None:
            rows = conn.execute(
                """
                SELECT * FROM audit_logs
                WHERE deal_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (deal_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
    return [dict(r) for r in rows]


# --------------------------------------------------------------------------- #
# companies / deals
# --------------------------------------------------------------------------- #
def upsert_company(
    name: str,
    kbo_number: str,
    sector: Optional[str] = None,
    region: Optional[str] = None,
    website: Optional[str] = None,
    nace_code: Optional[str] = None,
    revenue_eur: Optional[float] = None,
    ebitda_eur: Optional[float] = None,
    net_income_eur: Optional[float] = None,
    debt_eur: Optional[float] = None,
    gazette_notes: Optional[Dict[str, Any]] = None,
) -> int:
    import json

    gazette_json = json.dumps(gazette_notes or {}, ensure_ascii=False)
    with _lock, _connect() as conn:
        cur = conn.execute(
            "SELECT id FROM companies WHERE kbo_number = ?",
            (kbo_number,),
        )
        row = cur.fetchone()
        if row:
            company_id = row["id"]
            conn.execute(
                """
                UPDATE companies SET name=?, sector=?, region=?, website=?, nace_code=?,
                    revenue_eur=?, ebitda_eur=?, net_income_eur=?, debt_eur=?,
                    gazette_notes_json=?
                WHERE id=?
                """,
                (
                    name, sector, region, website, nace_code,
                    revenue_eur, ebitda_eur, net_income_eur, debt_eur,
                    gazette_json, company_id,
                ),
            )
        else:
            cur = conn.execute(
                """
                INSERT INTO companies
                (name, kbo_number, sector, region, website, nace_code,
                 revenue_eur, ebitda_eur, net_income_eur, debt_eur, gazette_notes_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    name, kbo_number, sector, region, website, nace_code,
                    revenue_eur, ebitda_eur, net_income_eur, debt_eur,
                    gazette_json,
                ),
            )
            company_id = cur.lastrowid
        conn.commit()
    return company_id


def get_company(company_id: int) -> Optional[Dict[str, Any]]:
    import json

    with _lock, _connect() as conn:
        row = conn.execute(
            "SELECT * FROM companies WHERE id = ?", (company_id,)
        ).fetchone()
    if not row:
        return None
    d = dict(row)
    try:
        d["gazette_notes"] = json.loads(d.get("gazette_notes_json") or "{}")
    except Exception:
        d["gazette_notes"] = {}
    return d


def upsert_deal(
    company_id: int,
    stage: str = "sourced",
    score: int = 0,
    thesis_fit: Optional[str] = None,
    owner_notes: Optional[str] = None,
    dd_findings: Optional[Dict[str, Any]] = None,
    ic_memo: Optional[Dict[str, Any]] = None,
    ic_redteam: Optional[Dict[str, Any]] = None,
) -> int:
    import json

    with _lock, _connect() as conn:
        cur = conn.execute(
            "SELECT id FROM deals WHERE company_id = ?", (company_id,)
        )
        row = cur.fetchone()
        if row:
            deal_id = row["id"]
            conn.execute(
                """
                UPDATE deals SET stage=?, score=?, thesis_fit=?, owner_notes=?,
                    dd_findings_json=?, ic_memo_json=?, ic_redteam_json=?,
                    updated_at=datetime('now')
                WHERE id=?
                """,
                (
                    stage, score, thesis_fit, owner_notes,
                    json.dumps(dd_findings or {}, ensure_ascii=False),
                    json.dumps(ic_memo or {}, ensure_ascii=False),
                    json.dumps(ic_redteam or {}, ensure_ascii=False),
                    deal_id,
                ),
            )
        else:
            cur = conn.execute(
                """
                INSERT INTO deals
                (company_id, stage, score, thesis_fit, owner_notes,
                 dd_findings_json, ic_memo_json, ic_redteam_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    company_id, stage, score, thesis_fit, owner_notes,
                    json.dumps(dd_findings or {}, ensure_ascii=False),
                    json.dumps(ic_memo or {}, ensure_ascii=False),
                    json.dumps(ic_redteam or {}, ensure_ascii=False),
                ),
            )
            deal_id = cur.lastrowid
        conn.commit()
    return deal_id


def get_deals() -> List[Dict[str, Any]]:
    import json

    with _lock, _connect() as conn:
        rows = conn.execute(
            """
            SELECT d.*, c.name AS company_name, c.kbo_number, c.sector, c.region,
                   c.website, c.nace_code, c.revenue_eur, c.ebitda_eur,
                   c.net_income_eur, c.debt_eur, c.gazette_notes_json
            FROM deals d
            JOIN companies c ON c.id = d.company_id
            ORDER BY d.id DESC
            """
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        for key in ("dd_findings_json", "ic_memo_json", "ic_redteam_json", "gazette_notes_json"):
            try:
            # keep raw json string + parsed variant
                parsed_key = key.replace("_json", "")
                d[parsed_key] = json.loads(d.get(key) or "{}")
            except Exception:
                d[parsed_key] = {}
        out.append(d)
    return out


def get_deal(deal_id: int) -> Optional[Dict[str, Any]]:
    import json

    with _lock, _connect() as conn:
        row = conn.execute(
            """
            SELECT d.*, c.name AS company_name, c.kbo_number, c.sector, c.region,
                   c.website, c.nace_code, c.revenue_eur, c.ebitda_eur,
                   c.net_income_eur, c.debt_eur, c.gazette_notes_json
            FROM deals d
            JOIN companies c ON c.id = d.company_id
            WHERE d.id = ?
            """,
            (deal_id,),
        ).fetchone()
    if not row:
        return None
    d = dict(row)
    for key in ("dd_findings_json", "ic_memo_json", "ic_redteam_json", "gazette_notes_json"):
        try:
            parsed_key = key.replace("_json", "")
            d[parsed_key] = json.loads(d.get(key) or "{}")
        except Exception:
            d[parsed_key] = {}
    return d


def update_deal_stage(deal_id: int, stage: str) -> None:
    with _lock, _connect() as conn:
        conn.execute(
            "UPDATE deals SET stage=?, updated_at=datetime('now') WHERE id=?",
            (stage, deal_id),
        )
        conn.commit()


def get_company_by_kbo(kbo_number: str) -> Optional[Dict[str, Any]]:
    with _lock, _connect() as conn:
        row = conn.execute(
            "SELECT id FROM companies WHERE kbo_number = ?", (kbo_number,)
        ).fetchone()
    return get_company(row["id"]) if row else None


def get_deal_by_company(company_id: int) -> Optional[Dict[str, Any]]:
    with _lock, _connect() as conn:
        row = conn.execute(
            "SELECT id FROM deals WHERE company_id = ? ORDER BY id LIMIT 1",
            (company_id,),
        ).fetchone()
    return get_deal(row["id"]) if row else None


def get_contacts(company_id: int) -> List[Dict[str, Any]]:
    with _lock, _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM contacts WHERE company_id = ? ORDER BY id",
            (company_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def upsert_contact(
    company_id: int,
    name: str,
    role: Optional[str] = None,
    email: Optional[str] = None,
) -> int:
    """Idempotent on (company_id, name) or (company_id, email) — no duplicate contacts."""
    with _lock, _connect() as conn:
        row = conn.execute(
            """
            SELECT id FROM contacts
            WHERE company_id = ? AND (name = ? OR (email IS NOT NULL AND email = ?))
            """,
            (company_id, name, email),
        ).fetchone()
        if row:
            conn.execute(
                "UPDATE contacts SET name = ?, role = ?, email = ? WHERE id = ?",
                (name, role, email, row["id"]),
            )
            conn.commit()
            return row["id"]
        cur = conn.execute(
            "INSERT INTO contacts (company_id, name, role, email) VALUES (?, ?, ?, ?)",
            (company_id, name, role, email),
        )
        conn.commit()
        return cur.lastrowid


# --------------------------------------------------------------------------- #
# approval actions
# --------------------------------------------------------------------------- #
def create_approval_action(
    deal_id: Optional[int],
    agent_name: str,
    action_type: str,
    target: str,
    payload: Dict[str, Any],
    reasoning: Optional[str] = None,
    sensitivity: str = "confidential",
    idempotency_key: Optional[str] = None,
) -> int:
    import json, uuid

    if idempotency_key is None:
        idempotency_key = str(uuid.uuid4())
    with _lock, _connect() as conn:
        # idempotency: return existing row if same key already present
        existing = conn.execute(
            "SELECT id, status FROM approval_actions WHERE idempotency_key = ?",
            (idempotency_key,),
        ).fetchone()
        if existing:
            return existing["id"]
        cur = conn.execute(
            """
            INSERT INTO approval_actions
            (deal_id, agent_name, action_type, target, payload_json, reasoning,
             sensitivity, idempotency_key, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending')
            """,
            (
                deal_id, agent_name, action_type, target,
                json.dumps(payload, ensure_ascii=False), reasoning, sensitivity,
                idempotency_key,
            ),
        )
        conn.commit()
        return cur.lastrowid


def approval_exists(
    deal_id: Optional[int],
    action_type: str,
    target: str,
    agent_name: Optional[str] = None,
    statuses: Tuple[str, ...] = ("pending", "approved"),
) -> bool:
    """True when a matching approval request already exists.

    Used to prevent duplicate outreach to the same contact for the same deal,
    independent of the idempotency key that originally created it.
    """
    if not statuses:
        return False
    placeholders = ",".join("?" for _ in statuses)
    sql = (
        "SELECT 1 FROM approval_actions WHERE deal_id IS ? AND action_type = ? "
        f"AND target = ? AND status IN ({placeholders})"
    )
    params: List[Any] = [deal_id, action_type, target, *statuses]
    if agent_name is not None:
        sql += " AND agent_name = ?"
        params.append(agent_name)
    sql += " LIMIT 1"
    with _lock, _connect() as conn:
        return conn.execute(sql, tuple(params)).fetchone() is not None


def get_approvals(status: Optional[str] = None) -> List[Dict[str, Any]]:
    import json

    with _lock, _connect() as conn:
        if status:
            rows = conn.execute(
                """
                SELECT a.*, d.id AS deal_internal_id, c.name AS company_name
                FROM approval_actions a
                LEFT JOIN deals d ON d.id = a.deal_id
                LEFT JOIN companies c ON c.id = d.company_id
                WHERE a.status = ?
                ORDER BY a.created_at DESC
                """,
                (status,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT a.*, d.id AS deal_internal_id, c.name AS company_name
                FROM approval_actions a
                LEFT JOIN deals d ON d.id = a.deal_id
                LEFT JOIN companies c ON c.id = d.company_id
                ORDER BY a.created_at DESC
                """
            ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        try:
            d["payload"] = json.loads(d.get("payload_json") or "{}")
        except Exception:
            d["payload"] = {}
        out.append(d)
    return out


def decide_approval(approval_id: int, decision: str, actor: str = "user") -> Optional[Dict[str, Any]]:
    """Approve or reject a pending approval action. Returns the row or None."""
    import json

    if decision not in ("approve", "reject"):
        raise ValueError("decision must be 'approve' or 'reject'")
    status_map = {"approve": "approved", "reject": "rejected"}
    with _lock, _connect() as conn:
        row = conn.execute(
            "SELECT * FROM approval_actions WHERE id = ? AND status = 'pending'",
            (approval_id,),
        ).fetchone()
        if not row:
            return None
        conn.execute(
            """
            UPDATE approval_actions
            SET status = ?, decided_at = datetime('now')
            WHERE id = ?
            """,
            (status_map[decision], approval_id),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM approval_actions WHERE id = ?", (approval_id,)
        ).fetchone()
    return dict(row)


def set_approval_result(approval_id: int, result_text: Optional[str]) -> None:
    """Persist what an approved action executed, so the inbox can show it later."""
    with _lock, _connect() as conn:
        conn.execute(
            "UPDATE approval_actions SET result_text = ? WHERE id = ?",
            (result_text, approval_id),
        )
        conn.commit()


# --------------------------------------------------------------------------- #
# agent runs
# --------------------------------------------------------------------------- #
def start_agent_run(
    agent_name: str,
    deal_id: Optional[int] = None,
    trigger_type: str = "manual",
    idempotency_key: Optional[str] = None,
) -> int:
    if idempotency_key is None:
        idempotency_key = str(uuid.uuid4())
    with _lock, _connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO agent_runs
            (agent_name, deal_id, trigger_type, idempotency_key, status, attempts)
            VALUES (?, ?, ?, ?, 'running', 0)
            """,
            (agent_name, deal_id, trigger_type, idempotency_key),
        )
        conn.commit()
        return cur.lastrowid


def finish_agent_run(
    run_id: int,
    status: str,
    attempts: int = 1,
    error_text: Optional[str] = None,
    trace: Optional[Dict[str, Any]] = None,
    result: Optional[Dict[str, Any]] = None,
) -> None:
    with _lock, _connect() as conn:
        conn.execute(
            """
            UPDATE agent_runs
            SET status = ?, attempts = ?, error_text = ?, trace_json = ?, result_json = ?,
                finished_at = datetime('now')
            WHERE id = ?
            """,
            (
                status, attempts, error_text,
                json.dumps(trace or {}, ensure_ascii=False),
                json.dumps(result or {}, ensure_ascii=False),
                run_id,
            ),
        )
        conn.commit()


def _parse_run_row(r: sqlite3.Row) -> Dict[str, Any]:
    d = dict(r)
    for key in ("trace_json", "result_json"):
        parsed_key = key.replace("_json", "")
        try:
            d[parsed_key] = json.loads(d.get(key) or "{}")
        except Exception:
            d[parsed_key] = {}
    return d


def get_successful_run_by_key(idempotency_key: str) -> Optional[Dict[str, Any]]:
    """Return the stored successful run for an idempotency key, if any."""
    with _lock, _connect() as conn:
        row = conn.execute(
            """
            SELECT * FROM agent_runs
            WHERE idempotency_key = ? AND status = 'success'
            ORDER BY id LIMIT 1
            """,
            (idempotency_key,),
        ).fetchone()
    return _parse_run_row(row) if row else None


def get_run(run_id: int) -> Optional[Dict[str, Any]]:
    with _lock, _connect() as conn:
        row = conn.execute(
            """
            SELECT ar.*, d.id AS deal_internal_id, c.name AS company_name
            FROM agent_runs ar
            LEFT JOIN deals d ON d.id = ar.deal_id
            LEFT JOIN companies c ON c.id = d.company_id
            WHERE ar.id = ?
            """,
            (run_id,),
        ).fetchone()
    return _parse_run_row(row) if row else None


def get_agent_runs(limit: int = 100) -> List[Dict[str, Any]]:
    with _lock, _connect() as conn:
        rows = conn.execute(
            """
            SELECT ar.*, d.id AS deal_internal_id, c.name AS company_name
            FROM agent_runs ar
            LEFT JOIN deals d ON d.id = ar.deal_id
            LEFT JOIN companies c ON c.id = d.company_id
            ORDER BY ar.id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [_parse_run_row(r) for r in rows]


# --------------------------------------------------------------------------- #
# scheduled jobs
# --------------------------------------------------------------------------- #
def get_scheduled_jobs() -> List[Dict[str, Any]]:
    with _lock, _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM scheduled_jobs ORDER BY id"
        ).fetchall()
    return [dict(r) for r in rows]


def update_scheduled_job(job_id: int, enabled: bool) -> None:
    with _lock, _connect() as conn:
        conn.execute(
            "UPDATE scheduled_jobs SET enabled = ? WHERE id = ?",
            (1 if enabled else 0, job_id),
        )
        conn.commit()


def touch_scheduled_job(job_id: int) -> None:
    """Record a run now and schedule the next one (timezone-aware UTC ISO)."""
    now = datetime.now(timezone.utc)
    with _lock, _connect() as conn:
        row = conn.execute(
            "SELECT interval_minutes FROM scheduled_jobs WHERE id = ?", (job_id,)
        ).fetchone()
        if not row:
            return
        next_run = now + timedelta(minutes=max(1, int(row["interval_minutes"] or 60)))
        conn.execute(
            "UPDATE scheduled_jobs SET last_run_at = ?, next_run_at = ? WHERE id = ?",
            (now.isoformat(), next_run.isoformat(), job_id),
        )
        conn.commit()


# --------------------------------------------------------------------------- #
# portfolio KPIs
# --------------------------------------------------------------------------- #
def upsert_portfolio_kpi(
    deal_id: int,
    month: str,
    revenue_actual: Optional[float],
    revenue_budget: Optional[float],
    ebitda_actual: Optional[float],
    ebitda_budget: Optional[float],
    cash_eur: Optional[float],
    alert_flag: int = 0,
) -> None:
    with _lock, _connect() as conn:
        conn.execute(
            """
            INSERT INTO portfolio_kpis
            (deal_id, month, revenue_actual, revenue_budget, ebitda_actual,
             ebitda_budget, cash_eur, alert_flag)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(deal_id, month) DO UPDATE SET
                revenue_actual=excluded.revenue_actual,
                revenue_budget=excluded.revenue_budget,
                ebitda_actual=excluded.ebitda_actual,
                ebitda_budget=excluded.ebitda_budget,
                cash_eur=excluded.cash_eur,
                alert_flag=excluded.alert_flag
            """,
            (
                deal_id, month, revenue_actual, revenue_budget,
                ebitda_actual, ebitda_budget, cash_eur, alert_flag,
            ),
        )
        conn.commit()


def get_portfolio_kpis(deal_id: Optional[int] = None) -> List[Dict[str, Any]]:
    with _lock, _connect() as conn:
        if deal_id is not None:
            rows = conn.execute(
                """
                SELECT pk.*, d.id AS deal_internal_id, c.name AS company_name
                FROM portfolio_kpis pk
                JOIN deals d ON d.id = pk.deal_id
                JOIN companies c ON c.id = d.company_id
                WHERE pk.deal_id = ?
                ORDER BY pk.month
                """,
                (deal_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT pk.*, d.id AS deal_internal_id, c.name AS company_name
                FROM portfolio_kpis pk
                JOIN deals d ON d.id = pk.deal_id
                JOIN companies c ON c.id = d.company_id
                ORDER BY CASE WHEN pk.alert_flag = 1 THEN 0 ELSE 1 END, pk.deal_id, pk.month
                """
            ).fetchall()
    return [dict(r) for r in rows]


# --------------------------------------------------------------------------- #
# document store
# --------------------------------------------------------------------------- #
def _sanitize_filename(filename: str) -> str:
    base = os.path.basename(filename)
    base = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    if not base:
        base = "upload"
    return base


def _allowed_file(filename: str) -> bool:
    _, ext = os.path.splitext(filename)
    return ext.lower() in ALLOWED_EXTENSIONS


def save_upload(
    deal_id: Optional[int],
    filename: str,
    content_bytes: bytes,
    sensitivity: str = "confidential",
) -> Tuple[str, str]:
    """Save an uploaded file to backend/data/docs/ . Returns (stored_path, sanitized_name)."""
    if len(content_bytes) > MAX_UPLOAD_BYTES:
        raise ValueError("file too large (max 5MB)")
    if not _allowed_file(filename):
        raise ValueError("file type not allowed")
    safe = _sanitize_filename(filename)
    # block path traversal / absolute paths
    stored_path = os.path.join(DOCS_DIR, safe)
    if os.path.commonpath([os.path.abspath(stored_path), os.path.abspath(DOCS_DIR)]) != os.path.abspath(DOCS_DIR):
        raise ValueError("unsafe path")
    # dedupe by hash prefix
    digest = hashlib.sha256(content_bytes).hexdigest()[:12]
    name_root, ext = os.path.splitext(safe)
    final_name = f"{name_root}_{digest}{ext}"
    final_path = os.path.join(DOCS_DIR, final_name)
    with open(final_path, "wb") as f:
        f.write(content_bytes)
    return final_path, final_name


def _extract_text(filepath: str) -> str:
    ext = os.path.splitext(filepath)[1].lower()
    try:
        if ext == ".pdf":
            try:
                from pypdf import PdfReader
                reader = PdfReader(filepath)
                parts = []
                for page in reader.pages:
                    try:
                        parts.append(page.extract_text() or "")
                    except Exception:
                        parts.append("")
                return "\n".join(parts)
            except Exception:
                # graceful fallback: treat as binary-unsupported
                return f"[PDF text extraction unavailable for {os.path.basename(filepath)}]"
        if ext == ".xlsx":
            try:
                from openpyxl import load_workbook
                wb = load_workbook(filepath, read_only=True, data_only=True)
                parts = []
                for sheet in wb.worksheets:
                    parts.append(f"--- sheet: {sheet.title} ---")
                    for row in sheet.iter_rows(values_only=True):
                        cells = [str(c) for c in row if c is not None]
                        if cells:
                            parts.append(" | ".join(cells))
                return "\n".join(parts)
            except Exception:
                return f"[Excel text extraction unavailable for {os.path.basename(filepath)}]"
        # .txt / .csv
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except Exception as exc:
        return f"[error reading {os.path.basename(filepath)}: {exc}]"


def index_document(
    deal_id: Optional[int],
    filename: str,
    content_bytes: bytes,
    sensitivity: str = "confidential",
) -> int:
    """Save file, extract text, chunk it, store chunks. Returns number of chunks.

    The original filename is kept for display and citations; the file on disk gets
    a content-hash suffix. Re-uploading identical content is a no-op; uploading a
    changed file under the same name replaces its chunks.
    """
    display_name = _sanitize_filename(filename)
    path, stored_name = save_upload(deal_id, filename, content_bytes, sensitivity)
    text = _extract_text(path)
    chunks = _chunk_text(text, target_size=800)
    with _lock, _connect() as conn:
        # `IS` also matches deal_id = NULL.
        existing = conn.execute(
            "SELECT COUNT(*) AS c, COALESCE(MIN(source_hash), '') AS h FROM doc_chunks "
            "WHERE deal_id IS ? AND filename = ?",
            (deal_id, display_name),
        ).fetchone()
        if existing["c"] and existing["h"] == stored_name:
            return existing["c"]
        if existing["c"]:
            conn.execute(
                "DELETE FROM doc_chunks WHERE deal_id IS ? AND filename = ?",
                (deal_id, display_name),
            )
        for idx, chunk in enumerate(chunks):
            conn.execute(
                """
                INSERT INTO doc_chunks (deal_id, filename, sensitivity, chunk_idx, content, source_hash)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (deal_id, display_name, sensitivity, idx, chunk, stored_name),
            )
        conn.commit()
    return len(chunks)


def _chunk_text(text: str, target_size: int = 800) -> List[str]:
    if not text:
        return []
    # split on paragraphs first, then on size
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: List[str] = []
    cur = ""
    for p in paras:
        if len(cur) + len(p) + 1 <= target_size:
            cur = (cur + "\n\n" + p).strip() if cur else p
        else:
            if cur:
                chunks.append(cur)
            cur = p
    if cur:
        chunks.append(cur)
    # final safety split for very long paragraphs
    out: List[str] = []
    for c in chunks:
        if len(c) <= target_size:
            out.append(c)
        else:
            for i in range(0, len(c), target_size):
                out.append(c[i : i + target_size])
    return out


# --------------------------------------------------------------------------- #
# keyword + TF-IDF search over doc_chunks
# --------------------------------------------------------------------------- #
def _tokenize(text: str) -> List[str]:
    return re.findall(r"[A-Za-z0-9À-ž'-]+", text.lower())


def search_documents(
    query: str,
    deal_id: Optional[int] = None,
    top_k: int = 5,
) -> List[Dict[str, Any]]:
    """Keyword + TF-IDF scoring. Returns chunks with citations [filename#chunk_idx]."""
    import json

    query_terms = [t for t in _tokenize(query) if len(t) > 2]
    if not query_terms:
        return []

    with _lock, _connect() as conn:
        if deal_id is not None:
            rows = conn.execute(
                "SELECT * FROM doc_chunks WHERE deal_id = ? ORDER BY filename, chunk_idx",
                (deal_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM doc_chunks ORDER BY filename, chunk_idx"
            ).fetchall()

    if not rows:
        return []

    docs = [dict(r) for r in rows]
    N = len(docs)

    # document frequency per term
    df: Dict[str, int] = {}
    tokenized_docs: List[List[str]] = []
    for d in docs:
        toks = _tokenize(d["content"])
        tokenized_docs.append(toks)
        seen = set(toks)
        for t in seen:
            df[t] = df.get(t, 0) + 1

    def idf(term: str) -> float:
        return math.log((N + 1) / (df.get(term, 0) + 1)) + 1.0

    scored: List[Tuple[float, Dict[str, Any]]] = []
    for d, toks in zip(docs, tokenized_docs):
        score = 0.0
        for q in query_terms:
            tf = toks.count(q) / max(len(toks), 1)
            score += tf * idf(q)
        if score > 0:
            scored.append((score, d))

    scored.sort(key=lambda x: x[0], reverse=True)
    results: List[Dict[str, Any]] = []
    for score, d in scored[:top_k]:
        citation = f"{d['filename']}#{d['chunk_idx']}"
        results.append(
            {
                "id": d["id"],
                "deal_id": d["deal_id"],
                "filename": d["filename"],
                "chunk_idx": d["chunk_idx"],
                "sensitivity": d["sensitivity"],
                "content": d["content"],
                "score": round(score, 4),
                "citation": citation,
            }
        )
    return results


# --------------------------------------------------------------------------- #
# stats helpers (dashboard)
# --------------------------------------------------------------------------- #
def dashboard_stats() -> Dict[str, Any]:
    with _lock, _connect() as conn:
        active_deals = conn.execute(
            "SELECT COUNT(*) AS c FROM deals WHERE stage != 'passed'"
        ).fetchone()["c"]
        avg_score = conn.execute(
            "SELECT AVG(score) AS a FROM deals"
        ).fetchone()["a"]
        pending = conn.execute(
            "SELECT COUNT(*) AS c FROM approval_actions WHERE status='pending'"
        ).fetchone()["c"]
        # Computed live from the KPI figures, so the count can never go stale:
        # it reflects both the latest Ops check and any updated actuals/budgets.
        alerts = conn.execute(
            """
            SELECT COUNT(*) AS c FROM portfolio_kpis
            WHERE ebitda_actual IS NOT NULL AND ebitda_budget IS NOT NULL AND ebitda_budget != 0
              AND (ebitda_actual - ebitda_budget) / ABS(ebitda_budget) < -0.15
            """
        ).fetchone()["c"]
        agent_runs = conn.execute(
            "SELECT COUNT(*) AS c FROM agent_runs"
        ).fetchone()["c"]
        llm_rows = conn.execute(
            "SELECT details_json FROM audit_logs WHERE action = 'llm_call'"
        ).fetchall()
    model_cost = 0.0
    for r in llm_rows:
        try:
            model_cost += float(json.loads(r["details_json"] or "{}").get("est_cost_usd") or 0.0)
        except Exception:
            pass
    return {
        "active_deals": active_deals,
        "avg_score": round(avg_score or 0, 1),
        "pending_approvals": pending,
        "portfolio_alerts": alerts,
        "agent_runs": agent_runs,
        "llm_calls": len(llm_rows),
        "model_cost_usd": round(model_cost, 4),
    }


# =========================================================================== #
# Public Praes radar data access
# =========================================================================== #
def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_json_cols(row: sqlite3.Row, columns: Tuple[str, ...]) -> Dict[str, Any]:
    d = dict(row)
    for col in columns:
        try:
            d[col.replace("_json", "")] = json.loads(d.get(col) or "null")
        except Exception:
            d[col.replace("_json", "")] = None
    return d


# ---- public company cache ---------------------------------------------- #
def get_cached_company(
    enterprise_number: str, provider: str, allow_expired: bool = False
) -> Optional[Dict[str, Any]]:
    with _lock, _connect() as conn:
        row = conn.execute(
            "SELECT * FROM public_company_cache WHERE enterprise_number = ? AND provider = ?",
            (enterprise_number, provider),
        ).fetchone()
    if not row:
        return None
    if not allow_expired:
        try:
            if datetime.fromisoformat(row["expires_at"]) <= datetime.now(timezone.utc):
                return None
        except Exception:
            return None
    return {
        "enterprise_number": row["enterprise_number"],
        "provider": row["provider"],
        "raw": json.loads(row["raw_json"] or "{}"),
        "normalized": json.loads(row["normalized_json"] or "{}"),
        "fetched_at": row["fetched_at"],
        "expires_at": row["expires_at"],
    }


def set_cached_company(
    enterprise_number: str,
    provider: str,
    raw: Dict[str, Any],
    normalized: Dict[str, Any],
    ttl_hours: float,
) -> None:
    now = datetime.now(timezone.utc)
    expires = now + timedelta(hours=max(0.0, ttl_hours))
    with _lock, _connect() as conn:
        conn.execute(
            """
            INSERT INTO public_company_cache
            (enterprise_number, provider, raw_json, normalized_json, fetched_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(enterprise_number) DO UPDATE SET
                provider = excluded.provider,
                raw_json = excluded.raw_json,
                normalized_json = excluded.normalized_json,
                fetched_at = excluded.fetched_at,
                expires_at = excluded.expires_at
            """,
            (
                enterprise_number, provider,
                json.dumps(raw, ensure_ascii=False),
                json.dumps(normalized, ensure_ascii=False),
                now.isoformat(), expires.isoformat(),
            ),
        )
        conn.commit()


# ---- report orders ------------------------------------------------------ #
def create_report_order(order: Dict[str, Any]) -> Dict[str, Any]:
    now = _utcnow_iso()
    with _lock, _connect() as conn:
        conn.execute(
            """
            INSERT INTO report_orders
            (id, enterprise_number, email, lang, status, stripe_session_id,
             stripe_payment_intent_id, access_token, amount_cents, currency,
             company_snapshot_json, metrics_json, report_json, instant_delivery_waiver,
             created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '{}', ?, ?, ?)
            """,
            (
                order["id"], order["enterprise_number"], order["email"], order.get("lang", "nl"),
                order.get("status", "pending_payment"), order.get("stripe_session_id"),
                order.get("stripe_payment_intent_id"), order["access_token"],
                order.get("amount_cents", 2900), order.get("currency", "EUR"),
                json.dumps(order.get("company_snapshot") or {}, ensure_ascii=False),
                json.dumps(order.get("metrics") or {}, ensure_ascii=False),
                1 if order.get("instant_delivery_waiver") else 0,
                now, now,
            ),
        )
        conn.commit()
    return get_report_order(order["id"]) or {}


_ORDER_FIELDS = {
    "status", "stripe_session_id", "stripe_payment_intent_id", "company_snapshot_json",
    "metrics_json", "report_json", "pdf_path", "xlsx_path", "error_message",
    "email_sent_at", "completed_at",
}


def update_report_order(order_id: str, **fields: Any) -> None:
    updates = []
    values: List[Any] = []
    for key, value in fields.items():
        if key not in _ORDER_FIELDS:
            continue
        updates.append(f"{key} = ?")
        values.append(value)
    if not updates:
        return
    updates.append("updated_at = ?")
    values.append(_utcnow_iso())
    values.append(order_id)
    with _lock, _connect() as conn:
        conn.execute(f"UPDATE report_orders SET {', '.join(updates)} WHERE id = ?", tuple(values))
        conn.commit()


def _report_order_from_row(row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
    if not row:
        return None
    return _parse_json_cols(row, ("company_snapshot_json", "metrics_json", "report_json"))


def get_report_order(order_id: str) -> Optional[Dict[str, Any]]:
    with _lock, _connect() as conn:
        row = conn.execute("SELECT * FROM report_orders WHERE id = ?", (order_id,)).fetchone()
    return _report_order_from_row(row)


def get_report_order_by_token(access_token: str) -> Optional[Dict[str, Any]]:
    with _lock, _connect() as conn:
        row = conn.execute(
            "SELECT * FROM report_orders WHERE access_token = ?", (access_token,)
        ).fetchone()
    return _report_order_from_row(row)


def get_report_order_by_session(session_id: str) -> Optional[Dict[str, Any]]:
    with _lock, _connect() as conn:
        row = conn.execute(
            "SELECT * FROM report_orders WHERE stripe_session_id = ?", (session_id,)
        ).fetchone()
    return _report_order_from_row(row)


def list_report_orders(limit: int = 100) -> List[Dict[str, Any]]:
    with _lock, _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM report_orders ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [
        _parse_json_cols(r, ("company_snapshot_json",)) or {}
        for r in rows
    ]


# ---- radar subscriptions ------------------------------------------------ #
def create_radar_subscription(sub: Dict[str, Any]) -> int:
    now = _utcnow_iso()
    with _lock, _connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO radar_subscriptions
            (email, company_name, lang, stripe_customer_id, stripe_subscription_id, status,
             sector_nace_codes, region, min_equity_eur, min_net_income_eur, min_years_active,
             sent_enterprises_json, next_run_at, access_token, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '[]', ?, ?, ?, ?)
            """,
            (
                sub["email"], sub.get("company_name"), sub.get("lang", "nl"),
                sub.get("stripe_customer_id"), sub.get("stripe_subscription_id"),
                sub.get("status", "pending"),
                json.dumps(sub.get("sector_nace_codes") or []),
                sub.get("region", "all"),
                sub.get("min_equity_eur"), sub.get("min_net_income_eur"), sub.get("min_years_active"),
                sub.get("next_run_at"), sub["access_token"], now, now,
            ),
        )
        conn.commit()
        return int(cur.lastrowid)


_RADAR_FIELDS = {
    "email", "company_name", "lang", "stripe_customer_id", "stripe_subscription_id", "status",
    "sector_nace_codes", "region", "min_equity_eur", "min_net_income_eur", "min_years_active",
    "sent_enterprises_json", "last_run_at", "next_run_at", "last_export_path", "last_export_at",
    "last_matches_json", "last_meta_json",
}


def update_radar_subscription(sub_id: int, **fields: Any) -> None:
    updates = []
    values: List[Any] = []
    for key, value in fields.items():
        if key not in _RADAR_FIELDS:
            continue
        updates.append(f"{key} = ?")
        values.append(value)
    if not updates:
        return
    updates.append("updated_at = ?")
    values.append(_utcnow_iso())
    values.append(sub_id)
    with _lock, _connect() as conn:
        conn.execute(f"UPDATE radar_subscriptions SET {', '.join(updates)} WHERE id = ?", tuple(values))
        conn.commit()


def _radar_from_row(row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
    if not row:
        return None
    d = _parse_json_cols(row, ("sector_nace_codes_json", "sent_enterprises_json"))
    # stored columns are sector_nace_codes / sent_enterprises_json
    try:
        d["sector_nace_codes"] = json.loads(row["sector_nace_codes"] or "[]")
    except Exception:
        d["sector_nace_codes"] = []
    try:
        d["sent_enterprises"] = json.loads(row["sent_enterprises_json"] or "[]")
    except Exception:
        d["sent_enterprises"] = []
    try:
        d["last_matches"] = json.loads(row["last_matches_json"] or "[]")
    except Exception:
        d["last_matches"] = []
    try:
        d["last_meta"] = json.loads(row["last_meta_json"] or "{}")
    except Exception:
        d["last_meta"] = {}
    return d


def get_radar_subscription(sub_id: int) -> Optional[Dict[str, Any]]:
    with _lock, _connect() as conn:
        row = conn.execute("SELECT * FROM radar_subscriptions WHERE id = ?", (sub_id,)).fetchone()
    return _radar_from_row(row)


def get_radar_subscription_by_token(token: str) -> Optional[Dict[str, Any]]:
    with _lock, _connect() as conn:
        row = conn.execute(
            "SELECT * FROM radar_subscriptions WHERE access_token = ?", (token,)
        ).fetchone()
    return _radar_from_row(row)


def get_radar_subscription_by_session(session_id: str) -> Optional[Dict[str, Any]]:
    with _lock, _connect() as conn:
        row = conn.execute(
            "SELECT * FROM radar_subscriptions WHERE stripe_subscription_id = ?", (session_id,)
        ).fetchone()
    return _radar_from_row(row)


def get_radar_subscription_by_email(email: str) -> Optional[Dict[str, Any]]:
    with _lock, _connect() as conn:
        row = conn.execute(
            "SELECT * FROM radar_subscriptions WHERE lower(email) = lower(?) "
            "ORDER BY id DESC LIMIT 1",
            (email,),
        ).fetchone()
    return _radar_from_row(row)


def get_radar_subscription_by_customer(customer_id: str) -> Optional[Dict[str, Any]]:
    with _lock, _connect() as conn:
        row = conn.execute(
            "SELECT * FROM radar_subscriptions WHERE stripe_customer_id = ? ORDER BY id DESC LIMIT 1",
            (customer_id,),
        ).fetchone()
    return _radar_from_row(row)


def list_due_radar_subscriptions(now_iso: Optional[str] = None) -> List[Dict[str, Any]]:
    now_iso = now_iso or _utcnow_iso()
    with _lock, _connect() as conn:
        rows = conn.execute(
            """
            SELECT * FROM radar_subscriptions
            WHERE status = 'active' AND (next_run_at IS NULL OR next_run_at <= ?)
            ORDER BY id
            """,
            (now_iso,),
        ).fetchall()
    return [_radar_from_row(r) for r in rows]  # type: ignore[misc]


def list_radar_subscriptions(limit: int = 100) -> List[Dict[str, Any]]:
    with _lock, _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM radar_subscriptions ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [_radar_from_row(r) for r in rows]  # type: ignore[misc]


# ---- custom radar inquiries ---------------------------------------------- #
def create_custom_inquiry(data: Dict[str, Any]) -> int:
    with _lock, _connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO custom_radar_inquiries (name, firm, email, criteria_text, lang, status, created_at)
            VALUES (?, ?, ?, ?, ?, 'new', ?)
            """,
            (
                data["name"], data.get("firm"), data["email"], data["criteria_text"],
                data.get("lang", "nl"), _utcnow_iso(),
            ),
        )
        conn.commit()
        return int(cur.lastrowid)


def list_custom_inquiries(limit: int = 100) -> List[Dict[str, Any]]:
    with _lock, _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM custom_radar_inquiries ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


# ---- preview rate limits (hashed IP + day, never raw IPs) ----------------- #
def increment_rate_limit(ip_hash: str, day_key: str, limit: int) -> Tuple[bool, int]:
    with _lock, _connect() as conn:
        conn.execute(
            """
            INSERT INTO preview_rate_limits (ip_hash, day_key, count) VALUES (?, ?, 1)
            ON CONFLICT(ip_hash, day_key) DO UPDATE SET count = count + 1
            """,
            (ip_hash, day_key),
        )
        row = conn.execute(
            "SELECT count FROM preview_rate_limits WHERE ip_hash = ? AND day_key = ?",
            (ip_hash, day_key),
        ).fetchone()
        conn.commit()
    count = int(row["count"]) if row else 1
    return count <= limit, count


# ---- Stripe webhook idempotency ------------------------------------------- #
def claim_webhook_event(event_id: str, event_type: str) -> bool:
    """Return True when this event should be processed now.

    Processed events are never processed twice. Events that failed half-way
    (status != processed) may be retried by Stripe and are claimed again.
    """
    now = _utcnow_iso()
    with _lock, _connect() as conn:
        row = conn.execute(
            "SELECT status FROM webhook_events WHERE event_id = ?", (event_id,)
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO webhook_events (event_id, event_type, processed_at, status) VALUES (?, ?, ?, 'processing')",
                (event_id, event_type, now),
            )
            conn.commit()
            return True
        if row["status"] == "processed":
            return False
        conn.execute(
            "UPDATE webhook_events SET status = 'processing', processed_at = ? WHERE event_id = ?",
            (now, event_id),
        )
        conn.commit()
        return True


def finish_webhook_event(event_id: str, status: str = "processed") -> None:
    with _lock, _connect() as conn:
        conn.execute(
            "UPDATE webhook_events SET status = ?, processed_at = ? WHERE event_id = ?",
            (status, _utcnow_iso(), event_id),
        )
        conn.commit()


# ---- live sector-scan seed list ------------------------------------------- #
def upsert_kbo_seed(rows: List[Dict[str, Any]]) -> int:
    now = _utcnow_iso()
    count = 0
    with _lock, _connect() as conn:
        for r in rows:
            conn.execute(
                """
                INSERT INTO kbo_seed_enterprises
                (enterprise_number, name, nace_code, region, status, municipality, source, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(enterprise_number) DO UPDATE SET
                    name = excluded.name, nace_code = excluded.nace_code, region = excluded.region,
                    status = excluded.status, municipality = excluded.municipality,
                    source = excluded.source, updated_at = excluded.updated_at
                """,
                (
                    r["enterprise_number"], r.get("name"), r.get("nace_code"), r.get("region"),
                    r.get("status") or "active", r.get("municipality"), r.get("source") or "csv", now,
                ),
            )
            count += 1
        conn.commit()
    return count


def search_kbo_seed(
    nace_prefixes: List[str],
    region: str = "all",
    limit: int = 500,
) -> List[Dict[str, Any]]:
    clauses = []
    params: List[Any] = []
    if nace_prefixes:
        ors = " OR ".join("nace_code LIKE ?" for _ in nace_prefixes)
        clauses.append(f"({ors})")
        params.extend(f"{p}%" for p in nace_prefixes)
    if region and region != "all":
        clauses.append("lower(region) = lower(?)")
        params.append(region)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    sql = f"SELECT * FROM kbo_seed_enterprises {where} LIMIT ?"
    params.append(limit)
    with _lock, _connect() as conn:
        rows = conn.execute(sql, tuple(params)).fetchall()
    return [dict(r) for r in rows]


# ---- commercial overview for the internal workspace ---------------------- #
def public_business_stats() -> Dict[str, Any]:
    with _lock, _connect() as conn:
        orders = conn.execute("SELECT COUNT(*) AS c FROM report_orders").fetchone()["c"]
        paid = conn.execute(
            "SELECT COUNT(*) AS c FROM report_orders WHERE status IN ('paid_generating','ready')"
        ).fetchone()["c"]
        ready = conn.execute("SELECT COUNT(*) AS c FROM report_orders WHERE status = 'ready'").fetchone()["c"]
        revenue = conn.execute(
            "SELECT COALESCE(SUM(amount_cents), 0) AS s FROM report_orders WHERE status IN ('paid_generating','ready')"
        ).fetchone()["s"]
        subs_total = conn.execute("SELECT COUNT(*) AS c FROM radar_subscriptions").fetchone()["c"]
        subs_active = conn.execute(
            "SELECT COUNT(*) AS c FROM radar_subscriptions WHERE status = 'active'"
        ).fetchone()["c"]
        inquiries = conn.execute("SELECT COUNT(*) AS c FROM custom_radar_inquiries").fetchone()["c"]
        inquiries_new = conn.execute(
            "SELECT COUNT(*) AS c FROM custom_radar_inquiries WHERE status = 'new'"
        ).fetchone()["c"]
    import config  # local import: db.py loads .env before other modules read config

    weekly_eur = int(config.PRICING_EUR.get("radar_weekly_eur", 49))
    monthly_recurring = int(subs_active) * weekly_eur * 100
    return {
        "report_orders": int(orders),
        "paid_reports": int(paid),
        "ready_reports": int(ready),
        "report_revenue_eur": round(int(revenue) / 100.0, 2),
        "radar_subscriptions": int(subs_total),
        "active_radar_subscriptions": int(subs_active),
        "monthly_recurring_eur": round(monthly_recurring / 100.0, 2),
        "custom_inquiries": int(inquiries),
        "new_custom_inquiries": int(inquiries_new),
    }
