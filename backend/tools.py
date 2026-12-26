"""Layer 4 — Tools (Belgian PE mock implementations + HTTP stubs for live mode).

Side-effect tools (send_mail, upload_drive, sync_crm_status, post_accounting)
NEVER execute directly when called by an agent. They create a pending row in
approval_actions (deduplicated via idempotency_key). Only
POST /api/approvals/{id}/decision with decision="approve" executes them.
"""

from __future__ import annotations

import os
import re
import uuid
from typing import Any, Dict, List, Optional

from db import (
    create_approval_action,
    audit_log,
)

MOCK_MODE = os.environ.get("MOCK_MODE", "true").lower() in ("1", "true", "yes", "on")

# SSRF-protected host patterns for web_browse
_BLOCKED_HOST_PATTERNS = [
    r"^localhost$",
    r"^localhost\.$",
    r"^127\.",
    r"^0\.0\.0\.0$",
    r"^10\.",
    r"^192\.168\.",
    r"^169\.254\.",
    r"^172\.(1[6-9]|2[0-9]|3[0-1])\.",
    r"^\[?::1\]?$",
    r"^\[?fc[0-9a-f]{2}:",
    r"^\[?fd[0-9a-f]{2}:",
]


def _blocked_host(host: str) -> bool:
    host = (host or "").strip().lower()
    return any(re.search(p, host) for p in _BLOCKED_HOST_PATTERNS)


# =========================================================================== #
# Registers (Belgian)
# =========================================================================== #
def kbo_search(query: str) -> Dict[str, Any]:
    """KBO / Crossroads Bank for Enterprises lookup (mock)."""
    if MOCK_MODE:
        return {
            "source": "kbo (mock)",
            "query": query,
            "results": [
                {
                    "kbo_number": "0876.543.210",
                    "name": "Flanders HVAC Group NV",
                    "status": "actief",
                    "region": "Vlaanderen",
                    "nace_code": "43220",
                }
            ],
            "mock": True,
        }
    # live stub: real HTTP adapter would go here
    return {"source": "kbo", "query": query, "results": [], "mock": False}


def nbb_financials(kbo_number: str) -> Dict[str, Any]:
    """NBB / National Bank of Belgium annual accounts (mock)."""
    if MOCK_MODE:
        return {
            "source": "nbb (mock)",
            "kbo_number": kbo_number,
            "revenue_eur": 12_450_000,
            "ebitda_eur": 1_850_000,
            "net_income_eur": 980_000,
            "debt_eur": 4_200_000,
            "year": 2025,
            "mock": True,
        }
    return {"source": "nbb", "kbo_number": kbo_number, "mock": False}


def gazette_events(kbo_number: str) -> Dict[str, Any]:
    """Belgian Gazette (Moniteur Belge) events (mock)."""
    if MOCK_MODE:
        return {
            "source": "gazette (mock)",
            "kbo_number": kbo_number,
            "events": [
                {"date": "2025-03-10", "type": "Articles of association amended", "note": "new statutory manager appointed"},
                {"date": "2024-11-02", "type": "Financial year-end", "note": "annual accounts filed"},
            ],
            "mock": True,
        }
    return {"source": "gazette", "kbo_number": kbo_number, "events": [], "mock": False}


# =========================================================================== #
# Web research (with SSRF protection)
# =========================================================================== #
def web_search(query: str) -> Dict[str, Any]:
    if MOCK_MODE:
        return {
            "source": "web_search (mock)",
            "query": query,
            "results": [
                {"title": f"Belgian SME outlook — {query}", "url": "https://example.be/sme-outlook", "snippet": "neutral"},
                {"title": f"Sector report {query}", "url": "https://example.be/sector-report", "snippet": "positive"},
            ],
            "mock": True,
        }
    return {"source": "web_search", "query": query, "results": [], "mock": False}


def web_browse(url: str) -> Dict[str, Any]:
    """Fetch a URL (mock by default). Never called by an agent with arbitrary URLs."""
    from urllib.parse import urlparse

    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return {"source": "web_browse", "url": url, "error": "SSRF: scheme not allowed", "mock": MOCK_MODE}
    host = parsed.hostname or ""
    if _blocked_host(host):
        return {"source": "web_browse", "url": url, "error": "SSRF: host blocked", "mock": MOCK_MODE}
    if MOCK_MODE:
        return {
            "source": "web_browse (mock)",
            "url": url,
            "content": f"[MOCK] Page content for {url}",
            "mock": True,
        }
    if _resolves_to_private_ip(host):
        return {"source": "web_browse", "url": url, "error": "SSRF: host resolves to a private address", "mock": False}
    import requests  # type: ignore

    try:
        resp = requests.get(
            url,
            timeout=20,
            headers={"User-Agent": "PE-OS/1.0"},
            allow_redirects=False,
        )
        if resp.status_code >= 300:
            return {
                "source": "web_browse",
                "url": url,
                "error": f"HTTP {resp.status_code} (redirects are not followed)",
                "mock": False,
            }
        return {"source": "web_browse", "url": url, "content": resp.text[:5000], "mock": False}
    except Exception as exc:
        return {"source": "web_browse", "url": url, "error": str(exc), "mock": False}


