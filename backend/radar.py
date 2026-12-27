"""Weekly sector radar: scan public Belgian data, score, dedupe, build Excel, email.

Runs from the orchestrator scheduler (registered job name 'weekly_sector_radar')
and can be triggered deterministically via run_due_subscriptions().
"""

from __future__ import annotations

import os
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import config
import db
import kbo_adapter
import mailer
import reports
import scoring

MAX_MATCHES = 25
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


def run_for_subscription(sub: Dict[str, Any], today: Optional[datetime] = None) -> Dict[str, Any]:
    now = today or _now()
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    lang = "en" if sub.get("lang") == "en" else "nl"
    codes = sub.get("sector_nace_codes") or []
    prefixes = config.nace_codes_for_sectors(codes)
    region = sub.get("region") or "all"
    sent = {str(x) for x in (sub.get("sent_enterprises") or [])}
    previously_sent = len(sent)

    candidates = kbo_adapter.search_companies(prefixes, region=region, limit=200)
    matches: List[Dict[str, Any]] = []
    errors = 0
    scanned = 0

    for cand in candidates:
        ent = str(cand.get("enterprise_number") or "")
        if not ent or ent in sent:
            continue
        scanned += 1
        try:
            company = kbo_adapter.fetch_company(ent)
        except kbo_adapter.CompanyNotFoundError:
            continue
        except kbo_adapter.ProviderError as exc:
            errors += 1
            db.audit_log(actor="weekly_sector_radar", action="kbo_lookup_failed", sensitivity="public", details={"enterprise_number": ent, "error": str(exc)[:200]})
            continue

        metrics = scoring.compute_metrics(company)
        latest = metrics.get("latest") or {}
        flags = scoring.generate_red_flags(company, metrics, today=now.date())
        score = scoring.acquisition_score(company, metrics, flags, today=now.date())

        if sub.get("min_equity_eur") is not None:
            if latest.get("equity_eur") is None or float(latest["equity_eur"]) < float(sub["min_equity_eur"]):
                continue
        if sub.get("min_net_income_eur") is not None:
            if latest.get("net_income_eur") is None or float(latest["net_income_eur"]) < float(sub["min_net_income_eur"]):
                continue
        if sub.get("min_years_active") is not None:
            if company.get("years_active") is None or int(company["years_active"]) < int(sub["min_years_active"]):
                continue

        flags_local = scoring.localize_red_flags(flags, lang)
        matches.append({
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
        })

    matches.sort(key=lambda m: (-int(m["score"]), str(m.get("name") or "")))
    matches = matches[:MAX_MATCHES]

    meta = {
        "subscription_id": sub["id"],
        "email": sub.get("email"),
        "company_name": sub.get("company_name"),
        "lang": lang,
        "region": region,
        "sector_labels": _sector_labels(codes, lang),
        "generated_at": now.isoformat(),
        "candidates_scanned": scanned,
        "previously_sent": previously_sent,
        "trigger": "scheduled",
        "mock_mode": config.mock_mode() or any(m.get("data_source") == "mock" for m in matches),
    }

    xlsx_bytes = reports.build_radar_xlsx(matches, meta)
    out_dir = os.path.join(db.REPORTS_DIR, "radar", str(sub["id"]))
    os.makedirs(out_dir, exist_ok=True)
    fname = f"radar_{now.strftime('%Y%m%d_%H%M%S')}.xlsx"
    with open(os.path.join(out_dir, fname), "wb") as fh:
        fh.write(xlsx_bytes)
    rel_path = f"radar/{sub['id']}/{fname}"
    export_url = f"{config.base_url()}/api/public/radar/exports/{sub.get('access_token')}"

    email_status = "error"
    email_error: Optional[str] = None
    try:
        tpl = mailer.radar_digest_email(sub, matches, export_url, meta)
        res = mailer.send_email(sub["email"], tpl["subject"], tpl["html"], tpl["text"], kind="radar_digest")
        email_status = res.get("status", "error")
    except Exception as exc:
        email_error = str(exc)[:300]
        db.audit_log(actor="weekly_sector_radar", action="email_error", sensitivity="public", details={"subscription_id": sub["id"], "kind": "radar_digest", "error": email_error})

    next_run = now + timedelta(days=7)
    updated_fields: Dict[str, Any] = {
        "last_run_at": now.isoformat(),
        "next_run_at": next_run.isoformat(),
        "last_export_path": rel_path,
        "last_export_at": now.isoformat(),
    }
    # Only mark enterprises as sent when the digest actually went out (or was drafted
    # in mock mode). If the email failed, the next run retries those matches.
    if email_status in ("sent", "draft_only"):
        new_sent = sorted(sent | {m["enterprise_number"] for m in matches})
        updated_fields["sent_enterprises_json"] = __import__("json").dumps(new_sent)
    db.update_radar_subscription(sub["id"], **updated_fields)

    db.audit_log(
        actor="weekly_sector_radar", action="radar_run", sensitivity="public",
        details={
            "subscription_id": sub["id"], "region": region, "sector_nace_codes": codes,
            "candidates_scanned": scanned, "new_matches": len(matches), "errors": errors,
            "email_status": email_status, "mock_mode": bool(meta["mock_mode"]), "next_run_at": next_run.isoformat(),
        },
    )
    return {
        "subscription_id": sub["id"],
        "candidates_scanned": scanned,
        "new_matches": len(matches),
        "errors": errors,
        "email_status": email_status,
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
