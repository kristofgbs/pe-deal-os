"""Weekly sector radar: scan public Belgian data, score, dedupe, build Excel, email.

Runs from the orchestrator scheduler (registered job name 'weekly_sector_radar'),
from the Vercel cron endpoint /api/cron/radar, or inline when a free subscription
is created. Results are always stored on the subscription so the in-page radar
view (and its Excel export) keeps working even when no email is sent.

Every candidate is scanned once: evaluated companies (match or no match) are
recorded in sent_enterprises_json, so weekly runs walk through the seed list
without repeats and without rescanning non-matches.
"""

from __future__ import annotations

import json
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import config
import db
import kbo_adapter
import mailer
import reports
import scoring

MAX_MATCHES = 25
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_run_lock = threading.Lock()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _sector_labels(codes: List[str], lang: str) -> List[str]:
    key = "label_nl" if lang == "nl" else "label_en"
    labels: List[str] = []
    for raw in codes or []:
        c = str(raw or "").strip().lower()
        if c in config.SECTOR_PRESETS_BY_ID:
            labels.append(config.SECTOR_PRESETS_BY_ID[c][key])
        elif c:
            labels.append(f"NACE {c}")
    return labels


def _nace_text(company: Dict[str, Any]) -> str:
    for n in company.get("nace_codes") or []:
        if n.get("code"):
            return f"{n['code']} {n.get('label') or ''}".strip()
    return "N/A"


def _match_from_company(
    ent: str,
    company: Dict[str, Any],
    sub: Dict[str, Any],
    lang: str,
    now: datetime,
) -> Optional[Dict[str, Any]]:
    metrics = scoring.compute_metrics(company)
    latest = metrics.get("latest") or {}
    flags = scoring.generate_red_flags(company, metrics, today=now.date())
    score = scoring.acquisition_score(company, metrics, flags, today=now.date())

    if sub.get("min_equity_eur") is not None:
        if latest.get("equity_eur") is None or float(latest["equity_eur"]) < float(sub["min_equity_eur"]):
            return None
    if sub.get("min_net_income_eur") is not None:
        if latest.get("net_income_eur") is None or float(latest["net_income_eur"]) < float(sub["min_net_income_eur"]):
            return None
    if sub.get("min_years_active") is not None:
        if company.get("years_active") is None or int(company["years_active"]) < int(sub["min_years_active"]):
            return None

    flags_local = scoring.localize_red_flags(flags, lang)
    return {
        "enterprise_number": ent,
        "name": company.get("name"),
        "formatted_number": company.get("formatted_number"),
        "region": company.get("region"),
        "nace_text": _nace_text(company),
        "years_active": company.get("years_active"),
        "score": score["total"],
        "band": score["band"],
        "latest_year": latest.get("year"),
        "turnover_eur": latest.get("turnover_eur"),
        "net_income_eur": latest.get("net_income_eur"),
        "equity_eur": latest.get("equity_eur"),
        "net_margin_pct": latest.get("net_margin_pct"),
        "solvency_pct": latest.get("solvency_pct"),
        "current_ratio": latest.get("current_ratio"),
        "red_flag_count": len(flags_local),
        "red_flags_text": " · ".join(f["title"] for f in flags_local[:4]) or "—",
        "data_source": company.get("data_source"),
    }


def _scan_candidate(
    ent: str,
    sub: Dict[str, Any],
    lang: str,
    now: datetime,
) -> Tuple[str, str, Optional[Dict[str, Any]]]:
    """Fetch and evaluate one candidate. Returns (ent, outcome, match)."""
    try:
        company = kbo_adapter.fetch_company(ent)
    except kbo_adapter.CompanyNotFoundError:
        return ent, "seen", None
    except kbo_adapter.ProviderError as exc:
        db.audit_log(
            actor="weekly_sector_radar", action="kbo_lookup_failed", sensitivity="public",
            details={"enterprise_number": ent, "error": str(exc)[:200]},
        )
        return ent, "error", None
    except Exception as exc:  # never let one bad record abort the whole scan
        db.audit_log(
            actor="weekly_sector_radar", action="kbo_lookup_failed", sensitivity="public",
            details={"enterprise_number": ent, "error": f"{type(exc).__name__}: {str(exc)[:180]}"},
        )
        return ent, "error", None
    try:
        match = _match_from_company(ent, company, sub, lang, now)
    except Exception as exc:
        db.audit_log(
            actor="weekly_sector_radar", action="kbo_scoring_failed", sensitivity="public",
            details={"enterprise_number": ent, "error": str(exc)[:200]},
        )
        return ent, "error", None
    return ent, "seen", match


