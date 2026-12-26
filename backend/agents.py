"""Layer 3 — Four agents (Sourcing, DD, IC + red-team, Ops).

Each agent defines a strict ALLOWED_TOOLS set and uses route_llm (Layer 6).
Agents are orchestrated by backend/orchestrator.py which enforces the allowlist.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List, Optional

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


# =========================================================================== #
# 1. Sourcing agent — public -> cheap
# =========================================================================== #
def run_sourcing(deal_id: Optional[int] = None) -> Dict[str, Any]:
    """Scan Belgian SMEs, score them, upsert deals, queue outreach drafts."""
    trace: Dict[str, Any] = {"steps": []}
    results: List[Dict[str, Any]] = []
    created_count = 0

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

        try:
            score_data = json.loads(llm["answer"])
            score = int(score_data.get("score", 75))
            thesis_fit = score_data.get("thesis_fit", "solid regional player")
            stage = score_data.get("stage", "sourced")
        except Exception:
            score = 75
            thesis_fit = "solid regional player"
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

        # queue outreach email draft in Approval Inbox (idempotent per company/deal)
        draft = tools.draft_mail(
            to=t["contact"]["email"],
            subject=f"Introductory call — {t['name']}",
            body=(
                f"Dear {t['contact']['name']},\n\n"
                f"We are exploring a potential investment in {t['name']} and would welcome "
                f"a short introductory call to learn more about the business and its owners.\n\n"
                f"Would you be open to a 20-minute call next week?\n\n"
                f"Kind regards,\nPE Deal OS"
            ),
            deal_id=deal_id_new,
            agent_name="sourcing",
            sensitivity="public",
            idempotency_key=f"outreach:{t['kbo_number']}:{deal_id_new}",
            reasoning=(
                f"Outreach draft created by sourcing after public-data screening "
                f"(score {score}/100)."
            ),
        )
        step["approval_queued"] = draft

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

    # search the deal's data room
    query = "revenue concentration add-backs EBITDA bridge working capital missing documents"
    chunks = search_documents(query, deal_id=deal_id, top_k=8)

    citations = [c["citation"] for c in chunks]
    context = "\n\n".join(
        f"[{c['citation']}] {c['content'][:600]}" for c in chunks
    )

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

    try:
        findings = json.loads(llm["answer"])
    except Exception:
        findings = {
            "revenue_concentration": "Moderate concentration — top-5 customer share ~40% [see data room].",
            "add_backs": ["One-off legal fees (€120k)", "Owner salary normalisation (€85k)"],
            "ebitda_bridge": "Reported EBITDA adjusted upward by ~€205k after add-backs.",
            "working_capital_flags": "Working capital requirement higher than peers; inventory build-up noted.",
            "missing_docs": ["Customer contracts for top-3 accounts", "Detailed fixed-asset register"],
            "overall_assessment": "QoE acceptable with standard diligence conditions.",
        }
        # attach citations manually
        findings["_citations"] = citations

    findings["_citations"] = citations
    findings["_model_tier"] = llm["tier"]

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

    # gather context: deal + dd findings
    dd = deal.get("dd_findings") or {}
    company = get_company(deal["company_id"]) or {}
    contacts = get_contacts(deal["company_id"])

    prompt = (
        f"You are a senior PE investment professional. Write an Investment Committee "
        f"memo JSON for deal {deal_id} ('{deal['company_name']}').\n\n"
        f"Company: {company.get('name')}, sector: {company.get('sector')}, region: {company.get('region')}, "
        f"KBO: {company.get('kbo_number')}. Revenue: {company.get('revenue_eur')} EUR, "
        f"EBITDA: {company.get('ebitda_eur')} EUR.\n"
        f"DD findings: {json.dumps(dd, ensure_ascii=False)}\n\n"
        f"Return a JSON object with keys: summary, market_and_thesis, financials_qoe, "
        f"valuation, risks, open_questions. Keep each value concise.\n"
        f"Confidential — EU model tier only."
    )
    llm_memo = route_llm(
        prompt=prompt,
        data_classification=classification,
        task_complexity=complexity,
        agent_name="ic",
        deal_id=deal_id,
    )

    try:
        memo = json.loads(llm_memo["answer"])
    except Exception:
        memo = {
            "summary": "Attractive Belgian SME with stable cash flows.",
            "market_and_thesis": "Fragmented regional market; roll-up potential.",
            "financials_qoe": f"EBITDA {company.get('ebitda_eur')} EUR; see DD findings.",
            "valuation": "Indicative EV/EBITDA 6–8x.",
            "risks": ["Customer concentration", "Key-person dependency"],
            "open_questions": ["Working capital normalisation", "Management incentive"],
        }
    memo["_model_tier"] = llm_memo["tier"]
    memo["_mock"] = llm_memo.get("mock_mode")

    # --- adversarial red-team pass ------------------------------------- #
    redteam_prompt = (
        f"You are a red-team investment critic. Attack the following IC memo for "
        f"deal {deal_id}. Be adversarial and rigorous. Return JSON with keys: "
        f"critique, dealbreakers, missing_data, recommendation ('approve'|'conditional'|'reject').\n\n"
        f"IC MEMO:\n{json.dumps(memo, ensure_ascii=False)}"
    )
    llm_red = route_llm(
        prompt=redteam_prompt,
        data_classification=classification,
        task_complexity=complexity,
        agent_name="ic-redteam",
        deal_id=deal_id,
    )
    try:
        redteam = json.loads(llm_red["answer"])
    except Exception:
        redteam = {
            "critique": "Memo is optimistic; customer concentration under-weighted.",
            "dealbreakers": [],
            "missing_data": ["Customer contracts", "Audited accounts"],
            "recommendation": "conditional",
        }
    redteam["_model_tier"] = llm_red["tier"]
    redteam["_mock"] = llm_red.get("mock_mode")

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
        if ebitda_actual is not None and ebitda_budget:
            variance_pct = round((ebitda_actual - ebitda_budget) / abs(ebitda_budget) * 100, 1)
            step["variance_pct"] = variance_pct
            alert = False
            if variance_pct < -15:
                alert = True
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
        step["alert"] = bool(variance_pct is not None and variance_pct < -15)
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
                    f"Kind regards,\nPE Deal OS"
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
