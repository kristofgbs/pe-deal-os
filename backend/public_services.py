"""Free public dossier and sector-screening services."""

from __future__ import annotations

import os
import secrets
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import config
import db
import kbo_adapter
import reports
import scoring

REGION_ALIASES = {
    "all": "all", "belgium": "all", "belgië": "all", "belgie": "all", "heel-belgië": "all", "heel belgië": "all",
    "flanders": "flanders", "vlaanderen": "flanders",
    "brussels": "brussels", "brussel": "brussels", "bruxelles": "brussels",
    "wallonia": "wallonia", "wallonië": "wallonia", "wallonie": "wallonia",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _validate_radar_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    payload = payload or {}
    lang = "en" if str(payload.get("lang") or "").lower() == "en" else "nl"
    company_name = str(payload.get("company_name") or "").strip()[:200] or None

    raw_sectors = payload.get("sector_nace_codes")
    if not isinstance(raw_sectors, list) or not raw_sectors:
        raise ValueError("Pick at least one sector. / Kies minstens één sector.")
    if len(raw_sectors) > 8:
        raise ValueError("Too many sectors selected (max 8).")
    sectors = [str(sector).strip().lower() for sector in raw_sectors if str(sector).strip()]
    if not config.nace_codes_for_sectors(sectors):
        raise ValueError("Unknown sector selection. / Onbekende sectorkeuze.")

    region = REGION_ALIASES.get(str(payload.get("region") or "all").strip().lower())
    if not region:
        raise ValueError("Invalid region. / Ongeldige regio.")

    def optional_number(key: str, integer: bool = False) -> Optional[float | int]:
        value = payload.get(key)
        if value in (None, ""):
            return None
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise ValueError(f"{key} must be a number.")
        if number < 0 or number != number or number > 1e12:
            raise ValueError(f"{key} must be a non-negative number.")
        return int(number) if integer else number

    return {
        "email": "",  # The public product never stores or sends email.
        "lang": lang,
        "company_name": company_name,
        "sector_nace_codes": sectors,
        "region": region,
        "min_equity_eur": optional_number("min_equity_eur"),
        "min_net_income_eur": optional_number("min_net_income_eur"),
        "min_years_active": optional_number("min_years_active", integer=True),
    }


def _generate_report(order_id: str) -> None:
    order = db.get_report_order(order_id)
    if not order:
        return
    enterprise_number = order["enterprise_number"]
    lang = order.get("lang", "nl")
    try:
        company = kbo_adapter.fetch_company(enterprise_number)
        payload = reports.build_report_payload(
            order_id,
            company,
            lang,
            mock_mode=(config.mock_mode() or company.get("data_source") == "mock"),
        )
        xlsx_bytes = reports.build_xlsx_report(payload)
        pdf_bytes = reports.build_pdf_report(payload)
        if not pdf_bytes.startswith(b"%PDF") or len(pdf_bytes) < 500:
            raise RuntimeError("PDF generation returned an invalid document.")
        if not xlsx_bytes.startswith(b"PK"):
            raise RuntimeError("Excel generation returned an invalid workbook.")

        os.makedirs(db.REPORTS_DIR, exist_ok=True)
        rel_pdf = f"{order_id}/report.pdf"
        rel_xlsx = f"{order_id}/report.xlsx"
        out_dir = os.path.join(db.REPORTS_DIR, order_id)
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(db.REPORTS_DIR, rel_pdf), "wb") as handle:
            handle.write(pdf_bytes)
        with open(os.path.join(db.REPORTS_DIR, rel_xlsx), "wb") as handle:
            handle.write(xlsx_bytes)

        db.update_report_order(
            order_id,
            status="ready",
            report_json=__import__("json").dumps(payload, ensure_ascii=False),
            metrics_json=__import__("json").dumps(payload.get("metrics") or {}, ensure_ascii=False),
            company_snapshot_json=__import__("json").dumps(payload.get("company") or {}, ensure_ascii=False),
            pdf_path=rel_pdf,
            xlsx_path=rel_xlsx,
            completed_at=_now_iso(),
            error_message=None,
        )
        db.audit_log(
            actor="public_report",
            action="report_ready",
            sensitivity="public",
            details={"order_id": order_id, "enterprise_number": enterprise_number, "lang": lang},
        )
    except Exception as exc:
        db.update_report_order(order_id, status="failed", error_message=str(exc)[:500])
        db.audit_log(
            actor="public_report",
            action="report_failed",
            sensitivity="public",
            details={"order_id": order_id, "enterprise_number": enterprise_number, "error": str(exc)[:400]},
        )


