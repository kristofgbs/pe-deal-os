"""Backend MVP tests — real commands, no faked results.

Run:  cd backend && python -m pytest
"""

import json

import pytest
from fastapi.testclient import TestClient

import main


client = TestClient(main.app)


# --------------------------------------------------------------------------- #
# health
# --------------------------------------------------------------------------- #
def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


# --------------------------------------------------------------------------- #
# Layer 6: model router privacy
# --------------------------------------------------------------------------- #
def test_confidential_never_cheap():
    from model_router import route_llm, FRONTIER_EU_APPROVED

    r1 = route_llm("prompt", data_classification="confidential", task_complexity="simple", agent_name="dd")
    assert r1["tier"] != "cheap", f"confidential must not hit cheap, got {r1['tier']}"
    assert r1["tier"] == "eu"

    r2 = route_llm("hard prompt", data_classification="confidential", task_complexity="hard", agent_name="ic")
    # frontier only allowed if FRONTIER_EU_APPROVED; otherwise fallback to eu
    assert r2["tier"] in ("eu", "frontier")
    if not FRONTIER_EU_APPROVED:
        assert r2["tier"] == "eu"
        assert r2.get("policy_fallback") is True

    # public can use cheap
    r3 = route_llm("prompt", data_classification="public", task_complexity="simple", agent_name="sourcing")
    assert r3["tier"] == "cheap"


def test_audit_logs_llm_call():
    from model_router import route_llm
    route_llm("audit test", data_classification="public", task_complexity="simple", agent_name="test-agent")
    logs = client.get("/api/audit-logs?limit=10").json()
    assert any(l["action"] == "llm_call" and l["actor"] == "test-agent" for l in logs)


# --------------------------------------------------------------------------- #
# Layer 4: side-effect tools blocked & queued; approve executes once
# --------------------------------------------------------------------------- #
def test_side_effect_tools_queued():
    from db import create_approval_action, get_approvals, decide_approval

    before = len(get_approvals(status="pending"))
    aid = create_approval_action(
        deal_id=None,
        agent_name="sourcing",
        action_type="send_mail",
        target="test@example.be",
        payload={"to": "test@example.be", "subject": "hi", "body": "body"},
        reasoning="test",
        sensitivity="public",
        idempotency_key="test:idem:mail:1",
    )
    rows = get_approvals(status="pending")
    assert len(rows) == before + 1
    assert rows[0]["id"] == aid
    assert rows[0]["status"] == "pending"

    # idempotency: same key -> same row, no duplicate
    aid2 = create_approval_action(
        deal_id=None,
        agent_name="sourcing",
        action_type="send_mail",
        target="test@example.be",
        payload={"to": "test@example.be", "subject": "hi", "body": "body"},
        reasoning="test",
        sensitivity="public",
        idempotency_key="test:idem:mail:1",
    )
    assert aid2 == aid

    # approve executes once
    row = decide_approval(aid, "approve", actor="tester")
    assert row is not None
    assert row["status"] == "approved"
    # second approve on same row -> None (already decided)
    row2 = decide_approval(aid, "approve", actor="tester")
    assert row2 is None


def test_no_put_patch_delete_on_audit_logs():
    r_put = client.put("/api/audit-logs/1", json={})
    assert r_put.status_code == 404
    r_patch = client.patch("/api/audit-logs/1", json={})
    assert r_patch.status_code == 404
    r_del = client.delete("/api/audit-logs/1")
    assert r_del.status_code == 404


# --------------------------------------------------------------------------- #
# Document upload -> chunk -> cited search
# --------------------------------------------------------------------------- #
def test_document_upload_and_search():
    # create a company + deal first
    from db import upsert_company, upsert_deal
    cid = upsert_company("Test Co BV", "0999.888.777", sector="Test", region="Testland")
    did = upsert_deal(cid, stage="screened", score=50)

    content = b"Customer concentration is high. Top client ACME NV is 50% of revenue."
    data = {"deal_id": str(did), "auto_run_dd": "false", "sensitivity": "confidential"}
    files = {"file": ("concentration.txt", content, "text/plain")}
    r = client.post("/api/documents/upload", data=data, files=files)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["chunks_indexed"] >= 1

    s = client.get("/api/documents/search?q=concentration&deal_id=" + str(did)).json()
    assert len(s) >= 1
    assert s[0]["citation"].endswith("#0") or s[0]["citation"].endswith("#1")
    assert "concentration" in s[0]["content"].lower() or "ACME" in s[0]["content"]