def _resolves_to_private_ip(host: str) -> bool:
    """DNS-level SSRF guard used in live mode (blocks internal targets behind hostnames)."""
    import ipaddress
    import socket

    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return True  # unresolvable host: refuse rather than guess
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
        except ValueError:
            return True
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            return True
    return False


# =========================================================================== #
# Office tools
# =========================================================================== #
def draft_mail(
    to: str,
    subject: str,
    body: str,
    deal_id: Optional[int] = None,
    agent_name: str = "system",
    idempotency_key: Optional[str] = None,
    sensitivity: str = "confidential",
    reasoning: Optional[str] = None,
) -> Dict[str, Any]:
    """Queue an email draft for approval (never sends directly)."""
    if idempotency_key is None:
        idempotency_key = f"mail:{deal_id}:{subject}:{uuid.uuid4().hex[:8]}"
    approval_id = create_approval_action(
        deal_id=deal_id,
        agent_name=agent_name,
        action_type="send_mail",
        target=to,
        payload={"to": to, "subject": subject, "body": body},
        reasoning=reasoning or f"Email drafted by {agent_name}; awaiting human review.",
        sensitivity=sensitivity,
        idempotency_key=idempotency_key,
    )
    audit_log(
        actor=agent_name,
        action="draft_mail",
        deal_id=deal_id,
        sensitivity=sensitivity,
        details={"approval_id": approval_id, "target": to, "subject": subject},
    )
    return {
        "status": "pending_approval",
        "approval_id": approval_id,
        "idempotency_key": idempotency_key,
        "mock": MOCK_MODE,
    }


def send_mail(
    to: str,
    subject: str,
    body: str,
    deal_id: Optional[int] = None,
    agent_name: str = "system",
    idempotency_key: Optional[str] = None,
    sensitivity: str = "confidential",
    approved_by: Optional[str] = None,
) -> Dict[str, Any]:
    """Send an email — only allowed after approval. Returns result."""
    if idempotency_key is None:
        idempotency_key = f"mail_exec:{deal_id}:{subject}:{uuid.uuid4().hex[:8]}"
    if MOCK_MODE:
        return {
            "status": "sent (mock)",
            "to": to,
            "subject": subject,
            "idempotency_key": idempotency_key,
            "mock": True,
        }
    # live stub
    return {"status": "sent", "to": to, "subject": subject, "mock": False}


def list_drive(folder: str = "deals") -> Dict[str, Any]:
    if MOCK_MODE:
        return {
            "source": "drive (mock)",
            "folder": folder,
            "files": [
                {"name": "Confidential_IM.pdf", "size_kb": 1420},
                {"name": "Customer_list.csv", "size_kb": 85},
            ],
            "mock": True,
        }
    return {"source": "drive", "folder": folder, "files": [], "mock": False}


def upload_drive(
    filename: str,
    content_bytes: bytes,
    deal_id: Optional[int] = None,
    agent_name: str = "system",
    idempotency_key: Optional[str] = None,
    sensitivity: str = "confidential",
) -> Dict[str, Any]:
    """Queue a drive upload for approval (never writes directly from agent)."""
    if idempotency_key is None:
        idempotency_key = f"drive:{deal_id}:{filename}:{uuid.uuid4().hex[:8]}"
    approval_id = create_approval_action(
        deal_id=deal_id,
        agent_name=agent_name,
        action_type="upload_drive",
        target=filename,
        payload={"filename": filename, "size_bytes": len(content_bytes)},
        reasoning=f"Drive upload queued by {agent_name}",
        sensitivity=sensitivity,
        idempotency_key=idempotency_key,
    )
    return {"status": "pending_approval", "approval_id": approval_id, "idempotency_key": idempotency_key}


def export_pipeline_xlsx(deals: List[Dict[str, Any]], target: Any) -> Any:
    """Generate a real .xlsx pipeline export with openpyxl.

    target can be a filesystem path or a writable binary stream (e.g. BytesIO).
    """
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = "Pipeline"
    headers = [
        "Deal ID", "Company", "KBO", "Sector", "Region", "Stage", "Score",
        "Revenue (EUR)", "EBITDA (EUR)", "Thesis Fit", "Owner Notes",
    ]
    ws.append(headers)
    header_fill = PatternFill("solid", fgColor="0F172A")
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF", size=11)
        cell.fill = header_fill
        cell.alignment = Alignment(vertical="center")
    for d in deals:
        ws.append(
            [
                d.get("id"),
                d.get("company_name"),
                d.get("kbo_number"),
                d.get("sector"),
                d.get("region"),
                d.get("stage"),
                d.get("score"),
                d.get("revenue_eur"),
                d.get("ebitda_eur"),
                d.get("thesis_fit"),
                d.get("owner_notes"),
            ]
        )
    widths = [8, 32, 16, 24, 24, 12, 8, 16, 16, 46, 46]
    for idx, width in enumerate(widths, start=1):
        ws.column_dimensions[ws.cell(row=1, column=idx).column_letter].width = width
    ws.freeze_panes = "A2"
    wb.save(target)
    return target


