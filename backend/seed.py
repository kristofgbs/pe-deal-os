"""Seed data — idempotent Belgian PE seed data.

Auto-run on empty DB by main.py startup. Creates:
- 7 fictional Belgian SMEs (companies + deals sourced/screened)
- 2 portfolio deals with 6 months of portfolio_kpis (1 with EBITDA alert >15% below budget)
- 3 confidential data-room files indexed into doc_chunks (attached to a dd deal)
- 2 pending Approval Inbox items
- audit_logs + 2 scheduled_jobs
"""

from __future__ import annotations

import csv
import io
import os
from datetime import datetime, timezone

import db
import tools
import agents


COMPANIES = [
    {
        "name": "Flanders HVAC Group NV",
        "kbo_number": "0876.543.210",
        "sector": "HVAC & Installations",
        "region": "Flanders",
        "website": "https://flandershvac.be",
        "nace_code": "43220",
        "revenue_eur": 14_200_000,
        "ebitda_eur": 2_100_000,
        "net_income_eur": 1_150_000,
        "debt_eur": 5_400_000,
        "gazette_notes": {"events": [{"date": "2025-03-10", "type": "Articles of association amended"}]},
        "contact": {"name": "Jan Peeters", "role": "CEO", "email": "jan.peeters@flandershvac.be"},
        "stage": "screened",
        "score": 82,
        "thesis_fit": "Strong regional footprint, recurring maintenance contracts.",
    },
    {
        "name": "Brussels B2B SaaS NV",
        "kbo_number": "0744.112.233",
        "sector": "Software (B2B SaaS)",
        "region": "Brussels-Capital Region",
        "website": "https://brusselsaas.be",
        "nace_code": "62010",
        "revenue_eur": 6_800_000,
        "ebitda_eur": 1_600_000,
        "net_income_eur": 720_000,
        "debt_eur": 800_000,
        "gazette_notes": {"events": [{"date": "2024-11-02", "type": "Financial year-end"}]},
        "contact": {"name": "Sophie Laurent", "role": "CEO", "email": "sophie.laurent@brusselsaas.be"},
        "stage": "sourced",
        "score": 76,
        "thesis_fit": "High-growth SaaS, NRR >110%, limited debt.",
    },
    {
        "name": "West-Flanders Food Packaging BV",
        "kbo_number": "0699.881.445",
        "sector": "Food Packaging",
        "region": "West Flanders",
        "website": "https://westflanderspackaging.be",
        "nace_code": "22220",
        "revenue_eur": 22_500_000,
        "ebitda_eur": 3_100_000,
        "net_income_eur": 1_600_000,
        "debt_eur": 9_800_000,
        "gazette_notes": {"events": [{"date": "2025-01-15", "type": "Articles of association amended"}]},
        "contact": {"name": "Wouter Van den Berghe", "role": "CEO", "email": "wouter@vfp.be"},
        "stage": "screened",
        "score": 88,
        "thesis_fit": "Market leader in sustainable packaging, strong EBITDA margins.",
    },
    {
        "name": "Antwerp Logistics NV",
        "kbo_number": "0811.334.556",
        "sector": "Logistics & Transport",
        "region": "Antwerp",
        "website": "https://antwerplogistics.be",
        "nace_code": "53200",
        "revenue_eur": 31_000_000,
        "ebitda_eur": 2_900_000,
        "net_income_eur": 1_100_000,
        "debt_eur": 14_000_000,
        "gazette_notes": {"events": [{"date": "2025-05-20", "type": "Merger"}]},
        "contact": {"name": "Elke Janssens", "role": "COO", "email": "elke.janssens@antwerplogistics.be"},
        "stage": "sourced",
        "score": 69,
        "thesis_fit": "Capital intensive, fuel-cost exposed.",
    },
    {
        "name": "Liège Precision Machining SA",
        "kbo_number": "0722.661.778",
        "sector": "Precision Machining",
        "region": "Liège",
        "website": "https://liegeprecision.be",
        "nace_code": "25620",
        "revenue_eur": 18_300_000,
        "ebitda_eur": 2_700_000,
        "net_income_eur": 1_300_000,
        "debt_eur": 3_200_000,
        "gazette_notes": {"events": [{"date": "2024-09-05", "type": "Financial year-end"}]},
        "contact": {"name": "Pierre Dubois", "role": "CEO", "email": "pierre.dubois@liegeprecision.be"},
        "stage": "screened",
        "score": 81,
        "thesis_fit": "Aerospace & auto supplier, high barriers to entry.",
    },
    {
        "name": "Ghent Solar EPC BV",
        "kbo_number": "0855.224.331",
        "sector": "Solar EPC",
        "region": "East Flanders",
        "website": "https://ghentsolar.be",
        "nace_code": "43210",
        "revenue_eur": 9_500_000,
        "ebitda_eur": 980_000,
        "net_income_eur": 310_000,
        "debt_eur": 2_100_000,
        "gazette_notes": {"events": [{"date": "2025-02-14", "type": "Articles of association amended"}]},
        "contact": {"name": "Nele De Smedt", "role": "CEO", "email": "nele@ghentsolar.be"},
        "stage": "sourced",
        "score": 71,
        "thesis_fit": "Subsidy-dependent, project-lumpy revenue.",
    },
    {
        "name": "Leuven Biotech Lab Services NV",
        "kbo_number": "0799.445.112",
        "sector": "Biotech Lab Services",
        "region": "Flemish Brabant",
        "website": "https://leuvenbiotech.be",
        "nace_code": "72110",
        "revenue_eur": 11_200_000,
        "ebitda_eur": 2_400_000,
        "net_income_eur": 980_000,
        "debt_eur": 1_600_000,
        "gazette_notes": {"events": [{"date": "2025-04-01", "type": "Articles of association amended"}]},
        "contact": {"name": "Thomas Vercammen", "role": "CSO", "email": "thomas.vercammen@leuvenbiotech.be"},
        "stage": "screened",
        "score": 85,
        "thesis_fit": "Recurring lab-service revenue, blue-chip pharma clients.",
    },
]