# --------------------------------------------------------------------------- #
# End-to-end: Sourcing -> DD -> IC + red-team -> Ops alert -> Chat answer
# --------------------------------------------------------------------------- #
def test_end_to_end_flow():
    # Sourcing
    r = client.post("/api/orchestrator/run", json={"agent_name": "sourcing"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "success"
    deals = body["result"]["results"]
    assert len(deals) == 7
    deal_id = deals[0]["deal_id"]

    # DD needs a data room: upload a document before running it
    up = client.post(
        "/api/documents/upload",
        data={"deal_id": str(deal_id), "auto_run_dd": "false", "sensitivity": "confidential"},
        files={
            "file": (
                "management_accounts.txt",
                b"EBITDA reached EUR 2.05 million. Top-5 customers represent 42% of revenue. "
                b"Receivables days increased to 63. One-off legal fees of EUR 240,000 were added back.",
                "text/plain",
            )
        },
    )
    assert up.status_code == 200

    # DD
    r = client.post("/api/orchestrator/run", json={"agent_name": "dd", "deal_id": deal_id})
    assert r.status_code == 200
    dd = r.json()["result"]
    assert "dd_findings" in dd
    assert "_citations" in dd["dd_findings"]
    assert dd["dd_findings"]["_mock"] is True

    # IC + red-team (reads the data room itself)
    r = client.post("/api/orchestrator/run", json={"agent_name": "ic", "deal_id": deal_id})
    assert r.status_code == 200
    ic = r.json()["result"]
    assert "ic_memo" in ic
    assert "ic_redteam" in ic
    assert ic["ic_memo"]["_citations"]

    # Ops alert
    r = client.post("/api/orchestrator/run", json={"agent_name": "ops"})
    assert r.status_code == 200
    ops = r.json()["result"]
    assert "alerts" in ops

    # Chat answer grounded
    r = client.post("/api/chat", json={"message": "What is the stage of deal?", "deal_id": deal_id})
    assert r.status_code == 200
    chat = r.json()
    assert "answer" in chat
    assert "tier" in chat
    assert "privacy" in chat


def test_dashboard_and_approvals_200():
    assert client.get("/api/dashboard").status_code == 200
    assert client.get("/api/deals").status_code == 200
    assert client.get("/api/approvals").status_code == 200
    r = client.get("/api/audit-logs")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_export_xlsx_200():
    r = client.get("/api/deals/export.xlsx")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert r.content[:2] == b"PK"  # real zip/xlsx container


# --------------------------------------------------------------------------- #
# Seed contract
# --------------------------------------------------------------------------- #
def _seeded_deals():
    import seed
    from db import get_deals

    seed.seed()
    return get_deals()


def test_seed_contract_and_idempotency():
    import db
    import seed
    from db import get_approvals, get_deals, get_portfolio_kpis, get_scheduled_jobs
    from datetime import datetime, timezone

    deals = _seeded_deals()
    assert len(deals) == 7
    stages = [d["stage"] for d in deals]
    assert stages.count("portfolio") == 2
    assert "dd" in stages

    kpis = get_portfolio_kpis()
    assert len(kpis) == 12  # 2 deals x 6 months
    alert_rows = [k for k in kpis if k["alert_flag"] == 1]
    assert len(alert_rows) == 1
    assert alert_rows[0]["month"] == "2025-12"

    # exactly one seed month is >15% below EBITDA budget
    below = []
    for k in kpis:
        var = (k["ebitda_actual"] - k["ebitda_budget"]) / abs(k["ebitda_budget"]) * 100
        if var < -15:
            below.append((k["deal_id"], k["month"]))
    assert below == [(alert_rows[0]["deal_id"], "2025-12")]

    # 3 confidential data-room files indexed
    with db._lock, db._connect() as conn:
        doc_rows = conn.execute("SELECT filename, sensitivity, deal_id FROM doc_chunks").fetchall()
    assert len({r["filename"] for r in doc_rows}) == 3
    assert all(r["sensitivity"] == "confidential" and r["deal_id"] is not None for r in doc_rows)

    assert len(get_approvals(status="pending")) == 2

    jobs = get_scheduled_jobs()
    assert len(jobs) == 2
    now = datetime.now(timezone.utc)
    for job in jobs:
        assert datetime.fromisoformat(job["next_run_at"]) > now  # never fires on startup

    # second seed call is a no-op
    chunk_count = len(doc_rows)
    seed.seed()
    assert len(get_deals()) == 7
    assert len(get_approvals(status="pending")) == 2
    with db._lock, db._connect() as conn:
        assert conn.execute("SELECT COUNT(*) AS c FROM doc_chunks").fetchone()["c"] == chunk_count
        assert conn.execute("SELECT COUNT(*) AS c FROM contacts").fetchone()["c"] == 7


# --------------------------------------------------------------------------- #
# Privacy: chat never leaks confidential documents to cheap
# --------------------------------------------------------------------------- #
def test_chat_all_deals_with_confidential_chunk_uses_eu():
    _seeded_deals()
    r = client.post("/api/chat", json={"message": "What does the data room say about customer concentration?"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["tier"] == "eu", "confidential chunk retrieved in All-deals chat must not hit cheap"
    assert body["privacy"] == "CONFIDENTIAL -> EU"
    assert body["tier_label"] != "cheap (public)"
    assert any("customer_concentration" in c for c in body["citations"])
    assert "customer" in body["answer"].lower()

    logs = client.get("/api/audit-logs?limit=20").json()
    chat_call = next(l for l in logs if l["action"] == "llm_call" and l["actor"] == "chat")
    assert chat_call["sensitivity"] == "confidential"
    assert chat_call["model_tier"] == "eu"


def test_chat_validation_and_grounded_answer():
    deals = _seeded_deals()
    assert client.post("/api/chat", json={"message": "   "}).status_code == 400
    assert client.post("/api/chat", json={"message": "hi", "deal_id": 999999}).status_code == 404
    assert client.post("/api/chat", json={"message": "x" * 3000}).status_code == 400

    deal_id = deals[0]["id"]
    r = client.post("/api/chat", json={"message": "What is the status of this deal?", "deal_id": deal_id})
    assert r.status_code == 200
    body = r.json()
    assert body["tier"] == "eu"
    assert body["privacy"] == "CONFIDENTIAL -> EU"
    assert deals[0]["company_name"] in body["answer"]
    assert "Mock mode" in body["answer"]

    # portfolio-wide question about alerts is answered from the KPI table
    r = client.post("/api/chat", json={"message": "Welke deals hebben een EBITDA alert?"})
    assert r.status_code == 200
    assert "missed EBITDA budget" in r.json()["answer"]


# --------------------------------------------------------------------------- #
# Stage endpoint supports JSON (frontend) and form (curl)
# --------------------------------------------------------------------------- #
def test_stage_update_json_and_form():
    deals = _seeded_deals()
    deal_id = deals[-1]["id"]
    r = client.post(f"/api/deals/{deal_id}/stage", json={"stage": "screened"})
    assert r.status_code == 200, r.text
    assert r.json()["stage"] == "screened"
    assert client.get(f"/api/deals/{deal_id}").json()["stage"] == "screened"

    r = client.post(f"/api/deals/{deal_id}/stage", data={"stage": "sourced"})
    assert r.status_code == 200
    assert r.json()["stage"] == "sourced"

    assert client.post(f"/api/deals/{deal_id}/stage", json={"stage": "bogus"}).status_code == 400
    assert client.post("/api/deals/999999/stage", json={"stage": "dd"}).status_code == 404


# --------------------------------------------------------------------------- #
# Agents: non-destructive re-runs + idempotent side-effect requests
# --------------------------------------------------------------------------- #
def test_sourcing_rerun_is_nondestructive_and_idempotent():
    from db import get_approvals, get_contacts

    before = _seeded_deals()
    snapshot = {d["id"]: (d["stage"], d["score"], d["thesis_fit"]) for d in before}
    pending_before = len(get_approvals(status="pending"))

    for _ in range(2):
        r = client.post("/api/orchestrator/run", json={"agent_name": "sourcing"})
        assert r.status_code == 200
        assert r.json()["status"] == "success"

    after = client.get("/api/deals").json()
    assert len(after) == 7
    for d in after:
        assert (d["stage"], d["score"], d["thesis_fit"]) == snapshot[d["id"]], "sourcing must not overwrite existing deals"
        assert len(get_contacts(d["company_id"])) == 1, "contacts must not duplicate"

    # Outreach rules: no email to companies already in portfolio (Ghent Solar,
    # Leuven Biotech), no second email to Jan Peeters (seed draft exists) ->
    # only 4 new drafts for the 4 remaining targets.
    pending_after = get_approvals(status="pending")
    assert len(pending_after) == pending_before + 4
    mails = [a for a in pending_after if a["action_type"] == "send_mail"]
    assert sum(1 for a in mails if a["target"] == "jan.peeters@flandershvac.be") == 1
    portfolio_deal_ids = {d["id"] for d in after if d["stage"] == "portfolio"}
    assert not any(a["deal_id"] in portfolio_deal_ids for a in mails), "no investment emails to portfolio companies"

    r = client.post("/api/orchestrator/run", json={"agent_name": "sourcing"})
    assert r.status_code == 200
    result = r.json()["result"]["results"]
    assert sum(1 for row in result if row["approval_queued"].get("status") == "pending_approval") == 0
    assert len(get_approvals(status="pending")) == pending_before + 4


def test_ops_single_alert_and_deduped_actions():
    from db import get_approvals

    _seeded_deals()
    pending_before = len(get_approvals(status="pending"))

    r1 = client.post("/api/orchestrator/run", json={"agent_name": "ops"})
    assert r1.status_code == 200
    ops = r1.json()["result"]
    assert len(ops["alerts"]) == 1
    assert ops["alerts"][0]["month"] == "2025-12"
    assert ops["alerts"][0]["variance_pct"] < -15

    pending = get_approvals(status="pending")
    new = [p for p in pending if p["idempotency_key"].startswith("ops:alert:")]
    assert len(new) == 2, "Ops must queue one follow-up mail + one CRM sync"
    assert {p["action_type"] for p in new} == {"send_mail", "sync_crm_status"}
    assert all(p["sensitivity"] == "confidential" for p in new)
    assert all(p["status"] == "pending" for p in new)
    assert len(pending) == pending_before + 2

    # re-running Ops must not flood the Approval Inbox with duplicates
    r2 = client.post("/api/orchestrator/run", json={"agent_name": "ops"})
    assert r2.status_code == 200
    assert len(get_approvals(status="pending")) == pending_before + 2


def test_dd_rerun_preserves_ic_and_stage():
    deals = _seeded_deals()
    dd_deal = next(d for d in deals if d["stage"] == "dd")

    assert client.post("/api/orchestrator/run", json={"agent_name": "dd", "deal_id": dd_deal["id"]}).status_code == 200
    r = client.post("/api/orchestrator/run", json={"agent_name": "ic", "deal_id": dd_deal["id"]})
    assert r.status_code == 200
    ic_result = r.json()["result"]
    assert ic_result["ic_memo"]["summary"]
    assert ic_result["ic_redteam"]["recommendation"] in ("approve", "conditional", "reject")
    assert ic_result["ic_memo"]["_model_tier"] == "eu"  # frontier not approved by default

    # Re-running DD must not wipe the IC memo / red-team or demote the stage.
    assert client.post("/api/orchestrator/run", json={"agent_name": "dd", "deal_id": dd_deal["id"]}).status_code == 200
    deal = client.get(f"/api/deals/{dd_deal['id']}").json()
    assert deal["stage"] == "ic"
    assert deal["ic_memo"]["summary"] == ic_result["ic_memo"]["summary"]
    assert deal["ic_redteam"]["recommendation"] == ic_result["ic_redteam"]["recommendation"]
    assert deal["dd_findings"]["_citations"], "DD findings must carry citations"

    # IC runs on the confidential EU tier
    logs = client.get(f"/api/audit-logs?deal_id={dd_deal['id']}&limit=50").json()
    ic_calls = [l for l in logs if l["action"] == "llm_call" and l["actor"] in ("ic", "ic-redteam")]
    assert ic_calls and all(l["model_tier"] == "eu" and l["sensitivity"] == "confidential" for l in ic_calls)


# --------------------------------------------------------------------------- #
# Orchestrator: idempotent replay + fast permanent failure
# --------------------------------------------------------------------------- #
def test_orchestrator_idempotent_replay():
    payload = {"agent_name": "sourcing", "idempotency_key": "test:replay:1"}
    r1 = client.post("/api/orchestrator/run", json=payload)
    assert r1.status_code == 200
    b1 = r1.json()
    assert b1["status"] == "success"
    assert not b1.get("idempotent_replay")

    runs_after_first = client.get("/api/orchestrator/runs").json()
    r2 = client.post("/api/orchestrator/run", json=payload)
    assert r2.status_code == 200
    b2 = r2.json()
    assert b2["run_id"] == b1["run_id"]
    assert b2.get("idempotent_replay") is True
    assert b2["result"] == b1["result"]
    assert len(client.get("/api/orchestrator/runs").json()) == len(runs_after_first)


def test_orchestrator_permanent_failure_is_fast_and_retryable():
    import time

    start = time.time()
    r = client.post("/api/orchestrator/run", json={"agent_name": "dd"})  # dd needs a deal_id
    assert time.time() - start < 2, "configuration errors must not burn retry backoff"
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "failed_permanent"
    assert body["trace"]["attempts"] == 1
    assert "deal_id" in body["error"]

    run_id = body["run_id"]
    retry = client.post(f"/api/orchestrator/runs/{run_id}/retry")
    assert retry.status_code == 200
    assert retry.json()["status"] == "failed_permanent"

    # a successful run cannot be 'retried'
    ok = client.post("/api/orchestrator/run", json={"agent_name": "ops"}).json()
    assert client.post(f"/api/orchestrator/runs/{ok['run_id']}/retry").status_code == 400
    assert client.post("/api/orchestrator/runs/999999/retry").status_code == 404
    assert client.post("/api/orchestrator/run", json={"agent_name": "nope"}).status_code == 400


# --------------------------------------------------------------------------- #
# Documents: validation + dedupe
# --------------------------------------------------------------------------- #
def test_upload_validation_and_dedupe():
    from db import upsert_company, upsert_deal

    cid = upsert_company("Upload Test BV", "0111.222.333")
    did = upsert_deal(cid, stage="screened", score=60)
    content = b"Working capital peg is EUR 1,950,000. Receivables days increased to 63."
    files = {"file": ("wc.txt", content, "text/plain")}
    data = {"deal_id": str(did), "auto_run_dd": "false", "sensitivity": "confidential"}

    r1 = client.post("/api/documents/upload", data=data, files=files)
    r2 = client.post("/api/documents/upload", data=data, files={"file": ("wc.txt", content, "text/plain")})
    assert r1.status_code == r2.status_code == 200
    assert r1.json()["chunks_indexed"] == r2.json()["chunks_indexed"] >= 1

    deal = client.get(f"/api/deals/{did}").json()
    assert len(deal["documents"]) == 1
    assert deal["documents"][0]["chunks"] == r1.json()["chunks_indexed"]
    hits = client.get(f"/api/documents/search?q=receivables&deal_id={did}").json()
    assert len(hits) == 1, "duplicate chunks must not be indexed twice"

    bad_ext = client.post("/api/documents/upload", data=data, files={"file": ("virus.exe", b"MZ", "application/octet-stream")})
    assert bad_ext.status_code == 400
    bad_sens = client.post("/api/documents/upload", data={**data, "sensitivity": "secret"}, files=files)
    assert bad_sens.status_code == 400
    too_big = client.post("/api/documents/upload", data=data, files={"file": ("big.txt", b"a" * (5 * 1024 * 1024 + 1), "text/plain")})
    assert too_big.status_code == 413
    missing_deal = client.post("/api/documents/upload", data={**data, "deal_id": "999999"}, files=files)
    assert missing_deal.status_code == 404


# --------------------------------------------------------------------------- #
# Approvals via API: only approve executes once + audit trail entry
# --------------------------------------------------------------------------- #
def test_approval_api_decision_flow():
    _seeded_deals()
    pending = client.get("/api/approvals?status=pending").json()
    assert len(pending) == 2
    mail_action = next(a for a in pending if a["action_type"] == "send_mail")
    crm_action = next(a for a in pending if a["action_type"] == "sync_crm_status")

    r = client.post(f"/api/approvals/{mail_action['id']}/decision", json={"decision": "approve", "actor": "tester"})
    assert r.status_code == 200
    assert r.json()["decision"] == "approve"
    # Mock mode has no mail provider: the outcome must say "draft only", never "Email sent".
    assert "Draft only" in r.json()["result_text"]
    assert "no email was sent" in r.json()["result_text"]
    assert "Email sent" not in r.json()["result_text"]

    # second decision on the same row is refused, invalid decisions are refused
    assert client.post(f"/api/approvals/{mail_action['id']}/decision", json={"decision": "approve"}).status_code == 404
    assert client.post(f"/api/approvals/{crm_action['id']}/decision", json={"decision": "maybe"}).status_code == 400

    r = client.post(f"/api/approvals/{crm_action['id']}/decision", json={"decision": "reject"})
    assert r.status_code == 200
    assert r.json()["result_text"] is None

    assert client.get("/api/approvals?status=pending").json() == []
    assert len(client.get("/api/approvals?status=approved").json()) == 1
    assert len(client.get("/api/approvals?status=rejected").json()) == 1
    assert client.get("/api/approvals?status=bogus").status_code == 400

    logs = client.get("/api/audit-logs?limit=50").json()
    approve_logs = [l for l in logs if l["action"] == "approval_approve"]
    reject_logs = [l for l in logs if l["action"] == "approval_reject"]
    assert len(approve_logs) == 1 and approve_logs[0]["actor"] == "tester"
    assert len(reject_logs) == 1


def test_dashboard_and_stats_reflect_data():
    _seeded_deals()
    dash = client.get("/api/dashboard").json()
    assert dash["stats"]["active_deals"] == 7
    assert dash["stats"]["pending_approvals"] == 2
    assert dash["stats"]["portfolio_alerts"] == 1
    assert dash["stats"]["model_cost_usd"] == 0.0  # nothing routed yet
    stages = {p["stage"]: p["count"] for p in dash["pipeline"]}
    assert stages["portfolio"] == 2 and stages["dd"] == 1

    # routing an LLM call shows up in stats as an estimated cost
    client.post("/api/orchestrator/run", json={"agent_name": "ops"})
    stats = client.get("/api/stats").json()
    assert stats["llm_calls"] >= 1
    assert stats["model_cost_usd"] > 0


# --------------------------------------------------------------------------- #
# Product polish regressions: persisted approval outcome, grounded chat,
# readable document names, alert-first KPI order
# --------------------------------------------------------------------------- #
def test_approval_result_is_persisted_and_returned_on_refresh():
    _seeded_deals()
    pending = client.get("/api/approvals?status=pending").json()
    mail_action = next(a for a in pending if a["action_type"] == "send_mail")
    r = client.post(f"/api/approvals/{mail_action['id']}/decision", json={"decision": "approve"})
    assert r.status_code == 200
    result_text = r.json()["result_text"]
    assert result_text and "Draft only" in result_text and "no email was sent" in result_text

    # The inbox reloads rows from GET /api/approvals — the outcome must be stored.
    approved = client.get("/api/approvals?status=approved").json()
    row = next(a for a in approved if a["id"] == mail_action["id"])
    assert row["result_text"] == result_text
    assert row["status"] == "approved"
    assert row["decided_at"]

    # Pending seed mail now carries a real, readable draft (not a placeholder).
    payload = row["payload"]
    assert "Introductory call" in payload["subject"]
    assert "Flanders HVAC Group NV" in payload["body"]
    assert "Dear Jan Peeters" in payload["body"]


def test_chat_document_question_leads_with_data_room_excerpt():
    deals = _seeded_deals()
    r = client.post("/api/chat", json={"message": "What does the data room say about customer concentration?"})
    assert r.status_code == 200
    body = r.json()
    answer = body["answer"]
    assert answer.startswith("From the data room:")
    assert "Top-5 customers" in answer
    assert "Pipeline snapshot" not in answer
    # Citations use the original filename, not the hash-suffixed file on disk.
    assert "customer_concentration.txt#0" in body["citations"]
    assert all("_" + "9f324bc6ebdd" not in c for c in body["citations"])

    # Deal-scoped document question combines the deal record and the excerpt.
    deal = next(d for d in deals if d["kbo_number"] == "0876.543.210")
    r = client.post(
        "/api/chat",
        json={"message": "What does the data room say about customer concentration?", "deal_id": deal["id"]},
    )
    answer = r.json()["answer"]
    assert deal["company_name"] in answer
    assert "From the data room:" in answer
    assert "customer_concentration.txt#0" in r.json()["citations"]

    # Plain pipeline questions still get the compact snapshot.
    r = client.post("/api/chat", json={"message": "Summarise the pipeline."})
    answer = r.json()["answer"]
    assert "Pipeline snapshot:" in answer
    assert "Deal #" not in answer and "Leuven Biotech Lab Services NV" in answer


def test_gazette_and_seed_copy_are_english_and_formatted():
    deals = _seeded_deals()
    for d in deals:
        for ev in (d.get("gazette_notes") or {}).get("events", []):
            assert ev["type"] in (
                "Articles of association amended",
                "Financial year-end",
                "Merger",
            )
    hvac = next(d for d in deals if d["kbo_number"] == "0876.543.210")
    assert hvac["sector"] == "HVAC & Installations"
    assert hvac["region"] == "Flanders"

    # Ops alert drafts are formatted for humans (no raw floats).
    r = client.post("/api/orchestrator/run", json={"agent_name": "ops"}).json()
    assert r["status"] == "success"
    pending = client.get("/api/approvals?status=pending").json()
    ops_mail = next(a for a in pending if a["idempotency_key"].startswith("ops:alert:mail:"))
    body = ops_mail["payload"]["body"]
    assert "190000.0" not in body and "EUR 190,000" in body
    assert "(-24.0%)" in body
    assert "Dear " in body
    ops_crm = next(a for a in pending if a["idempotency_key"].startswith("ops:alert:crm:"))
    assert ops_crm["target"] == "Portfolio"
    assert "EBITDA alert" in ops_crm["reasoning"]


def test_ops_kpi_list_puts_alert_row_first():
    _seeded_deals()
    kpis = client.get("/api/ops/kpis").json()
    assert kpis[0]["alert_flag"] == 1
    assert kpis[0]["month"] == "2025-12"
    assert all(k["alert_flag"] == 0 for k in kpis[1:])
    # 12 rows total, newest alert first, then grouped by deal and month
    assert len(kpis) == 12


def test_reupload_replaces_changed_file_and_keeps_display_name():
    from db import upsert_company, upsert_deal

    cid = upsert_company("Reupload Test BV", "0111.555.666")
    did = upsert_deal(cid, stage="screened", score=60)
    v1 = b"Management accounts: receivables days increased to 63 days in FY2024."
    v2 = b"Management accounts restated: inventory write-down of EUR 420,000 in FY2024."

    r1 = client.post(
        "/api/documents/upload",
        data={"deal_id": str(did), "auto_run_dd": "false", "sensitivity": "confidential"},
        files={"file": ("management_accounts.txt", v1, "text/plain")},
    )
    assert r1.status_code == 200 and r1.json()["filename"] == "management_accounts.txt"

    r2 = client.post(
        "/api/documents/upload",
        data={"deal_id": str(did), "auto_run_dd": "false", "sensitivity": "confidential"},
        files={"file": ("management_accounts.txt", v2, "text/plain")},
    )
    assert r2.status_code == 200
    assert r2.json()["filename"] == "management_accounts.txt"

    deal = client.get(f"/api/deals/{did}").json()
    assert [d["filename"] for d in deal["documents"]] == ["management_accounts.txt"]
    assert deal["documents"][0]["chunks"] == r2.json()["chunks_indexed"]

    old_hits = client.get(f"/api/documents/search?q=receivables&deal_id={did}").json()
    new_hits = client.get(f"/api/documents/search?q=inventory&deal_id={did}").json()
    assert old_hits == []
    assert len(new_hits) == 1
    assert new_hits[0]["citation"] == "management_accounts.txt#0"


# --------------------------------------------------------------------------- #
# Review fixes: errors are errors, IC reads documents, DD reads whole chunks,
# Ops refreshes dashboard alerts, no outreach to portfolio / duplicates,
# restricted CORS and optional access-code login
# --------------------------------------------------------------------------- #
def test_dd_refuses_without_documents():
    from db import upsert_company, upsert_deal

    cid = upsert_company("No Docs Test BV", "0333.444.555")
    did = upsert_deal(cid, stage="screened", score=60)
    r = client.post("/api/orchestrator/run", json={"agent_name": "dd", "deal_id": did})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "failed_permanent"
    assert body["trace"]["attempts"] == 1  # configuration error: no retry loop
    assert "no documents in the data room" in body["error"]
    assert client.get(f"/api/deals/{did}").json()["dd_findings"] == {}


def test_model_failure_is_an_error_not_prewritten_findings(monkeypatch):
    import agents
    import orchestrator
    import seed

    seed.seed()
    deal = next(d for d in client.get("/api/deals").json() if d["stage"] == "dd")
    before = deal["dd_findings"]

    def boom(**_kwargs):
        raise RuntimeError("Model call failed on the 'eu' tier (llama3.1): connection refused")

    monkeypatch.setattr(agents, "route_llm", boom)
    monkeypatch.setattr(orchestrator.time, "sleep", lambda *_args: None)

    r = client.post("/api/orchestrator/run", json={"agent_name": "dd", "deal_id": deal["id"]})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "failed_permanent"
    assert body["trace"]["attempts"] == 3  # retried, then surfaced as an error
    assert "Model call failed" in body["error"] and "connection refused" in body["error"]
    # The failed run must not write canned findings into the deal.
    assert client.get(f"/api/deals/{deal['id']}").json()["dd_findings"] == before

    # Invalid model output is also an error, never replaced by pre-written findings.
    def bad_json(**_kwargs):
        return {"answer": "sorry, I cannot produce JSON today", "tier": "eu", "mock_mode": True, "policy_fallback": False}

    monkeypatch.setattr(agents, "route_llm", bad_json)
    r2 = client.post("/api/orchestrator/run", json={"agent_name": "dd", "deal_id": deal["id"]})
    body2 = r2.json()
    assert body2["status"] == "failed_permanent"
    assert "invalid JSON" in body2["error"]
    assert client.get(f"/api/deals/{deal['id']}").json()["dd_findings"] == before


def test_router_live_failure_raises_and_is_audited(monkeypatch):
    import model_router

    def refused(cfg, prompt):
        raise ConnectionError("connection refused")

    monkeypatch.setattr(model_router, "MOCK_MODE", lambda: False)
    monkeypatch.setattr(model_router, "_call_openai_compatible", refused)
    with pytest.raises(RuntimeError) as exc:
        model_router.route_llm(
            "hello", data_classification="confidential", task_complexity="moderate", agent_name="dd"
        )
    assert "Model call failed" in str(exc.value) and "eu" in str(exc.value)
    logs = client.get("/api/audit-logs?limit=20").json()
    err = next(l for l in logs if l["action"] == "llm_error")
    assert err["model_tier"] == "eu" and err["sensitivity"] == "confidential"


def test_ic_reads_documents_and_cites_them():
    import seed

    seed.seed()
    deal = next(d for d in client.get("/api/deals").json() if d["stage"] == "dd")
    body = client.post("/api/orchestrator/run", json={"agent_name": "ic", "deal_id": deal["id"]}).json()
    assert body["status"] == "success"
    memo = body["result"]["ic_memo"]
    red = body["result"]["ic_redteam"]

    assert memo["_citations"], "IC memo must carry data-room citations"
    assert all("#" in c for c in memo["_citations"])
    assert red["_citations"] == memo["_citations"]
    assert "Data room reviewed" in memo["financials_qoe"]
    assert any(c in memo["summary"] for c in memo["_citations"])
    step = body["result"]["trace"]["steps"][0]
    assert step["tool"] == "search_documents" and step["chunks_found"] >= 2
    stored = client.get(f"/api/deals/{deal['id']}").json()
    assert stored["ic_memo"]["_citations"] == memo["_citations"]
    assert stored["ic_memo"]["_mock"] is True


def test_dd_prompt_contains_complete_chunks(monkeypatch):
    import agents
    from db import upsert_company, upsert_deal

    cid = upsert_company("Chunk Test BV", "0222.333.444")
    did = upsert_deal(cid, stage="screened", score=60)
    tail = "TAILMARKER-98765"
    text = ("EBITDA bridge and working capital notes. " * 16) + tail
    assert 600 < len(text) < 800  # one chunk, longer than the old 600-char cut
    up = client.post(
        "/api/documents/upload",
        data={"deal_id": str(did), "auto_run_dd": "false", "sensitivity": "confidential"},
        files={"file": ("qoe_note.txt", text.encode("utf-8"), "text/plain")},
    )
    assert up.status_code == 200 and up.json()["chunks_indexed"] == 1

    captured = {}

    def fake_route(**kwargs):
        captured["prompt"] = kwargs["prompt"]
        return {
            "answer": json.dumps(
                {
                    "revenue_concentration": "n/a",
                    "add_backs": [],
                    "ebitda_bridge": "n/a",
                    "working_capital_flags": "n/a",
                    "missing_docs": [],
                    "overall_assessment": "ok",
                }
            ),
            "tier": "eu",
            "mock_mode": True,
            "policy_fallback": False,
        }

    monkeypatch.setattr(agents, "route_llm", fake_route)
    r = client.post("/api/orchestrator/run", json={"agent_name": "dd", "deal_id": did})
    assert r.json()["status"] == "success"
    assert tail in captured["prompt"], "DD prompt must contain the full chunk text"


def test_ops_check_updates_dashboard_alerts():
    import db
    import seed

    seed.seed()
    with db._lock, db._connect() as conn:
        conn.execute("UPDATE portfolio_kpis SET alert_flag = 0")
        conn.commit()
    # The dashboard count is computed from the figures, never from a stale flag.
    assert client.get("/api/dashboard").json()["stats"]["portfolio_alerts"] == 1

    r = client.post("/api/orchestrator/run", json={"agent_name": "ops"}).json()
    assert r["status"] == "success" and len(r["result"]["alerts"]) == 1
    with db._lock, db._connect() as conn:
        rows = conn.execute("SELECT month, alert_flag FROM portfolio_kpis ORDER BY month").fetchall()
    assert [row["month"] for row in rows if row["alert_flag"] == 1] == ["2025-12"]

    # December recovers to within 15% of budget: the next Ops check clears the
    # alert everywhere and the dashboard count drops to zero.
    kpi = next(k for k in db.get_portfolio_kpis() if k["month"] == "2025-12")
    db.upsert_portfolio_kpi(
        kpi["deal_id"], "2025-12", kpi["revenue_actual"], kpi["revenue_budget"],
        240000, 250000, kpi["cash_eur"], alert_flag=1,
    )
    assert client.get("/api/dashboard").json()["stats"]["portfolio_alerts"] == 0
    r2 = client.post("/api/orchestrator/run", json={"agent_name": "ops"}).json()
    assert r2["result"]["alerts"] == []
    with db._lock, db._connect() as conn:
        assert conn.execute("SELECT COUNT(*) AS c FROM portfolio_kpis WHERE alert_flag = 1").fetchone()["c"] == 0


def test_cors_is_restricted_to_loopback_origins():
    evil = {"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"}
    r = client.options("/api/deals", headers=evil)
    assert r.headers.get("access-control-allow-origin") is None
    assert "access-control-allow-origin" not in client.get("/api/deals", headers={"Origin": "https://evil.example"}).headers

    local = {"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"}
    r = client.options("/api/deals", headers=local)
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_access_code_login_gate(monkeypatch):
    monkeypatch.setenv("APP_PASSWORD", "BRASS-26")
    monkeypatch.delenv("PRAES_ENABLE_AUTH", raising=False)
    c = TestClient(main.app)

    # The workspace is open by default; APP_PASSWORD alone no longer gates it.
    assert c.get("/api/deals").status_code == 200
    assert c.get("/health").json()["auth_required"] is False

    monkeypatch.setenv("PRAES_ENABLE_AUTH", "1")
    c = TestClient(main.app)

    # With auth explicitly enabled, only health and the auth endpoints are reachable.
    assert c.get("/api/deals").status_code == 401
    assert c.get("/api/dashboard").status_code == 401
    assert c.get("/health").status_code == 200
    assert c.get("/health").json()["auth_required"] is True
    assert c.get("/api/auth/status").json() == {"auth_required": True, "authenticated": False}

    assert c.post("/api/auth/login", json={"password": "wrong"}).status_code == 401
    r = c.post("/api/auth/login", json={"password": "BRASS-26"})
    assert r.status_code == 200 and r.json()["ok"] is True
    assert r.cookies.get("pe_session")

    assert c.get("/api/deals").status_code == 200
    assert c.get("/api/auth/status").json()["authenticated"] is True

    c.post("/api/auth/logout")
    assert c.get("/api/deals").status_code == 401


def test_chat_model_failure_returns_502_not_fake_answer(monkeypatch):
    import seed

    seed.seed()

    def boom(**_kwargs):
        raise RuntimeError("Model call failed on the 'eu' tier (llama3.1): connection refused")

    monkeypatch.setattr(main, "route_llm", boom)
    r = client.post("/api/chat", json={"message": "What does the data room say about customer concentration?"})
    assert r.status_code == 502
    assert "Model call failed" in r.json()["detail"]
    logs = client.get("/api/audit-logs?limit=20").json()
    assert any(row["action"] == "chat_error" for row in logs)
