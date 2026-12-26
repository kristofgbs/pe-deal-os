"""Backend API — FastAPI. CORS + all REST endpoints for the PE Deal OS."""

from __future__ import annotations

import hashlib
import hmac
import io
import json
import os
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

import db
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
    orchestrator.start_scheduler()
    try:
        yield
    finally:
        orchestrator.stop_scheduler()


app = FastAPI(title="PE Deal OS — One System, Six Layers", version="1.1.0", lifespan=lifespan)


# --------------------------------------------------------------------------- #
# auth (optional single-user access code) + CORS
# --------------------------------------------------------------------------- #
def _app_password() -> str:
    """Access code from the environment. Empty = no login (localhost demo only)."""
    return os.environ.get("APP_PASSWORD", "")


def _session_token(password: str) -> str:
    return hmac.new(password.encode("utf-8"), b"pe-deal-os-session-v1", hashlib.sha256).hexdigest()


def _is_authenticated(request: Request) -> bool:
    password = _app_password()
    if not password:
        return True
    cookie = request.cookies.get(SESSION_COOKIE) or ""
    return hmac.compare_digest(cookie, _session_token(password))


# When APP_PASSWORD is set, every API route (except the auth endpoints) and the
# docs require the signed session cookie. /health stays public.
@app.middleware("http")
async def require_login(request: Request, call_next):
    if _app_password():
        path = request.url.path
        is_protected = path.startswith("/api/") or path in ("/docs", "/redoc", "/openapi.json")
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
    return {"stats": stats, "pipeline": pipeline}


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


# --------------------------------------------------------------------------- #
# bundled frontend (frontend/dist, built by `npm run build`)
# Served by the same process, so running the app needs one server and no CORS.
# Declared last: API routes above always win.
# --------------------------------------------------------------------------- #
if os.path.isfile(os.path.join(_FRONTEND_DIST, "index.html")):

    @app.api_route(
        "/api/{rest:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        include_in_schema=False,
    )
    def api_not_found(rest: str) -> None:
        # Unknown API paths stay API errors (404), never swallowed by the static UI.
        raise HTTPException(status_code=404, detail="not found")

    app.mount("/", StaticFiles(directory=_FRONTEND_DIST, html=True), name="ui")
else:

    @app.get("/", include_in_schema=False)
    def ui_not_built() -> Response:
        return Response(
            "<!doctype html><meta charset='utf-8'><title>PE Deal OS</title>"
            "<body style='font-family:Georgia,serif;background:#0a1b2a;color:#f4efe4;padding:48px;line-height:1.6'>"
            "<h1 style='font-weight:400'>PE Deal OS</h1>"
            "<p>The web interface has not been built yet.</p>"
            "<p>Run <code>./start.sh</code> (macOS/Linux) or <code>start.bat</code> (Windows), "
            "or run <code>cd frontend &amp;&amp; npm install &amp;&amp; npm run build</code> and reload.</p>"
            "<p>API docs: <a style='color:#c9a868' href='/docs'>/docs</a></p></body>",
            media_type="text/html",
        )