def _is_empty() -> bool:
    with db._lock, db._connect() as conn:
        c = conn.execute("SELECT COUNT(*) AS c FROM companies").fetchone()["c"]
        d = conn.execute("SELECT COUNT(*) AS c FROM deals").fetchone()["c"]
        return c == 0 and d == 0


def _generate_data_room_files(deal_id: int) -> None:
    """Create 3 confidential data-room documents and index them into doc_chunks."""
    # 1. customer concentration (.txt)
    txt_content = (
        "Customer Concentration Report — Confidential\n"
        "===============================================\n\n"
        "Top-5 customers represent approximately 42% of LTM revenue. The largest single "
        "account (RetailChain NV) accounts for 18% of revenue and is up for renewal "
        "in Q2 2026. No customer contract exceeds 24 months. Concentration risk is "
        "moderate but requires diligence on contract terms and renewal history.\n\n"
        "Customer A (RetailChain NV): 18% of revenue, contract expires 2026-06-30.\n"
        "Customer B (LogiDistribuut BV): 10% of revenue, contract expires 2027-03-31.\n"
        "Customer C (ConstructieGroep NV): 7% of revenue, contract expires 2026-12-31.\n"
        "Customer D (FoodDistri BV): 4% of revenue.\n"
        "Customer E (TechInstall NV): 3% of revenue.\n"
    )
    db.index_document(deal_id=deal_id, filename="customer_concentration.txt", content_bytes=txt_content.encode("utf-8"), sensitivity="confidential")

    # 2. one-off add-backs (.csv)
    csv_buffer = io.StringIO()
    writer = csv.writer(csv_buffer)
    writer.writerow(["item", "amount_eur", "category", "notes"])
    writer.writerow(["one-off legal fees (M&A advisory)", 120000, "add-back", "Non-recurring transaction costs"])
    writer.writerow(["owner salary normalisation", 85000, "add-back", "Above-market owner compensation"])
    writer.writerow(["restructuring provision release", -45000, "add-back", "One-time release"])
    writer.writerow(["extraordinary maintenance", 67000, "add-back", "Non-recurring roof repair"])
    writer.writerow(["personal car expensed by company", 18000, "add-back", "Private use of company vehicle"])
    csv_content = csv_buffer.getvalue()
    db.index_document(deal_id=deal_id, filename="add_backs.csv", content_bytes=csv_content.encode("utf-8"), sensitivity="confidential")

    # 3. working capital (.txt)
    wc_content = (
        "Working Capital Review — Confidential\n"
        "=======================================\n\n"
        "Receivables days outstanding have increased from 48 to 63 days LTM, driven by "
        "longer payment terms granted to two large customers. Inventory has built up "
        "by €340k ahead of a delayed product launch. Payables days remain stable at "
        "52 days. Net working capital requirement is above peer average and should "
        "be addressed in the SPA with a normalised working-capital peg.\n\n"
        "Receivables: 63 days (peer avg: 52)\n"
        "Inventory build-up: €340,000\n"
        "Payables: 52 days\n"
        "Proposed WC peg: €1,950,000\n"
    )
    db.index_document(deal_id=deal_id, filename="working_capital.txt", content_bytes=wc_content.encode("utf-8"), sensitivity="confidential")