# =========================================================================== #
# Company systems (accounting / CRM)
# =========================================================================== #
def get_accounting_kpis(company_id: Optional[int] = None) -> Dict[str, Any]:
    if MOCK_MODE:
        return {
            "source": "accounting (mock)",
            "company_id": company_id,
            "revenue_eur": 12_450_000,
            "ebitda_eur": 1_850_000,
            "cash_eur": 2_100_000,
            "debt_eur": 4_200_000,
            "year": 2025,
            "mock": True,
        }
    return {"source": "accounting", "company_id": company_id, "mock": False}


def sync_crm_status(
    deal_id: Optional[int],
    stage: str,
    agent_name: str = "system",
    idempotency_key: Optional[str] = None,
    sensitivity: str = "confidential",
    reasoning: Optional[str] = None,
) -> Dict[str, Any]:
    """Queue a CRM status sync for approval."""
    if idempotency_key is None:
        idempotency_key = f"crm:{deal_id}:{stage}:{uuid.uuid4().hex[:8]}"
    approval_id = create_approval_action(
        deal_id=deal_id,
        agent_name=agent_name,
        action_type="sync_crm_status",
        target=stage.replace("_", " ").title(),
        payload={"stage": stage},
        reasoning=reasoning or f"CRM status sync queued by {agent_name}; awaiting human review.",
        sensitivity=sensitivity,
        idempotency_key=idempotency_key,
    )
    return {"status": "pending_approval", "approval_id": approval_id, "idempotency_key": idempotency_key}


def post_accounting(
    entry: Dict[str, Any],
    deal_id: Optional[int] = None,
    agent_name: str = "system",
    idempotency_key: Optional[str] = None,
    sensitivity: str = "confidential",
) -> Dict[str, Any]:
    """Queue an accounting posting for approval."""
    if idempotency_key is None:
        idempotency_key = f"accounting:{deal_id}:{uuid.uuid4().hex[:8]}"
    approval_id = create_approval_action(
        deal_id=deal_id,
        agent_name=agent_name,
        action_type="post_accounting",
        target=str(entry.get("account", "unknown")),
        payload=entry,
        reasoning=f"Accounting post queued by {agent_name}",
        sensitivity=sensitivity,
        idempotency_key=idempotency_key,
    )
    return {"status": "pending_approval", "approval_id": approval_id, "idempotency_key": idempotency_key}


# =========================================================================== #
# Execution gate: called by /api/approvals/{id}/decision after approve
# =========================================================================== #
def execute_approved_action(row: Dict[str, Any]) -> str:
    """Execute a previously approved side-effect action. Returns result text."""
    action_type = row["action_type"]
    import json

    payload = json.loads(row["payload_json"] or "{}")
    deal_id = row["deal_id"]
    agent_name = row["agent_name"]

    if action_type == "send_mail":
        res = send_mail(
            to=payload.get("to", row["target"]),
            subject=payload.get("subject", ""),
            body=payload.get("body", ""),
            deal_id=deal_id,
            agent_name=agent_name,
            idempotency_key=row["idempotency_key"],
            sensitivity=row["sensitivity"],
            approved_by="user",
        )
        to = payload.get("to", row["target"])
        if MOCK_MODE:
            return f"Draft only — no email was sent to {to} (mock mode: no mail provider connected)."
        return f"Email sent to {to}."
    if action_type == "upload_drive":
        filename = payload.get("filename", row["target"])
        if MOCK_MODE:
            return f"Draft only — {filename} was not uploaded to Drive (mock mode: no Drive connected)."
        return f"File {filename} uploaded to Drive."
    if action_type == "sync_crm_status":
        stage = payload.get("stage", row["target"])
        if MOCK_MODE:
            return (
                f"Draft only — CRM was not updated for deal {deal_id} "
                f"(mock mode: no CRM connected; intended stage: {stage})."
            )
        return f"CRM stage synced to {stage} for deal {deal_id}."
    if action_type == "post_accounting":
        account = payload.get("account", row["target"])
        if MOCK_MODE:
            return f"Draft only — no accounting entry was posted for {account} (mock mode: no ledger connected)."
        return f"Accounting entry posted: {account}."
    return f"Executed {action_type}"
