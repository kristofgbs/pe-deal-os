"""Backend API — FastAPI. CORS + all REST endpoints for Praes."""

from __future__ import annotations

import hashlib
import hmac
import io
import json
import os
import re
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

import billing
import config
import db
import kbo_adapter
import mailer
import scoring
import tools
import orchestrator
import seed
from model_router import route_llm, FRONTIER_EU_APPROVED

DEAL_STAGES = ("sourced", "screened", "dd", "ic", "portfolio", "passed")
MAX_CHAT_CHARS = 2000
SESSION_COOKIE = "pe_session"
AUTH_PUBLIC_PATHS = {
    "/health",
    "/api/auth/login",
    "/api/auth/status",
    "/api/auth/logout",
}

_FRONTEND_DIST = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "frontend", "dist")
)


def _mock_mode() -> bool:
    """Read MOCK_MODE at request time, so .env / real env is always respected."""
    return os.environ.get("MOCK_MODE", "true").lower() in ("1", "true", "yes", "on")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Startup: init DB + seed + scheduler. Shutdown: stop scheduler."""
    db.init_db()
    seed.seed()
    try:
        seed.ensure_kbo_seed()
    except Exception:
        pass
    run_scheduler = not config.flag("PRAES_DISABLE_SCHEDULER", "false")
    if run_scheduler:
        orchestrator.start_scheduler()
    try:
        yield
    finally:
        if run_scheduler:
            orchestrator.stop_scheduler()


app = FastAPI(
    title="Praes — M&A-screening voor Belgische bedrijven",
    description="Praes: public Belgian SME acquisition radar (public data only) plus the private deal workspace.",
    version="2.0.0",
    lifespan=lifespan,
)


# --------------------------------------------------------------------------- #
# auth (optional single-user access code) + CORS
# --------------------------------------------------------------------------- #
def _app_password() -> str:
    """Optional access code. The workspace is open by default; a gate only
    applies when both APP_PASSWORD and PRAES_ENABLE_AUTH=1 are set."""
    if os.environ.get("PRAES_ENABLE_AUTH", "").strip().lower() not in ("1", "true", "yes", "on"):
        return ""
    return os.environ.get("APP_PASSWORD", "")


def _session_token(password: str) -> str:
    return hmac.new(password.encode("utf-8"), b"pe-deal-os-session-v1", hashlib.sha256).hexdigest()


def _is_authenticated(request: Request) -> bool:
    password = _app_password()
    if not password:
        return True
    cookie = request.cookies.get(SESSION_COOKIE) or ""
    return hmac.compare_digest(cookie, _session_token(password))


# When auth is explicitly enabled (PRAES_ENABLE_AUTH=1 + APP_PASSWORD), every
# internal API route (except /api/public/*, the auth endpoints and /health) and
# the docs require the signed session cookie. By default the workspace is open.
@app.middleware("http")
async def require_login(request: Request, call_next):
    if _app_password():
        path = request.url.path
        is_public = path.startswith("/api/public/") or path.startswith("/api/cron/")
        is_protected = (path.startswith("/api/") or path in ("/docs", "/redoc", "/openapi.json")) and not is_public
        if is_protected and path not in AUTH_PUBLIC_PATHS and not _is_authenticated(request):
            return JSONResponse(status_code=401, content={"detail": "Authentication required"})
    return await call_next(request)


# CORS is locked to loopback origins (Vite dev server on localhost / 127.0.0.1).
# The bundled UI is served same-origin and needs no CORS at all. Any other site
# is rejected by the browser. Extra origins can be allowed explicitly via env.
_EXTRA_ORIGINS = [o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_EXTRA_ORIGINS,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


# --------------------------------------------------------------------------- #
# health / config / auth
# --------------------------------------------------------------------------- #
@app.get("/health")
def health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "mock_mode": _mock_mode(),
        "frontier_eu_approved": FRONTIER_EU_APPROVED,
        "auth_required": bool(_app_password()),
        "time": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/api/auth/status")
def auth_status(request: Request) -> Dict[str, Any]:
    return {
        "auth_required": bool(_app_password()),
        "authenticated": _is_authenticated(request),
    }


@app.post("/api/auth/login")
def auth_login(payload: Dict[str, Any], response: Response) -> Dict[str, Any]:
    password = _app_password()
    if not password:
        return {"ok": True, "auth_required": False}
    given = str(payload.get("password") or "").strip()
    if not hmac.compare_digest(given, password):
        raise HTTPException(status_code=401, detail="Invalid access code.")
    response.set_cookie(
        SESSION_COOKIE,
        _session_token(password),
        httponly=True,
        samesite="lax",
        max_age=7 * 24 * 3600,
        path="/",
    )
    return {"ok": True, "auth_required": True}


@app.post("/api/auth/logout")
def auth_logout(response: Response) -> Dict[str, Any]:
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


# --------------------------------------------------------------------------- #
# dashboard
# --------------------------------------------------------------------------- #
@app.get("/api/dashboard")
def dashboard() -> Dict[str, Any]:
    stats = db.dashboard_stats()
    with db._lock, db._connect() as conn:
        rows = conn.execute(
            "SELECT stage, COUNT(*) AS c FROM deals GROUP BY stage ORDER BY stage"
        ).fetchall()
    pipeline = [{"stage": r["stage"], "count": r["c"]} for r in rows]
    # Commercial overview of the public Praes radar (shown in the workspace).
    return {"stats": stats, "pipeline": pipeline, "business": db.public_business_stats()}


# --------------------------------------------------------------------------- #
# deals
# --------------------------------------------------------------------------- #
@app.get("/api/deals")
def list_deals(q: Optional[str] = Query(None)) -> List[Dict[str, Any]]:
    deals = db.get_deals()
    if q:
        ql = q.lower()
        deals = [
            d for d in deals
            if ql in (d.get("company_name") or "").lower()
            or ql in (d.get("stage") or "").lower()
            or ql in (d.get("sector") or "").lower()
            or ql in (d.get("region") or "").lower()
        ]
    return deals


@app.get("/api/deals/export.xlsx")
def export_pipeline() -> Response:
    """Real .xlsx export, generated in memory. Declared before /api/deals/{deal_id}."""
    buffer = io.BytesIO()
    tools.export_pipeline_xlsx(db.get_deals(), buffer)
    return Response(
        content=buffer.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="pipeline_export.xlsx"'},
    )


@app.get("/api/deals/{deal_id}")
def get_deal_endpoint(deal_id: int) -> Dict[str, Any]:
    deal = db.get_deal(deal_id)
    if not deal:
        raise HTTPException(status_code=404, detail="deal not found")
    deal["contacts"] = db.get_contacts(deal["company_id"])
    deal["documents"] = _list_documents_for_deal(deal_id)
    deal["audit_trail"] = db.get_audit_logs(limit=50, deal_id=deal_id)
    return deal


@app.post("/api/deals/{deal_id}/stage")
async def set_deal_stage(deal_id: int, request: Request) -> Dict[str, Any]:
    """Accept JSON {"stage": ...} (frontend) or form field `stage` (curl)."""
    if not db.get_deal(deal_id):
        raise HTTPException(status_code=404, detail="deal not found")
    content_type = (request.headers.get("content-type") or "").lower()
    stage: Optional[str] = None
    if "application/json" in content_type:
        try:
            body = await request.json()
        except Exception:
            body = {}
        if isinstance(body, dict):
            stage = body.get("stage")
    elif "form" in content_type:
        form = await request.form()
        stage = form.get("stage")
    else:
        stage = request.query_params.get("stage")
    if stage not in DEAL_STAGES:
        raise HTTPException(status_code=400, detail="invalid stage")
    db.update_deal_stage(deal_id, stage)
    db.audit_log(
        actor="user",
        action="stage_change",
        deal_id=deal_id,
        sensitivity="public",
        details={"stage": stage},
    )
    return {"ok": True, "deal_id": deal_id, "stage": stage}


# --------------------------------------------------------------------------- #
# documents
# --------------------------------------------------------------------------- #
def _list_documents_for_deal(deal_id: int) -> List[Dict[str, Any]]:
    with db._lock, db._connect() as conn:
        rows = conn.execute(
            """
            SELECT filename, sensitivity, COUNT(*) AS chunks, MIN(chunk_idx) AS first_idx, MAX(chunk_idx) AS last_idx
            FROM doc_chunks WHERE deal_id = ?
            GROUP BY filename, sensitivity
            ORDER BY filename
            """,
            (deal_id,),
        ).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/documents/upload")
def upload_document(
    deal_id: int = Form(...),
    file: UploadFile = File(...),
    auto_run_dd: str = Form("false"),
    sensitivity: str = Form("confidential"),
) -> Dict[str, Any]:
    if not db.get_deal(deal_id):
        raise HTTPException(status_code=404, detail="deal not found")
    if sensitivity not in ("public", "confidential"):
        raise HTTPException(status_code=400, detail="sensitivity must be 'public' or 'confidential'")
    content = file.file.read(db.MAX_UPLOAD_BYTES + 1)
    if len(content) > db.MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="file too large (max 5MB)")
    if not content:
        raise HTTPException(status_code=400, detail="empty file")
    try:
        n_chunks = db.index_document(
            deal_id=deal_id,
            filename=file.filename or "upload",
            content_bytes=content,
            sensitivity=sensitivity,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    db.audit_log(
        actor="user",
        action="document_upload",
        deal_id=deal_id,
        sensitivity=sensitivity,
        details={"filename": file.filename, "chunks": n_chunks},
    )
    resp: Dict[str, Any] = {
        "ok": True,
        "deal_id": deal_id,
        "filename": file.filename,
        "chunks_indexed": n_chunks,
    }
    if auto_run_dd.lower() in ("1", "true", "yes", "on"):
        result = orchestrator.run_agent(agent_name="dd", deal_id=deal_id, trigger_type="document_upload")
        resp["auto_dd"] = result
    return resp


@app.get("/api/documents/search")
def search_documents_endpoint(q: str = Query(...), deal_id: Optional[int] = Query(None)) -> List[Dict[str, Any]]:
    return db.search_documents(query=q, deal_id=deal_id, top_k=5)


# --------------------------------------------------------------------------- #
# chat
# --------------------------------------------------------------------------- #
def _eur(value: Any) -> str:
    try:
        return f"€{round(float(value)):,}"
    except (TypeError, ValueError):
        return "n/a"


_DOC_WORDS = (
    "data room", "data-room", "dataroom", "document", "documents", "file", "files",
    "pdf", "contract", "contracts", "report", "concentration", "working capital",
    "add-back", "add back", "addback", "receivables", "inventory",
)
_PIPELINE_WORDS = (
    "pipeline", "deal", "deals", "portfolio", "status", "summar", "overview",
    "stage", "score", "sourced", "screened", "diligence", "ic", "passed",
)
_ALERT_WORDS = ("alert", "alerts", "ebitda", "budget", "variance", "kpi", "missed", "below")


def _clean_excerpt(text: str, limit: int = 300) -> str:
    """Turn a stored chunk into one tidy paragraph (no rule lines, no newlines)."""
    lines: List[str] = []
    for raw in (text or "").splitlines():
        line = " ".join(raw.split())
        if not line or set(line) <= {"=", "-", "_", "*", "#"}:
            continue
        lines.append(line)
    out = " ".join(lines)
    if len(out) > limit:
        out = out[: limit - 1].rsplit(" ", 1)[0] + "…"
    return out


def _compose_mock_chat_answer(
    message: str,
    deal: Optional[Dict[str, Any]],
    chunks: List[Dict[str, Any]],
    snapshot_lines: List[str],
    audit_lines: List[str],
) -> str:
    """Deterministic, grounded chat answer used only in MOCK_MODE.

    Leads with the most relevant source: the deal record when a deal is selected,
    the data-room excerpt for document questions, or the pipeline snapshot.
    """
    q = message.lower()
    parts: List[str] = []
    wants_docs = any(k in q for k in _DOC_WORDS)
    wants_pipeline = any(k in q for k in _PIPELINE_WORDS)
    wants_alerts = any(k in q for k in _ALERT_WORDS)
    wants_audit = "audit" in q

    def add_chunk_quotes() -> None:
        parts.append("From the data room:")
        for c in chunks[:2]:
            parts.append(f"• {_clean_excerpt(c['content'])} [{c['citation']}]")

    if deal:
        parts.append(
            f"{deal['company_name']} is in the {deal['stage']} stage with a score of "
            f"{deal['score']}/100."
        )
        if deal.get("thesis_fit"):
            parts.append(f"Thesis fit: {deal['thesis_fit']}")
        dd = deal.get("dd_findings") or {}
        if dd.get("overall_assessment"):
            parts.append(f"DD: {dd['overall_assessment']}")
        ic = deal.get("ic_memo") or {}
        red = deal.get("ic_redteam") or {}
        if ic.get("summary"):
            parts.append(
                f"IC view: {ic['summary']} Red-team recommendation: "
                f"{red.get('recommendation', 'n/a')}."
            )
        if chunks and (wants_docs or not wants_pipeline):
            add_chunk_quotes()
    else:
        if wants_alerts:
            alert_lines = []
            for k in db.get_portfolio_kpis():
                actual, budget = k.get("ebitda_actual"), k.get("ebitda_budget")
                if actual is not None and budget:
                    var = (actual - budget) / abs(budget) * 100
                    if var < -15:
                        alert_lines.append(
                            f"{k['company_name']} missed EBITDA budget in {k['month']}: "
                            f"{_eur(actual)} actual vs {_eur(budget)} budget ({var:.1f}%)."
                        )
            if alert_lines:
                parts.extend(alert_lines)
                parts.append(
                    "A follow-up email and a CRM update are queued in the Approval inbox "
                    "for a human to approve."
                )
        if not parts and chunks and not wants_audit and (wants_docs or not wants_pipeline):
            add_chunk_quotes()
        if not parts and snapshot_lines and not wants_audit:
            parts.append("Pipeline snapshot:")
            parts.extend(f"• {line}" for line in snapshot_lines[:8])

    if wants_audit and audit_lines:
        parts.append("Latest audit events:")
        parts.extend(f"• {line}" for line in audit_lines[:5])
    if not parts:
        parts.append("No matching deals or data-room documents were found for this question.")
    parts.append("(Mock mode — composed from local data, no external LLM call.)")
    return "\n\n".join(parts)


@app.post("/api/chat")
def chat(payload: Dict[str, Any]) -> Dict[str, Any]:
    message = str(payload.get("message") or "").strip()
    raw_deal_id = payload.get("deal_id")
    if not message:
        raise HTTPException(status_code=400, detail="message required")
    if len(message) > MAX_CHAT_CHARS:
        raise HTTPException(status_code=400, detail=f"message too long (max {MAX_CHAT_CHARS} characters)")
    deal_id: Optional[int] = None
    if raw_deal_id not in (None, ""):
        try:
            deal_id = int(raw_deal_id)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="deal_id must be an integer")

    deal: Optional[Dict[str, Any]] = None
    if deal_id is not None:
        deal = db.get_deal(deal_id)
        if not deal:
            raise HTTPException(status_code=404, detail="deal not found")

    # Ground in the document store (all deals when no deal is selected).
    # Full chunk text is included; chunks are 800 chars max by construction.
    chunks = db.search_documents(query=message, deal_id=deal_id, top_k=4)
    citations = [c["citation"] for c in chunks]
    context = "\n\n".join(f"[{c['citation']}] {c['content']}" for c in chunks)

    # Hard privacy rule: chats that carry internal data are confidential.
    # Selecting a deal makes it confidential, and in "All deals" mode any
    # retrieved confidential chunk (or the portfolio snapshot itself) does too.
    snapshot_lines: List[str] = []
    deal_context = ""
    if deal:
        deal_context = (
            f"Deal {deal_id} ('{deal.get('company_name')}'): stage={deal.get('stage')}, "
            f"score={deal.get('score')}, sector={deal.get('sector')}, region={deal.get('region')}, "
            f"thesis={deal.get('thesis_fit')}. "
            f"DD findings: {json.dumps(deal.get('dd_findings') or {}, ensure_ascii=False)}. "
            f"IC memo: {json.dumps(deal.get('ic_memo') or {}, ensure_ascii=False)}. "
            f"Red-team: {json.dumps(deal.get('ic_redteam') or {}, ensure_ascii=False)}."
        )
    else:
        for d in db.get_deals():
            snapshot_lines.append(
                f"#{d['id']} {d['company_name']} — {d['stage']}, {d['score']}/100 · "
                f"{d.get('thesis_fit') or 'n/a'}"
            )
        deal_context = "PORTFOLIO SNAPSHOT:\n" + "\n".join(snapshot_lines)

    audit_rows = db.get_audit_logs(limit=5, deal_id=deal_id)
    audit_lines = [
        f"{a['ts']} · {a['actor']} · {a['action']}"
        + (f" · tier={a['model_tier']}" if a.get("model_tier") else "")
        for a in audit_rows
    ]
    audit_context = "\n".join(audit_lines)

    has_confidential_chunk = any(c.get("sensitivity") == "confidential" for c in chunks)
    has_internal_context = bool(deal_id is not None or snapshot_lines or chunks)
    classification = (
        "confidential"
        if (has_confidential_chunk or has_internal_context)
        else "public"
    )

    prompt = (
        f"You are a PE deal assistant. Answer the user's question using ONLY the "
        f"provided context. Cite sources inline as [filename#chunk_idx]. "
        f"Be concise and professional.\n\n"
        f"DEAL CONTEXT:\n{deal_context}\n\n"
        f"RECENT AUDIT LOG:\n{audit_context or 'none'}\n\n"
        f"DOCUMENT CONTEXT:\n{context or 'none'}\n\n"
        f"QUESTION:\n{message}"
    )
    mock_hint = _compose_mock_chat_answer(message, deal, chunks, snapshot_lines, audit_lines)
    try:
        llm = route_llm(
            prompt=prompt,
            data_classification=classification,
            task_complexity="moderate",
            agent_name="chat",
            deal_id=deal_id,
            mock_hint=mock_hint,
        )
    except Exception as exc:
        # A model failure is reported as an error (502), never as a synthetic answer.
        db.audit_log(
            actor="chat",
            action="chat_error",
            deal_id=deal_id,
            sensitivity=classification,
            details={"message": message[:200], "error": str(exc)[:300]},
        )
        raise HTTPException(status_code=502, detail=f"Model call failed: {exc}")

    db.audit_log(
        actor="chat",
        action="chat",
        deal_id=deal_id,
        sensitivity=classification,
        model_tier=llm["tier"],
        details={"message": message[:200], "citations": citations},
    )

    tier_label = {
        "cheap": "cheap (public)",
        "eu": "eu (EU)",
        "frontier": "frontier (EU-approved)",
    }.get(llm["tier"], llm["tier"])
    privacy = "PUBLIC" if classification == "public" else "CONFIDENTIAL -> EU"

    return {
        "answer": llm["answer"],
        "citations": citations,
        "tier": llm["tier"],
        "model": llm["model"],
        "tier_label": tier_label,
        "privacy": privacy,
        "policy_fallback": llm.get("policy_fallback"),
        "mock_mode": llm.get("mock_mode"),
        "deal_id": deal_id,
    }


# --------------------------------------------------------------------------- #
# approvals
# --------------------------------------------------------------------------- #
@app.get("/api/approvals")
def list_approvals(status: Optional[str] = Query(None)) -> List[Dict[str, Any]]:
    if status is not None and status not in ("pending", "approved", "rejected"):
        raise HTTPException(status_code=400, detail="invalid status filter")
    return db.get_approvals(status=status)


@app.post("/api/approvals/{approval_id}/decision")
def decide_approval(approval_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
    decision = payload.get("decision")
    if decision not in ("approve", "reject"):
        raise HTTPException(status_code=400, detail="decision must be 'approve' or 'reject'")
    actor = str(payload.get("actor") or "user")

    row = db.decide_approval(approval_id, decision, actor=actor)
    if not row:
        raise HTTPException(status_code=404, detail="approval not found or already decided")

    result_text = None
    if decision == "approve":
        # The ONLY place where a side-effect tool is executed.
        result_text = tools.execute_approved_action(dict(row))
        # Persist the outcome so the inbox can show it after a refresh.
        db.set_approval_result(approval_id, result_text)

    db.audit_log(
        actor=actor,
        action=f"approval_{decision}",
        deal_id=row["deal_id"],
        sensitivity=row["sensitivity"],
        details={"approval_id": approval_id, "action_type": row["action_type"], "result": result_text},
    )
    return {
        "ok": True,
        "approval_id": approval_id,
        "decision": decision,
        "result_text": result_text,
    }


# --------------------------------------------------------------------------- #
# orchestrator
# --------------------------------------------------------------------------- #
@app.post("/api/orchestrator/run")
def orchestrator_run(payload: Dict[str, Any]) -> Dict[str, Any]:
    agent_name = payload.get("agent_name")
    deal_id = payload.get("deal_id")
    trigger_type = str(payload.get("trigger_type") or "manual")
    idempotency_key = payload.get("idempotency_key")
    if not agent_name:
        raise HTTPException(status_code=400, detail="agent_name required")
    try:
        return orchestrator.run_agent(
            agent_name=agent_name,
            deal_id=deal_id,
            trigger_type=trigger_type,
            idempotency_key=idempotency_key,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/orchestrator/runs")
def orchestrator_runs(limit: int = Query(100, ge=1, le=500)) -> List[Dict[str, Any]]:
    return orchestrator.get_runs(limit=limit)


@app.post("/api/orchestrator/runs/{run_id}/retry")
def retry_run(run_id: int) -> Dict[str, Any]:
    match = db.get_run(run_id)
    if not match:
        raise HTTPException(status_code=404, detail="run not found")
    if match["status"] != "failed_permanent":
        raise HTTPException(status_code=400, detail="only failed_permanent runs can be retried")
    try:
        return orchestrator.run_agent(
            agent_name=match["agent_name"],
            deal_id=match["deal_id"],
            trigger_type="retry",
            idempotency_key=f"retry:{run_id}:{uuid.uuid4().hex[:8]}",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# --------------------------------------------------------------------------- #
# ops & audit
# --------------------------------------------------------------------------- #
@app.get("/api/ops/kpis")
def ops_kpis(deal_id: Optional[int] = Query(None)) -> List[Dict[str, Any]]:
    return db.get_portfolio_kpis(deal_id=deal_id)


@app.get("/api/ops/scheduled-jobs")
def scheduled_jobs() -> List[Dict[str, Any]]:
    return db.get_scheduled_jobs()


@app.post("/api/ops/scheduled-jobs/{job_id}/toggle")
def toggle_job(job_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
    job = next((j for j in db.get_scheduled_jobs() if j["id"] == job_id), None)
    if not job:
        raise HTTPException(status_code=404, detail="job not found")
    enabled = bool(payload.get("enabled", False))
    db.update_scheduled_job(job_id, enabled)
    if enabled:
        orchestrator.start_scheduler()
    return {"ok": True, "job_id": job_id, "enabled": enabled}


@app.post("/api/ops/scheduled-jobs/{job_id}/run-now")
def run_job_now(job_id: int) -> Dict[str, Any]:
    jobs = db.get_scheduled_jobs()
    match = next((j for j in jobs if j["id"] == job_id), None)
    if not match:
        raise HTTPException(status_code=404, detail="job not found")
    result = orchestrator.run_agent(
        agent_name=match["agent_name"],
        deal_id=None,
        trigger_type="manual",
        idempotency_key=f"run-now:{job_id}:{uuid.uuid4().hex[:8]}",
    )
    db.touch_scheduled_job(job_id)
    return result


# Append-only: the only audit-logs route is this read-only GET.
# There is deliberately no PUT / PATCH / DELETE for audit_logs.
@app.get("/api/audit-logs")
def audit_logs(
    limit: int = Query(200, ge=1, le=1000),
    deal_id: Optional[int] = Query(None),
) -> List[Dict[str, Any]]:
    return db.get_audit_logs(limit=limit, deal_id=deal_id)


@app.get("/api/stats")
def stats() -> Dict[str, Any]:
    return db.dashboard_stats()


# =========================================================================== #
# PUBLIC PRAES M&A SCREENING API (no workspace login required)
# =========================================================================== #
PUBLIC_MEDIA_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PUBLIC_MEDIA_PDF = "application/pdf"
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_RADAR_SECTORS_MAX = 8


def _client_ip(request: Request) -> str:
    if config.trust_proxy_headers():
        forwarded = request.headers.get("x-forwarded-for") or ""
        if forwarded.strip():
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _rate_limit(request: Request, action: str) -> None:
    """Daily per-IP limit using a salted hash (raw IPs are never stored)."""
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    salt = config.env("IP_HASH_SALT", "") or "kmo-overname-radar-ip-salt-v1"
    ip_hash = hashlib.sha256(f"{day}:{action}:{_client_ip(request)}:{salt}".encode("utf-8")).hexdigest()[:32]
    limits = {
        "preview": config.preview_rate_limit(),
        "report": config.report_rate_limit(),
        "radar": config.radar_rate_limit(),
    }
    limit = limits.get(action, config.preview_rate_limit())
    allowed, count = db.increment_rate_limit(ip_hash, day, limit)
    if not allowed:
        db.audit_log(
            actor="rate_limit", action=f"{action}_rate_limited", sensitivity="public",
            details={"day": day, "count": count, "limit": limit},
        )
        raise HTTPException(
            status_code=429,
            detail="Daily limit reached for this address. Please try again tomorrow. / Daglimiet bereikt; probeer het morgen opnieuw.",
            headers={"Retry-After": "3600"},
        )


def _public_data_http_error(exc: Exception, context: str) -> HTTPException:
    """Log provider failures to audit_logs and return a clear HTTP status."""
    db.audit_log(
        actor="public_api", action="public_data_error", sensitivity="public",
        details={"context": context, "error_type": type(exc).__name__, "error": str(exc)[:300]},
    )
    if isinstance(exc, kbo_adapter.KboValidationError):
        return HTTPException(status_code=400, detail=str(exc))
    if isinstance(exc, kbo_adapter.CompanyNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, kbo_adapter.ProviderConfigError):
        return HTTPException(status_code=503, detail=f"Public company data is not configured: {exc}")
    if isinstance(exc, kbo_adapter.ProviderError):
        return HTTPException(status_code=502, detail=f"The public data provider failed: {exc}")
    if isinstance(exc, billing.BillingConfigError):
        return HTTPException(status_code=503, detail=str(exc))
    if isinstance(exc, billing.BillingError):
        return HTTPException(status_code=502, detail=str(exc))
    return HTTPException(status_code=500, detail="Unexpected error")


def _opt_float(value: Any, name: str) -> Optional[float]:
    if value in (None, ""):
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail=f"{name} must be a number")
    if num < 0 or num != num or num > 1e12:
        raise HTTPException(status_code=400, detail=f"{name} must be a non-negative number")
    return num


def _opt_int(value: Any, name: str) -> Optional[int]:
    if value in (None, ""):
        return None
    try:
        num = int(float(value))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail=f"{name} must be an integer")
    if num < 0 or num > 500:
        raise HTTPException(status_code=400, detail=f"{name} must be between 0 and 500")
    return num


def _short_doc(summary: Dict[str, Any], lang: str) -> str:
    text = (DISCLAIMER_NL if lang == "nl" else DISCLAIMER_EN)
    return text


DISCLAIMER_EN = (
    "Analytical briefing derived solely from public Belgian corporate filings (KBO/BCE, NBB). "
    "Not legal, tax, financial or investment advice. Figures are historical; verify in due diligence."
)
DISCLAIMER_NL = (
    "Analytische briefing op basis van uitsluitend openbare Belgische ondernemings- en jaarrekeninggegevens "
    "(KBO/BCE, NBB). Geen juridisch, fiscaal, financieel of beleggingsadvies. Cijfers zijn historisch; "
    "verifieer in due diligence."
)


@app.get("/api/public/config")
def public_config() -> Dict[str, Any]:
    """Public, secret-free storefront configuration."""
    mock_allowed = config.public_mock_allowed()
    return {
        "app_env": config.env("APP_ENV", "development"),
        "mock_mode": config.mock_mode(),
        "public_data_mode": config.public_data_mode(),
        "mock_public_data": mock_allowed,
        "data_provider": "mock" if mock_allowed else config.env("KBO_PROVIDER", "api_bce").strip().lower(),
        "checkout_mode": "free",
        "free_mode": True,
        "stripe_enabled": False,
        "pricing": {
            "report_eur": 0,
            "radar_weekly_eur": 0,
            "radar_custom_eur": 0,
            "currency": config.CURRENCY,
            "vat_note": "",
        },
        "presets": config.SECTOR_PRESETS,
        "regions": config.REGIONS,
        "sample_companies": kbo_adapter.sample_companies() if mock_allowed else [],
        "pro_kit_url": config.pro_kit_url(),
        "legal": config.legal_info(),
        "verdict_labels": config.VERDICT_LABELS,
        "disclaimer": {"nl": DISCLAIMER_NL, "en": DISCLAIMER_EN},
    }


@app.post("/api/public/preview")
def public_preview(payload: Dict[str, Any], request: Request, response: Response) -> Dict[str, Any]:
    """Free instant preview: basics + latest headline figures + score band + 1 red flag.

    Never returns the IC memo, red-team critique, full score breakdown, older years,
    diligence questions or more than one red flag.
    """
    response.headers["Cache-Control"] = "no-store"
    lang = "en" if str(payload.get("lang") or "").lower() == "en" else "nl"
    try:
        ent = kbo_adapter.normalize_enterprise_number(payload.get("enterprise_number"))
    except kbo_adapter.KboValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    _rate_limit(request, "preview")

    try:
        company = kbo_adapter.fetch_company(ent)
    except Exception as exc:
        raise _public_data_http_error(exc, "preview")

    metrics = scoring.compute_metrics(company)
    latest = metrics.get("latest") or {}
    raw_flags = scoring.generate_red_flags(company, metrics)
    flags = scoring.localize_red_flags(raw_flags, lang)
    score = scoring.acquisition_score(company, metrics, raw_flags)
    visible = flags[0] if flags else None

    db.audit_log(
        actor="public_preview", action="preview_shown", sensitivity="public",
        details={"enterprise_number": ent, "data_source": company.get("data_source"), "lang": lang},
    )

    headline = {
        "year": latest.get("year"),
        "turnover_eur": latest.get("turnover_eur"),
        "net_income_eur": latest.get("net_income_eur"),
        "equity_eur": latest.get("equity_eur"),
        "net_margin_pct": latest.get("net_margin_pct"),
        "employees_fte": latest.get("employees_fte"),
        "filing_date": latest.get("filing_date"),
        "filing_model": latest.get("filing_model"),
    }
    locked_sections = [
        "remaining_red_flags",
        "score_breakdown",
        "financial_history",
        "ic_one_pager",
        "red_team_critique",
        "diligence_checklist",
        "excel_export",
        "pdf_export",
    ]
    return {
        "lang": lang,
        "mock_mode": company.get("data_source") == "mock" or config.mock_mode(),
        "data_source": company.get("data_source"),
        "company": {
            "enterprise_number": company.get("enterprise_number"),
            "formatted_number": company.get("formatted_number"),
            "name": company.get("name"),
            "legal_form": company.get("legal_form"),
            "status": company.get("status"),
            "start_date": company.get("start_date"),
            "years_active": company.get("years_active"),
            "municipality": company.get("municipality"),
            "region": company.get("region"),
            "nace_codes": company.get("nace_codes"),
            "website": company.get("website"),
            "company_size_category": company.get("company_size_category"),
            "fetched_at": company.get("fetched_at"),
        },
        "headline": headline,
        "score": {"total": score["total"], "band": score["band"]},
        "visible_red_flag": visible,
        "locked_red_flag_count": max(0, len(flags) - 1),
        "locked_sections": locked_sections,
        "pricing": {"report_eur": config.PRICING_EUR["report_eur"], "currency": config.CURRENCY},
        "disclaimer": DISCLAIMER_NL if lang == "nl" else DISCLAIMER_EN,
    }


@app.post("/api/public/checkout/report")
def public_checkout_report(payload: Dict[str, Any]) -> Dict[str, Any]:
    try:
        return billing.create_report_checkout(payload or {})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise _public_data_http_error(exc, "checkout_report")


@app.post("/api/public/checkout/radar")
def public_checkout_radar(payload: Dict[str, Any]) -> Dict[str, Any]:
    try:
        return billing.create_radar_checkout(payload or {})
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise _public_data_http_error(exc, "checkout_radar")


@app.post("/api/public/mock-pay/{order_id}")
def public_mock_pay(order_id: str) -> Dict[str, Any]:
    try:
        return billing.mock_pay_report(order_id)
    except billing.CheckoutForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except billing.OrderStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except billing.BillingError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/public/mock-pay/radar/{subscription_id}")
def public_mock_pay_radar(subscription_id: int) -> Dict[str, Any]:
    try:
        return billing.mock_pay_radar(subscription_id)
    except billing.CheckoutForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except billing.OrderStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except billing.BillingError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/public/report")
def public_create_report(payload: Dict[str, Any], request: Request, response: Response) -> Dict[str, Any]:
    """Free full IC dossier: generate immediately, no payment and no email required."""
    response.headers["Cache-Control"] = "no-store"
    _rate_limit(request, "report")
    try:
        return billing.create_free_report(payload or {})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except HTTPException:
        raise
    except Exception as exc:
        raise _public_data_http_error(exc, "free_report")


@app.post("/api/public/radar")
def public_create_radar(payload: Dict[str, Any], request: Request, response: Response) -> Dict[str, Any]:
    """Free weekly sector screening: activate immediately and run the first scan."""
    response.headers["Cache-Control"] = "no-store"
    _rate_limit(request, "radar")
    try:
        return billing.create_free_radar(payload or {})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except HTTPException:
        raise
    except Exception as exc:
        raise _public_data_http_error(exc, "free_radar")


@app.get("/api/public/radar/{token}")
def public_get_radar(token: str, response: Response) -> Dict[str, Any]:
    """Return the latest screening results for a radar permalink token."""
    response.headers["Cache-Control"] = "no-store"
    if len(token) < 12:
        raise HTTPException(status_code=404, detail="screening not found")
    sub = db.get_radar_subscription_by_token(token)
    if not sub:
        raise HTTPException(status_code=404, detail="screening not found")
    meta = sub.get("last_meta") or {}
    lang = "en" if sub.get("lang") == "en" else "nl"
    codes = sub.get("sector_nace_codes") or []
    labels = []
    for raw in codes:
        c = str(raw or "").strip().lower()
        preset = config.SECTOR_PRESETS_BY_ID.get(c)
        if preset:
            labels.append(preset["label_nl" if lang == "nl" else "label_en"])
        elif c:
            labels.append(f"NACE {c}")
    return {
        "status": sub.get("status"),
        "lang": lang,
        "company_name": sub.get("company_name"),
        "region": sub.get("region") or "all",
        "sector_nace_codes": codes,
        "sector_labels": labels,
        "min_equity_eur": sub.get("min_equity_eur"),
        "min_net_income_eur": sub.get("min_net_income_eur"),
        "min_years_active": sub.get("min_years_active"),
        "matches": sub.get("last_matches") or [],
        "meta": meta,
        "last_run_at": sub.get("last_run_at"),
        "next_run_at": sub.get("next_run_at"),
        "created_at": sub.get("created_at"),
        "export_url": f"/api/public/radar/exports/{token}" if sub.get("last_export_path") else None,
    }


def _verify_cron(request: Request) -> None:
    secret = config.env("CRON_SECRET", "").strip()
    if secret:
        auth = request.headers.get("authorization", "")
        if not hmac.compare_digest(auth, f"Bearer {secret}"):
            raise HTTPException(status_code=401, detail="invalid cron secret")
        return
    if config.is_production():
        ua = request.headers.get("user-agent", "").lower()
        if request.headers.get("x-vercel-cron") != "1" and not ua.startswith("vercel-cron"):
            raise HTTPException(status_code=403, detail="cron only")


@app.get("/api/cron/radar")
def cron_radar(request: Request, response: Response) -> Dict[str, Any]:
    """Scheduled weekly radar refresh (Vercel cron, or manual with CRON_SECRET)."""
    response.headers["Cache-Control"] = "no-store"
    _verify_cron(request)
    import radar

    results = radar.run_due_subscriptions()
    summary = [
        {k: r.get(k) for k in ("subscription_id", "new_matches", "candidates_scanned", "errors", "email_status", "error") if r.get(k) is not None}
        for r in results
    ]
    return {"ok": True, "processed": len(summary), "results": summary}


@app.get("/api/public/reports/{access_token}")
def public_get_report(access_token: str, response: Response) -> Dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    if len(access_token) < 16:
        raise HTTPException(status_code=404, detail="report not found")
    order = db.get_report_order_by_token(access_token)
    if not order:
        raise HTTPException(status_code=404, detail="report not found")
    snap = order.get("company_snapshot") or {}
    status = order.get("status")
    base = {
        "status": status,
        "lang": order.get("lang", "nl"),
        "company_name": snap.get("name"),
        "formatted_number": snap.get("formatted_number"),
        "enterprise_number": order.get("enterprise_number"),
    }
    if status == "ready":
        report = order.get("report") or {}
        base.update({
            "report": report,
            "generated_at": report.get("generated_at") or order.get("completed_at"),
            "mock_mode": bool(report.get("mock_mode")),
            "data_source": report.get("data_source"),
            "downloads": {
                "pdf": f"/api/public/reports/{access_token}/pdf",
                "xlsx": f"/api/public/reports/{access_token}/xlsx",
            },
        })
    elif status == "failed":
        base["message"] = (
            "Het rapport kon niet worden opgesteld. Neem contact op met support met je ordernummer."
            if order.get("lang") != "en" else
            "The report could not be generated. Contact support with your order id."
        )
    return base


def _download_report_file(access_token: str, kind: str) -> FileResponse:
    if len(access_token) < 16:
        raise HTTPException(status_code=404, detail="report not found")
    order = db.get_report_order_by_token(access_token)
    if not order:
        raise HTTPException(status_code=404, detail="report not found")
    if order.get("status") != "ready":
        raise HTTPException(status_code=409, detail="Report is not ready yet.")
    rel = order.get("pdf_path") if kind == "pdf" else order.get("xlsx_path")
    path = reports_resolve(rel)
    if not path:
        raise HTTPException(status_code=404, detail="file not available")
    snap = order.get("company_snapshot") or {}
    safe_name = re.sub(r"[^A-Za-z0-9]+", "_", str(snap.get("name") or order.get("enterprise_number") or "rapport")).strip("_")[:60] or "rapport"
    filename = f"Praes_{safe_name}.{'pdf' if kind == 'pdf' else 'xlsx'}"
    media = PUBLIC_MEDIA_PDF if kind == "pdf" else PUBLIC_MEDIA_XLSX
    return FileResponse(path, media_type=media, filename=filename, headers={"Cache-Control": "no-store"})


def reports_resolve(rel_path: Optional[str]) -> Optional[str]:
    import reports as _reports

    return _reports.resolve_report_file(rel_path)


@app.get("/api/public/reports/{access_token}/pdf")
def public_report_pdf(access_token: str) -> FileResponse:
    return _download_report_file(access_token, "pdf")


@app.get("/api/public/reports/{access_token}/xlsx")
def public_report_xlsx(access_token: str) -> FileResponse:
    return _download_report_file(access_token, "xlsx")


@app.get("/api/public/radar/exports/{token}")
def public_radar_export(token: str) -> FileResponse:
    if len(token) < 12:
        raise HTTPException(status_code=404, detail="export not found")
    sub = db.get_radar_subscription_by_token(token)
    if not sub or not sub.get("last_export_path"):
        raise HTTPException(status_code=404, detail="export not found")
    path = reports_resolve(sub.get("last_export_path"))
    if not path:
        raise HTTPException(status_code=404, detail="export not found")
    return FileResponse(
        path, media_type=PUBLIC_MEDIA_XLSX, filename="Praes_weekly_radar.xlsx",
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/public/inquiries/custom-radar")
def public_custom_radar_inquiry(payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
    payload = payload or {}
    lang = "en" if str(payload.get("lang") or "").lower() == "en" else "nl"
    name = str(payload.get("name") or "").strip()
    firm = str(payload.get("firm") or "").strip()
    email = str(payload.get("email") or "").strip()
    criteria = str(payload.get("criteria_text") or "").strip()
    if len(name) < 2 or len(name) > 120:
        raise HTTPException(status_code=400, detail="name must be between 2 and 120 characters")
    if len(firm) > 160:
        raise HTTPException(status_code=400, detail="firm is too long")
    if not email or len(email) > 254 or not _EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="A valid email address is required.")
    if len(criteria) < 10 or len(criteria) > 2000:
        raise HTTPException(status_code=400, detail="criteria_text must be between 10 and 2000 characters")
    _rate_limit(request, "custom_inquiry")

    inq_id = db.create_custom_inquiry({"name": name, "firm": firm or None, "email": email, "criteria_text": criteria, "lang": lang})
    inq = {"id": inq_id, "name": name, "firm": firm or None, "email": email, "criteria_text": criteria, "lang": lang}
    db.audit_log(actor="public_inquiry", action="custom_radar_inquiry", sensitivity="public", details={"inquiry_id": inq_id, "lang": lang})
    for msg in mailer.custom_inquiry_emails(inq):
        try:
            mailer.send_email(msg["to"], msg["subject"], msg["html"], msg["text"], kind=msg["kind"])
        except Exception as exc:
            db.audit_log(actor="public_inquiry", action="email_error", sensitivity="public", details={"inquiry_id": inq_id, "kind": msg["kind"], "error": str(exc)[:300]})
    message = (
        "Bedankt. We nemen binnen één werkdag contact op om je maatwerk-radar af te stemmen."
        if lang == "nl" else
        "Thank you. We will contact you within one business day to align on your custom radar."
    )
    return {"ok": True, "inquiry_id": inq_id, "message": message, "mock_mode": config.mock_mode()}


@app.post("/api/public/billing-portal")
def public_billing_portal(payload: Dict[str, Any], request: Request) -> Dict[str, Any]:
    payload = payload or {}
    _rate_limit(request, "billing_portal")
    try:
        return billing.request_billing_portal(str(payload.get("email") or ""), str(payload.get("lang") or "nl"))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/public/webhooks/stripe")
async def public_stripe_webhook(request: Request) -> JSONResponse:
    """Verify the Stripe-Signature on the raw body and process the event once."""
    raw = await request.body()
    signature = request.headers.get("stripe-signature")
    try:
        event = billing.verify_and_parse_webhook(raw, signature)
    except billing.WebhookSignatureError as exc:
        db.audit_log(actor="webhook", action="webhook_rejected", sensitivity="public", details={"error": str(exc)[:200]})
        raise HTTPException(status_code=400, detail=str(exc))
    except billing.BillingConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    try:
        result = billing.handle_stripe_event(event)
    except Exception as exc:
        db.audit_log(actor="webhook", action="webhook_error", sensitivity="public", details={"event_id": event.get("id"), "error": str(exc)[:300]})
        raise HTTPException(status_code=500, detail="Webhook processing failed; Stripe will retry.")
    return JSONResponse(result, status_code=200)


# =========================================================================== #
# SPA SERVING + API 404 (bundled frontend/dist, built by `npm run build`)
# Order matters: API routes above always win; public pages /, /report/*,
# /radar, /legal/*, /workspace all receive index.html.
# =========================================================================== #
@app.api_route(
    "/api/{rest:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    include_in_schema=False,
)
def api_not_found(rest: str) -> None:
    raise HTTPException(status_code=404, detail="not found")


if os.path.isfile(os.path.join(_FRONTEND_DIST, "index.html")):
    _DIST_REAL = os.path.realpath(_FRONTEND_DIST)
    _INDEX_FILE = os.path.join(_DIST_REAL, "index.html")

    @app.api_route("/{full_path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def spa_fallback(full_path: str) -> FileResponse:
        if full_path:
            candidate = os.path.realpath(os.path.join(_DIST_REAL, full_path))
            if candidate.startswith(_DIST_REAL + os.sep) and os.path.isfile(candidate):
                return FileResponse(candidate)
        # Client-side routes (/report/:token, /legal/terms, /workspace, ...) → app shell
        return FileResponse(_INDEX_FILE, media_type="text/html", headers={"Cache-Control": "no-cache"})
else:

    @app.get("/", include_in_schema=False)
    def ui_not_built() -> Response:
        return Response(
            "<!doctype html><meta charset='utf-8'><title>Praes</title>"
            "<body style='font-family:\"Helvetica Neue\",Helvetica,Arial,sans-serif;background:#f2f0ea;color:#141618;padding:48px;line-height:1.6'>"
            "<h1 style='font-weight:700;letter-spacing:-0.04em'>Praes</h1>"
            "<p style='color:#8a1c24;font-size:11px;font-weight:600;letter-spacing:.14em;text-transform:uppercase;margin:0 0 14px'>M&amp;A-screening</p>"
            "<p>The web interface has not been built yet.</p>"
            "<p>Run <code>./start.sh</code> (macOS/Linux) or <code>start.bat</code> (Windows), "
            "or run <code>cd frontend &amp;&amp; npm install &amp;&amp; npm run build</code> and reload.</p>"
            "<p>API docs: <a style='color:#8a1c24' href='/docs'>/docs</a></p></body>",
            media_type="text/html",
        )