def seed() -> None:
    if not _is_empty():
        return  # idempotent: only seed on empty DB

    # 1. companies + deals
    deal_ids: list[int] = []
    for c in COMPANIES:
        company_id = db.upsert_company(
            name=c["name"],
            kbo_number=c["kbo_number"],
            sector=c["sector"],
            region=c["region"],
            website=c["website"],
            nace_code=c["nace_code"],
            revenue_eur=c["revenue_eur"],
            ebitda_eur=c["ebitda_eur"],
            net_income_eur=c["net_income_eur"],
            debt_eur=c["debt_eur"],
            gazette_notes=c["gazette_notes"],
        )
        db.upsert_contact(
            company_id=company_id,
            name=c["contact"]["name"],
            role=c["contact"]["role"],
            email=c["contact"]["email"],
        )
        deal_id = db.upsert_deal(
            company_id=company_id,
            stage=c["stage"],
            score=c["score"],
            thesis_fit=c["thesis_fit"],
            owner_notes=f"Seed deal — {c['sector']}, {c['region']}.",
        )
        deal_ids.append(deal_id)
        db.audit_log(
            actor="seed",
            action="seed_company_deal",
            deal_id=deal_id,
            sensitivity="public",
            details={"company": c["name"], "kbo": c["kbo_number"], "score": c["score"]},
        )

    # pick one screened deal to promote to DD with data room
    dd_deal_id = None
    for did in deal_ids:
        deal = db.get_deal(did)
        if deal and deal["stage"] == "screened":
            dd_deal_id = did
            break
    if dd_deal_id is None:
        dd_deal_id = deal_ids[0]
    db.update_deal_stage(dd_deal_id, "dd")
    _generate_data_room_files(dd_deal_id)
    db.audit_log(
        actor="seed",
        action="seed_data_room",
        deal_id=dd_deal_id,
        sensitivity="confidential",
        details={"files": 3, "deal_id": dd_deal_id},
    )

    # 2. portfolio deals with KPIs (use last two companies as portfolio)
    portfolio_deal_ids = deal_ids[-2:]
    months = ["2025-07", "2025-08", "2025-09", "2025-10", "2025-11", "2025-12"]
    # Monthly trajectories against a flat budget of 1.10M revenue / 250k EBITDA.
    # Deal 0 misses EBITDA budget by >15% in December only (-24%); deal 1 is on track.
    trajectories = [
        {
            "revenue": [1_060_000, 1_090_000, 1_120_000, 1_080_000, 1_140_000, 1_020_000],
            "ebitda": [245_000, 252_000, 240_000, 258_000, 236_000, 190_000],
            "cash": [640_000, 655_000, 670_000, 662_000, 648_000, 590_000],
            "alert": [0, 0, 0, 0, 0, 1],
        },
        {
            "revenue": [980_000, 1_010_000, 1_030_000, 1_045_000, 1_070_000, 1_090_000],
            "ebitda": [262_000, 258_000, 270_000, 266_000, 274_000, 281_000],
            "cash": [710_000, 720_000, 735_000, 742_000, 760_000, 774_000],
            "alert": [0, 0, 0, 0, 0, 0],
        },
    ]
    for i, pdid in enumerate(portfolio_deal_ids):
        traj = trajectories[i % len(trajectories)]
        for m_idx, month in enumerate(months):
            db.upsert_portfolio_kpi(
                deal_id=pdid,
                month=month,
                revenue_actual=traj["revenue"][m_idx],
                revenue_budget=1_100_000,
                ebitda_actual=traj["ebitda"][m_idx],
                ebitda_budget=250_000,
                cash_eur=traj["cash"][m_idx],
                alert_flag=traj["alert"][m_idx],
            )
        db.update_deal_stage(pdid, "portfolio")
        db.audit_log(
            actor="seed",
            action="seed_portfolio_deal",
            deal_id=pdid,
            sensitivity="confidential",
            details={"months": len(months), "has_alert": i == 0},
        )

    # 3. two pending Approval Inbox items
    db.create_approval_action(
        deal_id=deal_ids[0],
        agent_name="sourcing",
        action_type="send_mail",
        target="jan.peeters@flandershvac.be",
        payload={
            "to": "jan.peeters@flandershvac.be",
            "subject": "Introductory call — Flanders HVAC Group NV",
            "body": (
                "Dear Jan Peeters,\n\n"
                "We are exploring a potential investment in Flanders HVAC Group NV and would "
                "welcome a short introductory call to learn more about the business and its "
                "owners.\n\n"
                "Would you be open to a 20-minute call next week?\n\n"
                "Kind regards,\nPraes"
            ),
        },
        reasoning=(
            "Outreach draft created by sourcing after public-data screening (score 82/100)."
        ),
        sensitivity="public",
        # Same stable key the sourcing agent uses: its outreach dedupe finds this
        # row, so a sourcing run never queues a second email to Jan Peeters.
        idempotency_key="outreach:0876.543.210",
    )
    db.create_approval_action(
        deal_id=portfolio_deal_ids[-1],
        agent_name="ops",
        action_type="sync_crm_status",
        target="Portfolio",
        payload={"stage": "portfolio"},
        reasoning=(
            "Ops flagged Leuven Biotech Lab Services for portfolio review in the CRM after "
            "the latest KPI check."
        ),
        sensitivity="confidential",
        idempotency_key="seed:approval:crm:leuven-biotech",
    )
    db.audit_log(
        actor="seed",
        action="seed_approvals",
        sensitivity="public",
        details={"pending_approvals": 2},
    )

    # 4. scheduled jobs (first run is in the future — never fire during startup)
    with db._lock, db._connect() as conn:
        from datetime import timedelta

        now = datetime.now(timezone.utc)
        conn.execute(
            """
            INSERT INTO scheduled_jobs (name, agent_name, interval_minutes, enabled, last_run_at, next_run_at)
            VALUES (?, ?, ?, 1, NULL, ?),
                   (?, ?, ?, 1, NULL, ?)
            """,
            (
                "Sourcing Weekly Scan", "sourcing", 10080,
                (now + timedelta(minutes=10080)).isoformat(),
                "Ops KPI Check", "ops", 60,
                (now + timedelta(minutes=60)).isoformat(),
            ),
        )
        conn.commit()
    db.audit_log(
        actor="seed",
        action="seed_scheduled_jobs",
        sensitivity="public",
        details={"jobs": ["Sourcing Weekly Scan", "Ops KPI Check"]},
    )


