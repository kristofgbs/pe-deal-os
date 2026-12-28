"""Layer 3 — Four agents (Sourcing, DD, IC + red-team, Ops).

Each agent defines a strict ALLOWED_TOOLS set and uses route_llm (Layer 6).
Agents are orchestrated by backend/orchestrator.py which enforces the allowlist.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List, Optional

import config  # noqa: E402
import scoring  # noqa: E402
import tools  # noqa: E402  (same package)
from db import (
    audit_log,
    get_deal,
    get_company,
    get_company_by_kbo,
    get_deal_by_company,
    get_contacts,
    search_documents,
    upsert_deal,
    upsert_company,
    upsert_contact,
    create_approval_action,
    get_portfolio_kpis,
    upsert_portfolio_kpi,
    update_deal_stage,
    approval_exists,
)
from model_router import route_llm

# Pipeline order — an agent may move a deal forward, never backwards.
STAGE_RANK: Dict[str, int] = {
    "sourced": 0,
    "screened": 1,
    "dd": 2,
    "ic": 3,
    "portfolio": 4,
    "passed": 5,
}

# --------------------------------------------------------------------------- #
# tool allowlists per agent
# --------------------------------------------------------------------------- #
AGENT_ALLOWED_TOOLS: Dict[str, set] = {
    "sourcing": {"kbo_search", "nbb_financials", "gazette_events", "web_search", "web_browse", "draft_mail"},
    "dd": {"search_documents"},
    "ic": {"search_documents"},
    "ops": {"get_accounting_kpis", "draft_mail", "sync_crm_status"},
}

AGENT_CLASSIFICATION: Dict[str, str] = {
    "sourcing": "public",
    "dd": "confidential",
    "ic": "confidential",
    "ops": "confidential",
}

AGENT_COMPLEXITY: Dict[str, str] = {
    "sourcing": "simple",
    "dd": "moderate",
    "ic": "hard",
    "ops": "moderate",
}


def _allowed(agent_name: str, tool_name: str) -> bool:
    return tool_name in AGENT_ALLOWED_TOOLS.get(agent_name, set())


def _require_allowed(agent_name: str, tool_name: str) -> None:
    """Hard guard: raise PermissionError when an agent uses a tool outside its allowlist."""
    if not _allowed(agent_name, tool_name):
        raise PermissionError(f"agent '{agent_name}' is not allowed to use tool '{tool_name}'")


def _parse_json_object(answer: str, what: str) -> Dict[str, Any]:
    """Parse a model answer as a JSON object, or fail loudly.

    Invalid model output must surface as an agent error (the orchestrator retries
    and then marks the run failed). It is never replaced by canned findings.
    """
    text = (answer or "").strip()
    if not text.startswith("{"):
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            text = text[start : end + 1]
    try:
        data = json.loads(text)
    except Exception as exc:
        raise RuntimeError(f"Model returned invalid JSON for {what}: {exc}") from exc
    if not isinstance(data, dict):
        raise RuntimeError(
            f"Model returned {type(data).__name__} instead of a JSON object for {what}"
        )
    return data


# =========================================================================== #
# 1. Sourcing agent — public -> cheap
# =========================================================================== #
def run_sourcing(deal_id: Optional[int] = None) -> Dict[str, Any]:
    """Scan Belgian SMEs, score them, upsert deals, queue outreach drafts."""
    trace: Dict[str, Any] = {"steps": []}
    results: List[Dict[str, Any]] = []
    created_count = 0
    outreach_queued = 0

    targets = [
        {
            "name": "Flanders HVAC Group NV",
            "kbo_number": "0876.543.210",
            "sector": "HVAC & Installaties",
            "region": "Vlaanderen",
            "website": "https://flandershvac.be",
            "nace_code": "43220",
            "contact": {"name": "Jan Peeters", "role": "CEO", "email": "jan.peeters@flandershvac.be"},
        },
        {
            "name": "Brussels B2B SaaS NV",
            "kbo_number": "0744.112.233",
            "sector": "Software (B2B SaaS)",
            "region": "Brussels Hoofdstedelijk Gewest",
            "website": "https://brusselsaas.be",
            "nace_code": "62010",
            "contact": {"name": "Sophie Laurent", "role": "CEO", "email": "sophie.laurent@brusselsaas.be"},
        },
        {
            "name": "West-Flanders Food Packaging BV",
            "kbo_number": "0699.881.445",
            "sector": "Food Packaging",
            "region": "West-Vlaanderen",
            "website": "https://westflanderspackaging.be",
            "nace_code": "22220",
            "contact": {"name": "Wouter Van den Berghe", "role": "CEO", "email": "wouter@vfp.be"},
        },
        {
            "name": "Antwerp Logistics NV",
            "kbo_number": "0811.334.556",
            "sector": "Logistics & Transport",
            "region": "Antwerpen",
            "website": "https://antwerplogistics.be",
            "nace_code": "53200",
            "contact": {"name": "Elke Janssens", "role": "COO", "email": "elke.janssens@antwerplogistics.be"},
        },
        {
            "name": "Liège Precision Machining SA",
            "kbo_number": "0722.661.778",
            "sector": "Precision Machining",
            "region": "Luik",
            "website": "https://liegeprecision.be",
            "nace_code": "25620",
            "contact": {"name": "Pierre Dubois", "role": "CEO", "email": "pierre.dubois@liegeprecision.be"},
        },
        {
            "name": "Ghent Solar EPC BV",
            "kbo_number": "0855.224.331",
            "sector": "Solar EPC",
            "region": "Oost-Vlaanderen",
            "website": "https://ghentsolar.be",
            "nace_code": "43210",
            "contact": {"name": "Nele De Smedt", "role": "CEO", "email": "nele@ghentsolar.be"},
        },
        {
            "name": "Leuven Biotech Lab Services NV",
            "kbo_number": "0799.445.112",
            "sector": "Biotech Lab Services",
            "region": "Vlaams-Brabant",
            "website": "https://leuvenbiotech.be",
            "nace_code": "72110",
            "contact": {"name": "Thomas Vercammen", "role": "CSO", "email": "thomas.vercammen@leuvenbiotech.be"},
        },
    ]

    classification = AGENT_CLASSIFICATION["sourcing"]
    complexity = AGENT_COMPLEXITY["sourcing"]

    for t in targets:
        step = {"company": t["name"], "tools": [], "findings": {}}

        # KBO lookup
        if _allowed("sourcing", "kbo_search"):
            kbo = tools.kbo_search(t["name"])
            step["tools"].append("kbo_search")
            step["findings"]["kbo"] = kbo

        # NBB financials
        if _allowed("sourcing", "nbb_financials"):
            nbb = tools.nbb_financials(t["kbo_number"])
            step["tools"].append("nbb_financials")
            step["findings"]["nbb"] = nbb

        # Gazette events
        if _allowed("sourcing", "gazette_events"):
            gaz = tools.gazette_events(t["kbo_number"])
            step["tools"].append("gazette_events")
            step["findings"]["gazette"] = gaz

        # Web search
        if _allowed("sourcing", "web_search"):
            web = tools.web_search(f"{t['name']} Belgium company")
            step["tools"].append("web_search")
            step["findings"]["web"] = web

        # Score via LLM (cheap, public)
        prompt = (
            f"Score this Belgian SME for PE buyout potential (0-100). "
            f"Company: {t['name']}, sector: {t['sector']}, region: {t['region']}. "
            f"Return ONLY a JSON object: {{'score': int, 'thesis_fit': str, 'stage': 'sourced'|'screened'}}."
        )
        llm = route_llm(
            prompt=prompt,
            data_classification=classification,
            task_complexity=complexity,
            agent_name="sourcing",
        )
        step["findings"]["llm_score"] = llm

        score_data = _parse_json_object(llm["answer"], "sourcing score")
        try:
            score = int(score_data["score"])
        except (KeyError, TypeError, ValueError) as exc:
            raise RuntimeError(f"Sourcing score output has no valid 'score': {exc}") from exc
        thesis_fit = str(score_data.get("thesis_fit") or "Solid regional player with recurring revenue.")
        stage = str(score_data.get("stage") or "sourced")
        if stage not in ("sourced", "screened"):
            stage = "sourced"
        score = max(0, min(100, score))

        # upsert company: only enrich new companies. Refreshing an existing one
        # must not overwrite richer analyst data with generic tool output.
        company = get_company_by_kbo(t["kbo_number"])
        if company:
            company_id = company["id"]
        else:
            company_id = upsert_company(
                name=t["name"],
                kbo_number=t["kbo_number"],
                sector=t["sector"],
                region=t["region"],
                website=t["website"],
                nace_code=t["nace_code"],
                revenue_eur=nbb.get("revenue_eur") if (nbb := step["findings"].get("nbb")) else None,
                ebitda_eur=nbb.get("ebitda_eur") if (nbb := step["findings"].get("nbb")) else None,
                net_income_eur=nbb.get("net_income_eur") if (nbb := step["findings"].get("nbb")) else None,
                debt_eur=nbb.get("debt_eur") if (nbb := step["findings"].get("nbb")) else None,
                gazette_notes=gaz if (gaz := step["findings"].get("gazette")) else {},
            )

        # upsert deal: existing deals keep their stage (moves forward only),
        # analyst score, notes and DD/IC memos across sourcing re-runs.
        existing = get_deal_by_company(company_id)
        if existing:
            stage = (
                existing["stage"]
                if STAGE_RANK.get(existing["stage"], 0) >= STAGE_RANK.get(stage, 0)
                else stage
            )
            deal_id_new = upsert_deal(
                company_id=company_id,
                stage=stage,
                score=existing["score"],
                thesis_fit=existing.get("thesis_fit") or thesis_fit,
                owner_notes=existing.get("owner_notes"),
                dd_findings=existing.get("dd_findings") or {},
                ic_memo=existing.get("ic_memo") or {},
                ic_redteam=existing.get("ic_redteam") or {},
            )
            score = existing["score"]
            thesis_fit = existing.get("thesis_fit") or thesis_fit
            stage = existing["stage"]
            created = False
        else:
            deal_id_new = upsert_deal(
                company_id=company_id,
                stage=stage,
                score=score,
                thesis_fit=thesis_fit,
                owner_notes=(
                    f"Sourced by sourcing agent. NBB EBITDA "
                    f"{nbb.get('ebitda_eur') if (nbb := step['findings'].get('nbb')) else 'n/a'} EUR."
                ),
            )
            created = True
            created_count += 1

        # contact (idempotent — never duplicates on re-run)
        upsert_contact(
            company_id=company_id,
            name=t["contact"]["name"],
            role=t["contact"]["role"],
            email=t["contact"]["email"],
        )

        # queue outreach email draft in the Approval Inbox.
        # Rules: never email a company already in the portfolio / passed, and
        # never queue a second outreach to the same contact for the same deal.
        if stage in ("portfolio", "passed"):
            draft: Dict[str, Any] = {
                "status": "skipped",
                "reason": f"company is already in the {stage} stage — no investment outreach",
            }
        elif approval_exists(
            deal_id_new,
            "send_mail",
            t["contact"]["email"],
            agent_name="sourcing",
        ):
            draft = {
                "status": "skipped",
                "reason": "outreach already queued for this contact",
            }
        else:
            draft = tools.draft_mail(
                to=t["contact"]["email"],
                subject=f"Introductory call — {t['name']}",
                body=(
                    f"Dear {t['contact']['name']},\n\n"
                    f"We are exploring a potential investment in {t['name']} and would welcome "
                    f"a short introductory call to learn more about the business and its owners.\n\n"
                    f"Would you be open to a 20-minute call next week?\n\n"
                    f"Kind regards,\nPraes"
                ),
                deal_id=deal_id_new,
                agent_name="sourcing",
                sensitivity="public",
                # stable per company, so a re-run or a re-created deal reuses the same draft
                idempotency_key=f"outreach:{t['kbo_number']}",
                reasoning=(
                    f"Outreach draft created by sourcing after public-data screening "
                    f"(score {score}/100)."
                ),
            )
            outreach_queued += 1
        step["outreach"] = draft

        trace["steps"].append(step)
        results.append(
            {
                "deal_id": deal_id_new,
                "company": t["name"],
                "score": score,
                "stage": stage,
                "thesis_fit": thesis_fit,
                "approval_queued": draft,
                "created": created,
            }
        )

    audit_log(
        actor="sourcing",
        action="run_sourcing",
        sensitivity=classification,
        model_tier="cheap",
        details={
            "targets_scanned": len(targets),
            "deals_created": created_count,
            "deals_refreshed": len(results) - created_count,
            "outreach_queued": outreach_queued,
            "outreach_skipped": len(results) - outreach_queued,
        },
    )
    return {"agent": "sourcing", "trace": trace, "results": results}


# =========================================================================== #
# 2. DD agent — confidential -> eu
# =========================================================================== #
def run_dd(deal_id: int) -> Dict[str, Any]:
    """Quality-of-earnings review from data-room chunks with citations."""
    deal = get_deal(deal_id)
    if not deal:
        raise ValueError(f"deal {deal_id} not found")

    trace: Dict[str, Any] = {"steps": []}

    classification = AGENT_CLASSIFICATION["dd"]
    complexity = AGENT_COMPLEXITY["dd"]

    # Search the deal's data room. DD is grounded: without source documents it
    # refuses to run instead of inventing findings.
    query = "revenue concentration add-backs EBITDA bridge working capital missing documents"
    chunks = search_documents(query, deal_id=deal_id, top_k=8)
    if not chunks:
        raise ValueError(
            f"no documents in the data room for deal {deal_id} — upload data-room files before running DD"
        )

    citations = [c["citation"] for c in chunks]
    # Full chunk text (no truncation): the model must read every retrieved passage.
    context = "\n\n".join(f"[{c['citation']}] {c['content']}" for c in chunks)

    prompt = (
        f"You are a private-equity due-diligence analyst. Build a Quality-of-Earnings (QoE) "
        f"findings JSON for deal {deal_id} ('{deal['company_name']}').\n\n"
        f"Use ONLY the provided data-room chunks (citations like [file#idx]). "
        f"Return a JSON object with keys: revenue_concentration, add_backs, ebitda_bridge, "
        f"working_capital_flags, missing_docs, overall_assessment. Each value should be a "
        f"short string or array. Reference citations inline.\n\n"
        f"DATA ROOM:\n{context}"
    )
    llm = route_llm(
        prompt=prompt,
        data_classification=classification,
        task_complexity=complexity,
        agent_name="dd",
        deal_id=deal_id,
    )

    # Invalid model output raises (-> retry -> failed run), never canned findings.
    findings = _parse_json_object(llm["answer"], "DD findings")
    findings["_citations"] = citations
    findings["_model_tier"] = llm["tier"]
    findings["_mock"] = llm.get("mock_mode")

    # moving to DD never pulls an IC / portfolio deal backwards
    new_stage = (
        "dd" if STAGE_RANK.get(deal["stage"], 0) < STAGE_RANK["dd"] else deal["stage"]
    )
    upsert_deal(
        company_id=deal["company_id"],
        stage=new_stage,
        score=deal["score"],
        thesis_fit=deal.get("thesis_fit"),
        owner_notes=deal.get("owner_notes"),
        dd_findings=findings,
        # keep any existing IC memo / red-team critique when DD is re-run
        ic_memo=deal.get("ic_memo") or {},
        ic_redteam=deal.get("ic_redteam") or {},
    )
    update_deal_stage(deal_id, new_stage)

    trace["steps"].append(
        {
            "tool": "search_documents",
            "chunks_found": len(chunks),
            "citations": citations,
            "llm": {"tier": llm["tier"], "mock": llm.get("mock_mode")},
        }
    )

    audit_log(
        actor="dd",
        action="run_dd",
        deal_id=deal_id,
        sensitivity=classification,
        model_tier=llm["tier"],
        details={"chunks_found": len(chunks), "citations": citations, "policy_fallback": llm.get("policy_fallback")},
    )
    return {"agent": "dd", "deal_id": deal_id, "dd_findings": findings, "trace": trace}


# =========================================================================== #
# 3. IC agent — confidential -> eu (frontier only if approved)
# =========================================================================== #
def run_ic(deal_id: int) -> Dict[str, Any]:
    """Investment Committee memo + adversarial red-team critique."""
    deal = get_deal(deal_id)
    if not deal:
        raise ValueError(f"deal {deal_id} not found")

    trace: Dict[str, Any] = {"steps": []}

    classification = AGENT_CLASSIFICATION["ic"]
    complexity = AGENT_COMPLEXITY["ic"]  # hard -> frontier candidate

    # gather context: deal + dd findings + the data room itself
    dd = deal.get("dd_findings") or {}
    company = get_company(deal["company_id"]) or {}
    contacts = get_contacts(deal["company_id"])

    # The IC memo must be grounded in the data room, so read the documents here
    # (not just the DD summary). Full chunk text, with citations.
    doc_query = (
        f"{deal['company_name']} {company.get('sector') or ''} revenue EBITDA customers "
        f"contracts working capital risks add-backs receivables inventory"
    )
    chunks = search_documents(doc_query, deal_id=deal_id, top_k=6)
    citations = [c["citation"] for c in chunks]
    if chunks:
        doc_context = "\n\n".join(f"[{c['citation']}] {c['content']}" for c in chunks)
    else:
        doc_context = "No data-room documents are available for this deal."

    prompt = (
        f"You are a senior PE investment professional. Write an Investment Committee "
        f"memo JSON for deal {deal_id} ('{deal['company_name']}').\n\n"
        f"Company: {company.get('name')}, sector: {company.get('sector')}, region: {company.get('region')}, "
        f"KBO: {company.get('kbo_number')}. Revenue: {company.get('revenue_eur')} EUR, "
        f"EBITDA: {company.get('ebitda_eur')} EUR.\n"
        f"DD findings: {json.dumps(dd, ensure_ascii=False)}\n\n"
        f"DATA ROOM (read in full; cite sources inline as [file#idx]):\n{doc_context}\n\n"
        f"Return a JSON object with keys: summary, market_and_thesis, financials_qoe, "
        f"valuation, risks, open_questions. Keep each value concise and ground the memo "
        f"in the data-room passages above.\n"
        f"Confidential — EU model tier only."
    )
    llm_memo = route_llm(
        prompt=prompt,
        data_classification=classification,
        task_complexity=complexity,
        agent_name="ic",
        deal_id=deal_id,
    )

    # Invalid model output raises (-> retry -> failed run), never canned memos.
    memo = _parse_json_object(llm_memo["answer"], "IC memo")
    memo["_model_tier"] = llm_memo["tier"]
    memo["_mock"] = llm_memo.get("mock_mode")
    memo["_citations"] = citations

    # --- adversarial red-team pass ------------------------------------- #
    cite_line = ", ".join(f"[{c}]" for c in citations) or "none"
    redteam_prompt = (
        f"You are a red-team investment critic. Attack the following IC memo for "
        f"deal {deal_id}. Be adversarial and rigorous. Return JSON with keys: "
        f"critique, dealbreakers, missing_data, recommendation ('approve'|'conditional'|'reject').\n\n"
        f"DATA ROOM CITATIONS USED BY THE MEMO: {cite_line}\n\n"
        f"IC MEMO:\n{json.dumps(memo, ensure_ascii=False)}"
    )
    llm_red = route_llm(
        prompt=redteam_prompt,
        data_classification=classification,
        task_complexity=complexity,
        agent_name="ic-redteam",
        deal_id=deal_id,
    )
    redteam = _parse_json_object(llm_red["answer"], "red-team critique")
    redteam["_model_tier"] = llm_red["tier"]
    redteam["_mock"] = llm_red.get("mock_mode")
    redteam["_citations"] = citations

    new_stage = (
        "ic" if STAGE_RANK.get(deal["stage"], 0) < STAGE_RANK["ic"] else deal["stage"]
    )
    upsert_deal(
        company_id=deal["company_id"],
        stage=new_stage,
        score=deal["score"],
        thesis_fit=deal.get("thesis_fit"),
        owner_notes=deal.get("owner_notes"),
        dd_findings=dd,
        ic_memo=memo,
        ic_redteam=redteam,
    )
    update_deal_stage(deal_id, new_stage)

    trace["steps"].append(
        {
            "tool": "search_documents",
            "chunks_found": len(chunks),
            "citations": citations,
            "memo_tier": llm_memo["tier"],
            "memo_mock": llm_memo.get("mock_mode"),
            "redteam_tier": llm_red["tier"],
            "redteam_mock": llm_red.get("mock_mode"),
            "policy_fallback_memo": llm_memo.get("policy_fallback"),
            "policy_fallback_redteam": llm_red.get("policy_fallback"),
        }
    )

    audit_log(
        actor="ic",
        action="run_ic",
        deal_id=deal_id,
        sensitivity=classification,
        model_tier=llm_memo["tier"],
        details={
            "memo": memo,
            "redteam": redteam,
            "documents_reviewed": len(chunks),
            "citations": citations,
            "policy_fallback": llm_memo.get("policy_fallback") or llm_red.get("policy_fallback"),
        },
    )
    return {
        "agent": "ic",
        "deal_id": deal_id,
        "ic_memo": memo,
        "ic_redteam": redteam,
        "trace": trace,
    }


# =========================================================================== #
# 4. Ops agent — confidential -> eu
# =========================================================================== #
def run_ops(deal_id: Optional[int] = None) -> Dict[str, Any]:
    """Check portfolio KPIs vs budget, flag variances, queue follow-ups."""
    trace: Dict[str, Any] = {"steps": []}

    classification = AGENT_CLASSIFICATION["ops"]
    complexity = AGENT_COMPLEXITY["ops"]

    kpis = get_portfolio_kpis(deal_id=deal_id) if deal_id else get_portfolio_kpis()
    alerts: List[Dict[str, Any]] = []

    for kpi in kpis:
        step = {"deal_id": kpi["deal_id"], "company": kpi.get("company_name"), "kpi": kpi}
        ebitda_actual = kpi["ebitda_actual"]
        ebitda_budget = kpi["ebitda_budget"]
        variance_pct = None
        alert = False
        if ebitda_actual is not None and ebitda_budget:
            variance_pct = round((ebitda_actual - ebitda_budget) / abs(ebitda_budget) * 100, 1)
            step["variance_pct"] = variance_pct
            alert = variance_pct < -15
            # Persist the outcome of this check, so the dashboard's "Portfolio
            # alerts" count and the KPI status column always reflect the latest run.
            upsert_portfolio_kpi(
                deal_id=kpi["deal_id"],
                month=kpi["month"],
                revenue_actual=kpi["revenue_actual"],
                revenue_budget=kpi["revenue_budget"],
                ebitda_actual=ebitda_actual,
                ebitda_budget=ebitda_budget,
                cash_eur=kpi["cash_eur"],
                alert_flag=1 if alert else 0,
            )
            if alert:
                alerts.append(
                    {
                        "deal_id": kpi["deal_id"],
                        "company": kpi.get("company_name"),
                        "month": kpi["month"],
                        "ebitda_actual": ebitda_actual,
                        "ebitda_budget": ebitda_budget,
                        "variance_pct": variance_pct,
                        "severity": "high" if variance_pct < -25 else "medium",
                    }
                )
        step["alert"] = alert
        trace["steps"].append(step)

    # LLM board summary (eu, confidential)
    prompt = (
        f"Write a one-paragraph board summary of the latest portfolio KPI check. "
        f"Alerts found: {json.dumps(alerts, ensure_ascii=False)}. "
        f"Return plain text, concise, executive tone."
    )
    llm = route_llm(
        prompt=prompt,
        data_classification=classification,
        task_complexity=complexity,
        agent_name="ops",
    )

    trace["steps"].append(
        {
            "board_summary": llm["answer"],
            "tier": llm["tier"],
            "alerts_count": len(alerts),
        }
    )

    # queue follow-up email / CRM actions for alerted deals (approval-gated)
    for alert in alerts:
        deal_row = get_deal(alert["deal_id"])
        company = get_company(deal_row["company_id"]) if deal_row else None
        contacts = get_contacts(company["id"]) if company else []
        contact = contacts[0] if contacts else {}
        contact_email = contact.get("email")
        month_label = datetime.strptime(alert["month"], "%Y-%m").strftime("%B %Y")
        actual = f"{alert['ebitda_actual']:,.0f}"
        budget = f"{alert['ebitda_budget']:,.0f}"
        greeting = f"Dear {contact['name']}," if contact.get("name") else "Dear team,"
        if contact_email:
            tools.draft_mail(
                to=contact_email,
                subject=f"{month_label} KPI review — {alert['company']}",
                body=(
                    f"{greeting}\n\n"
                    f"Our {month_label} portfolio review shows EBITDA of EUR {actual} for "
                    f"{alert['company']}, against a budget of EUR {budget} "
                    f"({alert['variance_pct']:+.1f}%).\n\n"
                    f"Could we schedule a short call this week to walk through the variance "
                    f"and agree on next steps?\n\n"
                    f"Kind regards,\nPraes"
                ),
                deal_id=alert["deal_id"],
                agent_name="ops",
                sensitivity="confidential",
                # deterministic per deal/month: re-running Ops never duplicates the request
                idempotency_key=f"ops:alert:mail:{alert['deal_id']}:{alert['month']}",
                reasoning=(
                    f"EBITDA {alert['variance_pct']:+.1f}% vs budget in {month_label}; "
                    f"ops drafted a follow-up email after the KPI review."
                ),
            )
        tools.sync_crm_status(
            deal_id=alert["deal_id"],
            stage="portfolio",
            agent_name="ops",
            sensitivity="confidential",
            idempotency_key=f"ops:alert:crm:{alert['deal_id']}:{alert['month']}",
            reasoning=(
                f"Ops flagged {alert['company']} for portfolio review in the CRM after the "
                f"{month_label} EBITDA alert."
            ),
        )

    audit_log(
        actor="ops",
        action="run_ops",
        sensitivity=classification,
        model_tier=llm["tier"],
        details={"alerts": alerts, "kpis_checked": len(kpis)},
    )
    return {
        "agent": "ops",
        "alerts": alerts,
        "board_summary": llm["answer"],
        "trace": trace,
    }


# =========================================================================== #
# 5. Public Praes radar report — grounded prose only (data_classification=public)
# =========================================================================== #
_PUBLIC_REPORT_FIELDS = (
    "executive_summary",
    "investment_thesis",
    "financial_commentary",
    "red_team_critique",
    "diligence_checklist",
    "valuation_discussion_points",
    "verdict_label",
)


def _verdict_label(score_total: int, red_flags: List[Dict[str, Any]], lang: str) -> str:
    labels = config.VERDICT_LABELS.get(lang, config.VERDICT_LABELS["nl"])
    has_high = any(f.get("severity") == "high" for f in red_flags)
    if has_high:
        return labels[2]
    if score_total >= 65:
        return labels[0]
    return labels[1]


def _mock_public_report(
    company: Dict[str, Any],
    metrics: Dict[str, Any],
    red_flags: List[Dict[str, Any]],
    lang: str,
) -> Dict[str, Any]:
    """Deterministic prose built ONLY from numbers computed in scoring.py."""
    nl = lang == "nl"
    latest = metrics.get("latest") or {}
    year = latest.get("year")
    name = company.get("name") or ""
    score = scoring.acquisition_score(company, metrics, red_flags)
    labels = config.VERDICT_LABELS.get(lang, config.VERDICT_LABELS["nl"])

    turnover = latest.get("turnover_eur")
    net = latest.get("net_income_eur")
    equity = latest.get("equity_eur")
    margin = latest.get("net_margin_pct")
    solv = latest.get("solvency_pct")
    ebitda = latest.get("ebitda_proxy_eur")
    age = company.get("years_active")
    flags_local = scoring.localize_red_flags(red_flags, lang)
    flag_titles = [f["title"] for f in flags_local]

    def eur(v):
        return scoring.fmt_eur(v, lang)

    def pct(v):
        return scoring.fmt_pct(v, lang)

    # --- executive summary ---
    if nl:
        if turnover is not None and net is not None:
            s1 = (f"{name} realiseerde in boekjaar {year} een omzet van {eur(turnover)} en een nettoresultaat "
                  f"van {eur(net)}" + (f" (nettomarge {pct(margin)})." if margin is not None else "."))
        elif net is not None:
            s1 = (f"{name} heeft voor boekjaar {year} geen omzet bekendgemaakt (verkort of microschema); "
                  f"het nettoresultaat bedroeg {eur(net)}.")
        else:
            s1 = f"Voor {name} zijn voor boekjaar {year} geen bruikbare resultaatscijfers beschikbaar."
        if equity is not None:
            s2 = ("Het eigen vermogen bedraagt " + eur(equity)
                  + (f" ({pct(solv)} solvabiliteit)." if solv is not None else "."))
        else:
            s2 = "Het eigen vermogen is niet bekendgemaakt."
        if flag_titles:
            s3 = ("De belangrijkste aandachtspunten zijn: " + "; ".join(flag_titles).lower() + ".")
        else:
            s3 = "De jaarrekening vertoont geen materiële rode vlaggen volgens de deterministische checklist."
        summary = " ".join([s1, s2, s3])
    else:
        if turnover is not None and net is not None:
            s1 = (f"{name} reported turnover of {eur(turnover)} for FY {year} and a net result of {eur(net)}"
                  + (f" (net margin {pct(margin)})." if margin is not None else "."))
        elif net is not None:
            s1 = (f"{name} did not disclose turnover for FY {year} (abbreviated/micro schema); "
                  f"the net result was {eur(net)}.")
        else:
            s1 = f"No usable result figures are available for {name} for FY {year}."
        if equity is not None:
            s2 = ("Equity stands at " + eur(equity)
                  + (f" ({pct(solv)} solvency)." if solv is not None else "."))
        else:
            s2 = "Equity was not disclosed."
        if flag_titles:
            s3 = "Key points of attention: " + "; ".join(flag_titles).lower() + "."
        else:
            s3 = "The annual accounts show no material red flags under the deterministic checklist."
        summary = " ".join([s1, s2, s3])

    # --- investment thesis (3-5 grounded bullets) ---
    thesis: List[str] = []
    if net is not None and net > 0:
        thesis.append(
            f"Winstgevend in boekjaar {year} met een nettoresultaat van {eur(net)}."
            if nl else f"Profitable in FY {year} with a net result of {eur(net)}."
        )
    elif net is not None:
        thesis.append(
            f"Het nettoresultaat van {eur(net)} in boekjaar {year} maakt een herstelplan de eerste toets."
            if nl else f"The net result of {eur(net)} in FY {year} makes a recovery plan the first test."
        )
    if equity is not None and equity > 0:
        thesis.append(
            (f"Eigen vermogen van {eur(equity)}" + (f" ({pct(solv)} solvabiliteit)" if solv is not None else "") + " geeft een buffer.")
            if nl else (f"Equity of {eur(equity)}" + (f" ({pct(solv)} solvency)" if solv is not None else "") + " provides a buffer.")
        )
    elif equity is not None:
        thesis.append(
            f"Het eigen vermogen is negatief ({eur(equity)}); herkapitalisatie is een voorwaarde."
            if nl else f"Equity is negative ({eur(equity)}); recapitalisation is a precondition."
        )
    if turnover is not None:
        thesis.append(
            f"Omzetbasis van {eur(turnover)} in boekjaar {year} als vertrekpunt voor verdere analyse."
            if nl else f"Turnover base of {eur(turnover)} in FY {year} as a starting point for further analysis."
        )
    if age is not None:
        thesis.append(
            f"Onderneming is {age} jaar actief."
            if nl else f"Company has been active for {age} years."
        )
    if ebitda is not None and ebitda > 0:
        thesis.append(
            f"EBITDA-proxy (bedrijfsresultaat + afschrijvingen) van {eur(ebitda)} in boekjaar {year}."
            if nl else f"EBITDA proxy (operating profit + depreciation) of {eur(ebitda)} in FY {year}."
        )
    while len(thesis) < 3:
        thesis.append(
            "Vraag de volledige jaarrekening op om de ontbrekende cijfers te beoordelen."
            if nl else "Request the full annual accounts to assess the missing figures."
        )
    thesis = thesis[:4]

    # --- financial commentary ---
    parts: List[str] = []
    growth = latest.get("net_income_growth_yoy_pct")
    to_growth = latest.get("turnover_growth_yoy_pct")
    if nl:
        if turnover is not None:
            base = f"De omzet bedroeg {eur(turnover)} in boekjaar {year}"
            if to_growth is not None:
                base += f", een evolutie van {pct(to_growth)} tegenover het voorgaande jaar"
            parts.append(base + ".")
        if net is not None:
            base = f"Het nettoresultaat kwam op {eur(net)}"
            if growth is not None:
                base += f" ({pct(growth)} jaar-op-jaar)"
            parts.append(base + ".")
        cr = latest.get("current_ratio")
        if cr is not None:
            parts.append(f"De current ratio bedraagt {str(cr).replace('.', ',')}, wat wijst op "
                         + ("voldoende" if cr >= 1.2 else ("nipte" if cr >= 1.0 else "krappe")) + " liquiditeit.")
        if latest.get("net_debt_proxy_eur") is not None:
            nd = latest.get("net_debt_proxy_eur")
            parts.append(f"De netto schuldpositie (proxy) bedraagt {eur(nd)}.")
        if len(parts) < 2:
            parts.append("Niet alle kerncijfers zijn bekendgemaakt; de analyse is beperkt tot de neergelegde rubrieken.")
    else:
        if turnover is not None:
            base = f"Turnover was {eur(turnover)} in FY {year}"
            if to_growth is not None:
                base += f", a change of {pct(to_growth)} versus the prior year"
            parts.append(base + ".")
        if net is not None:
            base = f"Net profit came in at {eur(net)}"
            if growth is not None:
                base += f" ({pct(growth)} year on year)"
            parts.append(base + ".")
        cr = latest.get("current_ratio")
        if cr is not None:
            parts.append(f"The current ratio is {cr}, indicating "
                         + ("adequate" if cr >= 1.2 else ("tight" if cr >= 1.0 else "strained")) + " liquidity.")
        if latest.get("net_debt_proxy_eur") is not None:
            nd = latest.get("net_debt_proxy_eur")
            parts.append(f"The net debt position (proxy) is {eur(nd)}.")
        if len(parts) < 2:
            parts.append("Not all key figures were disclosed; the analysis is limited to the filed rubrics.")
    financial_commentary = " ".join(parts)

    # --- red-team critique ---
    if nl:
        if flags_local:
            evidence = " ".join(f"{f['title']}: {f['evidence']}" for f in flags_local[:2])
            red = ("De optimistische lezing hierboven houdt onvoldoende rekening met de vastgestelde signalen. "
                   + evidence +
                   " Bovendien zijn de cijfers historisch, niet gecontroleerd door de koper en zonder zicht op klantenconcentratie,"
                   " huurverplichtingen of afhankelijkheid van de zaakvoerder. Toets deze punten vóór waardering.")
        else:
            red = ("Er zijn geen materiële rode vlaggen in de neergelegde cijfers, maar dat is geen vrijbrief: "
                   "de jaarrekening geeft geen zicht op klantenconcentratie, terugkerende omzet, huurverplichtingen of "
                   "afhankelijkheid van de zaakvoerder. De cijfers zijn historisch en niet gecontroleerd door de koper.")
    else:
        if flags_local:
            evidence = " ".join(f"{f['title']}: {f['evidence']}" for f in flags_local[:2])
            red = ("The optimistic reading above does not sufficiently weigh the detected signals. "
                   + evidence +
                   " In addition, the figures are historical, not audited for the buyer, and give no view on customer concentration,"
                   " lease obligations or owner-manager dependence. Test these points before valuation.")
        else:
            red = ("There are no material red flags in the filed figures, but that is no free pass: "
                   "the accounts give no view on customer concentration, recurring revenue, lease obligations or "
                   "owner-manager dependence. The figures are historical and not audited for the buyer.")
    red_team_critique = red

    # --- diligence checklist (5-8) ---
    checklist = scoring.generate_diligence_questions(red_flags, lang)
    extra = [
        "Vraag de volledige jaarrekening en de grootste klantencontracten op." if nl else "Request the full annual accounts and the largest customer contracts.",
        "Bevestig de nettoschuldpositie per laatste maand met bankuittreksels." if nl else "Confirm the net debt position as of the latest month with bank statements.",
        "Onderzoek de aandeelhoudersstructuur en lopende geschillen." if nl else "Review the shareholder structure and any pending disputes.",
    ]
    for x in extra:
        if len(checklist) >= 8:
            break
        if x not in checklist:
            checklist.append(x)
    checklist = checklist[:8]
    while len(checklist) < 5:
        checklist.append(extra[-1])
        if len(checklist) >= 5:
            break
    # keep order unique
    checklist = list(dict.fromkeys(checklist))[:8]

    # --- valuation discussion points (qualitative, grounded) ---
    valuation: List[str] = []
    if nl:
        valuation.append("Waardebepaling steunt op de kwaliteit en herhaalbaarheid van de winst; vraag naar het aandeel recurrente omzet.")
        if ebitda is not None:
            valuation.append(f"De beschikbare EBITDA-proxy van {eur(ebitda)} in boekjaar {year} is een startpunt, geen genormaliseerde winst; eenmalige posten moeten blijken uit de volledige stukken.")
        else:
            valuation.append("Een EBITDA-proxy is niet berekenbaar uit de gepubliceerde rubrieken; vertrek van de genormaliseerde winst na due diligence.")
        valuation.append("Werkkapitaal, onderhoudsinvesteringen en klantconcentratie wegen zwaarder door dan de taille alleen; kwantificeer ze vóór een bod.")
        if latest.get("net_debt_proxy_eur") is not None:
            valuation.append(f"Houd bij de ondernemingswaarde rekening met de netto schuldpositie (proxy) van {eur(latest.get('net_debt_proxy_eur'))} per einde boekjaar {year}.")
    else:
        valuation.append("Valuation relies on the quality and repeatability of earnings; ask for the share of recurring revenue.")
        if ebitda is not None:
            valuation.append(f"The available EBITDA proxy of {eur(ebitda)} in FY {year} is a starting point, not normalised earnings; one-off items must be evidenced in the full filings.")
        else:
            valuation.append("An EBITDA proxy cannot be computed from the published rubrics; start from normalised earnings after due diligence.")
        valuation.append("Working capital, maintenance capex and customer concentration matter more than size alone; quantify them before an offer.")
        if latest.get("net_debt_proxy_eur") is not None:
            valuation.append(f"When deriving enterprise value, account for the net debt position (proxy) of {eur(latest.get('net_debt_proxy_eur'))} at FY {year} year-end.")
    valuation = valuation[:5]

    verdict = _verdict_label(score["total"], red_flags, lang)
    if verdict not in labels:
        verdict = labels[1]

    return {
        "executive_summary": summary,
        "investment_thesis": thesis,
        "financial_commentary": financial_commentary,
        "red_team_critique": red_team_critique,
        "diligence_checklist": checklist,
        "valuation_discussion_points": valuation,
        "verdict_label": verdict,
    }


_PUBLIC_SYSTEM_PROMPT = (
    "You are a careful private-equity analyst writing a public-data briefing for Belgian SMEs. "
    "You may ONLY explain the facts supplied. Never invent, estimate or round to a different euro amount, "
    "percentage or year: every euro amount, percentage and year you write MUST literally appear in the FACTS JSON. "
    "Do not claim valuation multiples as facts. Reply with a single JSON object and nothing else."
)


def _public_report_prompt(company: Dict[str, Any], metrics: Dict[str, Any], red_flags: List[Dict[str, Any]], lang: str) -> str:
    lang_name = "Dutch (nl-BE)" if lang == "nl" else "English (en)"
    labels = config.VERDICT_LABELS.get(lang, config.VERDICT_LABELS["nl"])
    facts = {
        "company": {
            "name": company.get("name"),
            "enterprise_number": company.get("formatted_number"),
            "region": company.get("region"),
            "nace_codes": company.get("nace_codes"),
            "start_date": company.get("start_date"),
            "years_active": company.get("years_active"),
            "company_size_category": company.get("company_size_category"),
            "financial_years": company.get("financial_years"),
        },
        "metrics": metrics,
        "red_flags": scoring.localize_red_flags(red_flags, lang),
        "diligence_questions": scoring.generate_diligence_questions(red_flags, lang),
    }
    return (
        f"Write the public IC one-pager in {lang_name}. Use ONLY the FACTS JSON below.\n"
        f"Rules:\n"
        f"- Never invent any euro amount, percentage, date or year; reuse exact values from FACTS (formatted as € in prose).\n"
        f"- investment_thesis: 3 to 5 bullets; diligence_checklist: 5 to 8 concrete questions grounded in the red flags "
        f"(use the provided diligence_questions as basis); valuation_discussion_points: 2 to 5 qualitative drivers only.\n"
        f"- verdict_label MUST be exactly one of: {json.dumps(labels, ensure_ascii=False)}.\n"
        f"- Mention explicitly when data is unavailable (abbreviated/micro schema, missing figures).\n"
        f"- Be direct, no hype, no filler.\n\n"
        f"Return JSON with exactly these keys: executive_summary (string), investment_thesis (array of strings), "
        f"financial_commentary (string), red_team_critique (string, adversarial downside case), "
        f"diligence_checklist (array of strings), valuation_discussion_points (array of strings), verdict_label (string).\n\n"
        f"FACTS:\n{json.dumps(facts, ensure_ascii=False, default=str)}"
    )


def generate_public_ic_report(
    company: Dict[str, Any],
    metrics: Dict[str, Any],
    red_flags: List[Dict[str, Any]],
    lang: str = "nl",
) -> Dict[str, Any]:
    """Grounded public report: Python facts + LLM prose (validated) or deterministic mock prose.

    Live mode never falls back to canned prose: a failed call or a report that
    still fails the grounding check after one retry raises RuntimeError.
    """
    lang = "en" if lang == "en" else "nl"
    if config.public_report_writer() == "deterministic":
        report = _mock_public_report(company, metrics, red_flags, lang)
        issues = scoring.validate_report_grounding(report, company, metrics, red_flags, lang)
        if issues:
            audit_log(
                actor="public-radar-report",
                action="public_report_rejected",
                sensitivity="public",
                details={"enterprise_number": company.get("enterprise_number"), "issues": issues[:10], "lang": lang, "writer": "deterministic"},
            )
            raise RuntimeError(
                "Deterministic public report failed grounding validation: " + "; ".join(issues[:5])
            )
        report["_model_tier"] = "deterministic"
        report["_model"] = "rules-only"
        report["_mock_mode"] = False
        report["_policy_fallback"] = None
        report["_writer"] = "deterministic"
        audit_log(
            actor="public-radar-report",
            action="public_report_written",
            sensitivity="public",
            details={"enterprise_number": company.get("enterprise_number"), "writer": "deterministic", "lang": lang},
        )
        return report
    mock_hint = json.dumps(_mock_public_report(company, metrics, red_flags, lang), ensure_ascii=False)
    base_prompt = _public_report_prompt(company, metrics, red_flags, lang)

    attempts = 2
    prompt = base_prompt
    last_issues: List[str] = []
    llm: Dict[str, Any] = {}
    for attempt in range(1, attempts + 1):
        llm = route_llm(
            prompt=prompt,
            data_classification="public",
            task_complexity="moderate",
            agent_name="public-radar-report",
            mock_hint=mock_hint,
        )
        answer = llm.get("answer") or ""
        try:
            report = _parse_json_object(answer, "public IC report")
        except Exception as exc:
            last_issues = [str(exc)]
            if llm.get("mock_mode"):
                break
            prompt = (
                base_prompt
                + f"\n\nYour previous answer was REJECTED: {exc}. Return ONLY a valid JSON object with the required keys."
            )
            continue

        issues = scoring.validate_report_grounding(report, company, metrics, red_flags, lang)
        if not issues:
            report["_model_tier"] = llm.get("tier")
            report["_model"] = llm.get("model")
            report["_mock_mode"] = bool(llm.get("mock_mode"))
            report["_policy_fallback"] = llm.get("policy_fallback")
            report["_writer"] = "llm"
            return report

        last_issues = issues
        if llm.get("mock_mode"):
            break
        prompt = (
            base_prompt
            + "\n\nYour previous answer was REJECTED by the grounding check: "
            + "; ".join(issues[:8])
            + ". Rewrite the JSON using ONLY numbers that appear in FACTS."
        )

    audit_log(
        actor="public-radar-report",
        action="public_report_rejected",
        sensitivity="public",
        details={"enterprise_number": company.get("enterprise_number"), "issues": last_issues[:10], "lang": lang},
    )
    if llm.get("mock_mode"):
        # A defect in the deterministic mock builder itself: surface it, never hide it.
        raise RuntimeError(
            "Public report failed validation in mock mode: " + "; ".join(last_issues[:5])
        )
    raise RuntimeError(
        "Public report failed grounding validation after retry: " + "; ".join(last_issues[:5])
    )