def run_for_subscription(
    sub: Dict[str, Any],
    today: Optional[datetime] = None,
    trigger: str = "scheduled",
) -> Dict[str, Any]:
    now = today or _now()
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    lang = "en" if sub.get("lang") == "en" else "nl"
    codes = sub.get("sector_nace_codes") or []
    prefixes = config.nace_codes_for_sectors(codes)
    region = sub.get("region") or "all"
    seen = {str(x) for x in (sub.get("sent_enterprises") or [])}
    previously_sent = len(seen)

    candidates = kbo_adapter.search_companies(prefixes, region=region, limit=1000)
    pending: List[str] = []
    for cand in candidates:
        ent = str(cand.get("enterprise_number") or "")
        if not ent or ent in seen or ent in pending:
            continue
        pending.append(ent)
        if len(pending) >= config.radar_scan_limit():
            break

    matches: List[Dict[str, Any]] = []
    errors = 0
    scanned = 0
    evaluated: List[str] = []

    workers = min(config.radar_scan_workers(), max(1, len(pending)))
    if pending:
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="radar") as pool:
            outcomes = list(pool.map(lambda e: _scan_candidate(e, sub, lang, now), pending))
        for ent, outcome, match in outcomes:
            scanned += 1
            if outcome == "error":
                errors += 1
                continue
            evaluated.append(ent)
            if match is not None:
                matches.append(match)

    matches.sort(key=lambda m: (-int(m["score"]), str(m.get("name") or "")))
    matches = matches[:MAX_MATCHES]
    new_seen = sorted(seen | set(evaluated))

    meta = {
        "subscription_id": sub["id"],
        "company_name": sub.get("company_name"),
        "lang": lang,
        "region": region,
        "sector_labels": _sector_labels(codes, lang),
        "min_equity_eur": sub.get("min_equity_eur"),
        "min_net_income_eur": sub.get("min_net_income_eur"),
        "min_years_active": sub.get("min_years_active"),
        "generated_at": now.isoformat(),
        "candidates_scanned": scanned,
        "previously_sent": previously_sent,
        "new_matches": len(matches),
        "errors": errors,
        "trigger": trigger,
        "mock_mode": config.mock_mode() or any(m.get("data_source") == "mock" for m in matches),
    }

    xlsx_bytes = reports.build_radar_xlsx(matches, meta)
    out_dir = os.path.join(db.REPORTS_DIR, "radar", str(sub["id"]))
    os.makedirs(out_dir, exist_ok=True)
    fname = f"radar_{now.strftime('%Y%m%d_%H%M%S')}.xlsx"
    with open(os.path.join(out_dir, fname), "wb") as fh:
        fh.write(xlsx_bytes)
    rel_path = f"radar/{sub['id']}/{fname}"
    token = sub.get("access_token")
    export_url = f"{config.base_url()}/api/public/radar/exports/{token}" if token else ""

    # Email is optional: the free radar always shows results in-page (and via the
    # tokenised Excel export), so no address is needed.
    email = str(sub.get("email") or "").strip()
    email_status = "not_requested"
    email_error: Optional[str] = None
    if email and _EMAIL_RE.match(email) and len(email) <= 254:
        try:
            tpl = mailer.radar_digest_email(sub, matches, export_url, meta)
            res = mailer.send_email(email, tpl["subject"], tpl["html"], tpl["text"], kind="radar_digest")
            email_status = res.get("status", "error")
        except Exception as exc:
            email_status = "error"
            email_error = str(exc)[:300]
            db.audit_log(actor="weekly_sector_radar", action="email_error", sensitivity="public", details={"subscription_id": sub["id"], "kind": "radar_digest", "error": email_error})

    next_run = now + timedelta(days=7)
    updated_fields: Dict[str, Any] = {
        "last_run_at": now.isoformat(),
        "next_run_at": next_run.isoformat(),
        "last_export_path": rel_path,
        "last_export_at": now.isoformat(),
        "last_matches_json": json.dumps(matches, ensure_ascii=False),
        "last_meta_json": json.dumps(meta, ensure_ascii=False),
    }
    # Deliverable for every evaluated company: in-page results always exist, so
    # the scan can advance. If a supplied email fails, the weekly run still made
    # the results visible via the permalink; keep the company seen to avoid loops.
    updated_fields["sent_enterprises_json"] = json.dumps(new_seen)
    db.update_radar_subscription(sub["id"], **updated_fields)

    db.audit_log(
        actor="weekly_sector_radar", action="radar_run", sensitivity="public",
        details={
            "subscription_id": sub["id"], "region": region, "sector_nace_codes": codes,
            "candidates_scanned": scanned, "new_matches": len(matches), "errors": errors,
            "email_status": email_status, "mock_mode": bool(meta["mock_mode"]),
            "next_run_at": next_run.isoformat(), "trigger": trigger,
        },
    )
    return {
        "subscription_id": sub["id"],
        "candidates_scanned": scanned,
        "new_matches": len(matches),
        "errors": errors,
        "email_status": email_status,
        "email_error": email_error,
        "export_path": rel_path,
        "matches": matches,
        "next_run_at": next_run.isoformat(),
    }


def run_due_subscriptions(now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Process every active subscription whose next_run_at is due. Thread-safe."""
    if not _run_lock.acquire(blocking=False):
        return []
    results: List[Dict[str, Any]] = []
    try:
        now = now or _now()
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        for sub in db.list_due_radar_subscriptions(now.isoformat()):
            try:
                results.append(run_for_subscription(sub, today=now))
            except Exception as exc:
                db.audit_log(actor="weekly_sector_radar", action="radar_error", sensitivity="public", details={"subscription_id": sub["id"], "error": str(exc)[:300]})
                # back off one hour so a persistent failure never tight-loops the scheduler
                try:
                    db.update_radar_subscription(sub["id"], next_run_at=(now + timedelta(hours=1)).isoformat(), last_run_at=now.isoformat())
                except Exception:
                    pass
                results.append({"subscription_id": sub["id"], "error": str(exc)[:300]})
    finally:
        _run_lock.release()
    return results


def run_weekly_radar(deal_id: Optional[int] = None) -> Dict[str, Any]:
    """Orchestrator-registered job entry point (agent_name='weekly_sector_radar')."""
    results = run_due_subscriptions()
    return {
        "agent": "weekly_sector_radar",
        "results": results,
        "trace": {"steps": [{"subscriptions_processed": len(results), "new_matches": sum(int(r.get("new_matches") or 0) for r in results)}]},
    }