# --------------------------------------------------------------------------- #
# Bundled KBO/BCE seed list for the free weekly radar
# --------------------------------------------------------------------------- #
_BUNDLED_KBO_SEED = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "seed_data", "kbo_seed_live.csv"
)


def ensure_kbo_seed(path: str | None = None) -> int:
    """Import the bundled public KBO seed list when the radar seed table is empty.

    Returns the number of rows imported (0 when the table already has data or
    the bundled file is missing). Safe to call on every cold start / request.
    """
    import os
    import kbo_adapter

    csv_path = path or _BUNDLED_KBO_SEED
    with db._lock, db._connect() as conn:
        count = conn.execute("SELECT COUNT(*) AS c FROM kbo_seed_enterprises").fetchone()["c"]
    if count or not os.path.isfile(csv_path):
        return 0
    rows = []
    with open(csv_path, newline="", encoding="utf-8-sig") as fh:
        for raw in csv.DictReader(fh):
            try:
                ent = kbo_adapter.normalize_enterprise_number(raw.get("enterprise_number"))
            except (kbo_adapter.KboValidationError, TypeError, ValueError):
                continue
            nace = "".join(ch for ch in (raw.get("nace_code") or "") if ch.isdigit())
            if not nace:
                continue
            status = (raw.get("status") or "active").strip().lower()
            rows.append({
                "enterprise_number": ent,
                "name": (raw.get("name") or "").strip() or None,
                "nace_code": nace,
                "region": (raw.get("region") or "all").strip().lower(),
                "status": "active" if status in ("active", "actief") else status,
                "municipality": (raw.get("municipality") or "").strip() or None,
                "source": "bundled",
            })
    if not rows:
        return 0
    imported = db.upsert_kbo_seed(rows)
    db.audit_log(actor="seed", action="kbo_seed_imported", sensitivity="public", details={"rows": imported, "source": "bundled"})
    return imported