def create_free_report(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Generate and return a complete dossier; no email, account, payment or AI call."""
    payload = payload or {}
    try:
        enterprise_number = kbo_adapter.normalize_enterprise_number(payload.get("enterprise_number"))
    except kbo_adapter.KboValidationError as exc:
        raise ValueError(str(exc))
    lang = "en" if str(payload.get("lang") or "").lower() == "en" else "nl"
    company = kbo_adapter.fetch_company(enterprise_number)
    metrics = scoring.compute_metrics(company)
    flags = scoring.generate_red_flags(company, metrics)
    score = scoring.acquisition_score(company, metrics, flags)

    order_id = str(uuid.uuid4())
    access_token = secrets.token_urlsafe(32)
    company_snapshot = {key: company.get(key) for key in (
        "enterprise_number", "formatted_number", "name", "legal_form", "status", "start_date",
        "years_active", "municipality", "region", "nace_codes", "company_size_category", "data_source",
    )}
    db.create_report_order({
        "id": order_id,
        "enterprise_number": enterprise_number,
        "email": "",
        "lang": lang,
        "status": "paid_generating",
        "access_token": access_token,
        "amount_cents": 0,
        "currency": config.CURRENCY,
        "company_snapshot": company_snapshot,
        "metrics": {"metrics": metrics, "red_flag_count": len(flags), "score_preview": {"total": score["total"], "band": score["band"]}},
        "instant_delivery_waiver": False,
    })
    db.audit_log(
        actor="public_report",
        action="free_report_requested",
        sensitivity="public",
        details={"order_id": order_id, "enterprise_number": enterprise_number, "lang": lang, "amount_cents": 0},
    )
    _generate_report(order_id)
    order = db.get_report_order(order_id) or {}
    status = order.get("status")
    return {
        "ok": status == "ready",
        "order_id": order_id,
        "status": status,
        "access_token": access_token,
        "report_url": f"/report/{access_token}",
        "amount_cents": 0,
        "currency": config.CURRENCY,
        "message": None if status == "ready" else order.get("error_message") or "The dossier could not be generated.",
    }


def create_free_radar(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Create a free screening and run the first scan immediately; never sends email."""
    clean = _validate_radar_payload(payload)
    access_token = secrets.token_urlsafe(24)
    subscription_id = db.create_radar_subscription({
        **clean,
        "status": "active",
        "next_run_at": _now_iso(),
        "access_token": access_token,
    })
    db.audit_log(
        actor="public_radar",
        action="free_radar_created",
        sensitivity="public",
        details={"subscription_id": subscription_id, "region": clean["region"], "sector_nace_codes": clean["sector_nace_codes"]},
    )
    error = None
    try:
        import radar
        subscription = db.get_radar_subscription(subscription_id)
        if subscription:
            radar.run_for_subscription(subscription, trigger="initial")
    except Exception as exc:
        error = str(exc)[:300]
        db.audit_log(actor="public_radar", action="radar_error", sensitivity="public", details={"subscription_id": subscription_id, "error": error})

    fresh = db.get_radar_subscription(subscription_id) or {}
    return {
        "ok": error is None,
        "subscription_id": subscription_id,
        "status": fresh.get("status", "active"),
        "access_token": access_token,
        "radar_url": f"/radar?t={access_token}",
        "export_url": f"/api/public/radar/exports/{access_token}" if fresh.get("last_export_path") else None,
        "matches": fresh.get("last_matches") or [],
        "meta": fresh.get("last_meta") or {},
        "amount_cents_monthly": 0,
        "currency": config.CURRENCY,
        "message": f"First scan failed: {error}" if error else None,
    }
