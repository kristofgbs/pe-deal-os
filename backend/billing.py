"""Stripe checkout, webhooks, simulated test checkout and report fulfilment.

Hard rules:
- prices come only from server-side env price IDs (STRIPE_PRICE_ID_*); the client
  never sends an amount.
- invalid webhook signatures are rejected; processed event IDs are never processed
  twice (webhook_events table).
- the simulated checkout (mock-pay) is HARD-BLOCKED unless MOCK_MODE=true AND
  APP_ENV != production. In live mode a failure is an error, never a fake payment.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import config
import db
import kbo_adapter
import mailer
import reports
import scoring


class BillingError(RuntimeError):
    """Stripe / billing failure."""


class BillingConfigError(BillingError):
    """Billing is not configured (missing env key / price id)."""


class WebhookSignatureError(BillingError):
    """Stripe-Signature verification failed."""


class CheckoutForbiddenError(BillingError):
    """The simulated checkout is disabled in this environment."""


class OrderStateError(BillingError):
    """The order/subscription is not in a state that allows this action."""


_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_REGION_ALIASES = {
    "all": "all", "belgium": "all", "belgië": "all", "belgie": "all", "heel-belgië": "all", "heel belgië": "all",
    "flanders": "flanders", "vlaanderen": "flanders",
    "brussels": "brussels", "brussel": "brussels", "bruxelles": "brussels",
    "wallonia": "wallonia", "wallonië": "wallonia", "wallonie": "wallonia",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _valid_email(email: str) -> bool:
    return bool(email and len(email) <= 254 and _EMAIL_RE.match(email))


# --------------------------------------------------------------------------- #
# Stripe REST helpers (no SDK needed for checkout; SDK used for signature if present)
# --------------------------------------------------------------------------- #
def _stripe_post(path: str, params: Dict[str, Any]) -> Dict[str, Any]:
    secret = config.stripe_secret_key()
    if not secret:
        raise BillingConfigError("STRIPE_SECRET_KEY is not configured.")
    try:
        import httpx
    except ImportError as exc:  # pragma: no cover
        raise BillingConfigError("The 'httpx' package is required for Stripe requests.") from exc
    try:
        resp = httpx.post(
            "https://api.stripe.com/v1" + path,
            data=params,
            auth=(secret, ""),
            timeout=25,
        )
    except Exception as exc:
        raise BillingError(f"Stripe request failed ({path}): {exc}") from exc
    if resp.status_code >= 400:
        try:
            msg = resp.json().get("error", {}).get("message") or resp.text[:200]
        except Exception:
            msg = resp.text[:200]
        raise BillingError(f"Stripe returned HTTP {resp.status_code}: {msg}")
    return resp.json()


def checkout_mode() -> str:
    """'mock' (labelled simulated checkout), 'stripe' (real) or 'unconfigured'."""
    if config.is_production():
        return "stripe" if config.stripe_configured() else "unconfigured"
    if config.mock_mode():
        return "mock"
    return "stripe" if config.stripe_configured() else "unconfigured"


def _require_checkout_available() -> str:
    mode = checkout_mode()
    if mode == "unconfigured":
        db.audit_log(
            actor="billing", action="checkout_error", sensitivity="public",
            details={"error": "Stripe is not configured (STRIPE_SECRET_KEY / STRIPE_PRICE_ID_*)."},
        )
        raise BillingConfigError(
            "Card payments are not configured on this server yet. "
            "Set STRIPE_SECRET_KEY, STRIPE_PRICE_ID_REPORT and STRIPE_PRICE_ID_RADAR_WEEKLY."
        )
    return mode


# --------------------------------------------------------------------------- #
# Checkout: one-off report (€29, server-side price)
# --------------------------------------------------------------------------- #
def create_report_checkout(payload: Dict[str, Any]) -> Dict[str, Any]:
    raw_number = payload.get("enterprise_number")
    try:
        ent = kbo_adapter.normalize_enterprise_number(raw_number)
    except kbo_adapter.KboValidationError as exc:
        raise ValueError(str(exc))
    email = str(payload.get("email") or "").strip()
    if not _valid_email(email):
        raise ValueError("A valid email address is required. / Geldig e-mailadres vereist.")
    lang = "en" if str(payload.get("lang") or "").lower() == "en" else "nl"
    waiver = payload.get("instant_delivery_waiver")
    if waiver is not True:
        raise ValueError(
            "instant_delivery_waiver must be true: the buyer must acknowledge immediate delivery "
            "of digital content. / De aanvrager moet instemmen met onmiddellijke levering."
        )

    mode = _require_checkout_available()
    company = kbo_adapter.fetch_company(ent)  # raises CompanyNotFound / Provider errors
    metrics = scoring.compute_metrics(company)
    flags = scoring.generate_red_flags(company, metrics)
    score = scoring.acquisition_score(company, metrics, flags)

    order_id = str(uuid.uuid4())
    access_token = secrets.token_urlsafe(32)
    company_snapshot = {k: company.get(k) for k in (
        "enterprise_number", "formatted_number", "name", "legal_form", "status", "start_date",
        "years_active", "municipality", "region", "nace_codes", "company_size_category", "data_source",
    )}
    db.create_report_order({
        "id": order_id,
        "enterprise_number": ent,
        "email": email,
        "lang": lang,
        "status": "pending_payment",
        "access_token": access_token,
        "amount_cents": config.REPORT_AMOUNT_CENTS,
        "currency": config.CURRENCY,
        "company_snapshot": company_snapshot,
        "metrics": {"metrics": metrics, "red_flag_count": len(flags), "score_preview": {"total": score["total"], "band": score["band"]}},
        "instant_delivery_waiver": True,
    })

    base = config.base_url()
    if mode == "mock":
        db.audit_log(
            actor="billing", action="report_checkout_created", sensitivity="public",
            details={"order_id": order_id, "enterprise_number": ent, "mode": "mock", "amount_cents": config.REPORT_AMOUNT_CENTS, "note": "Simulated test checkout — no payment taken."},
        )
        return {
            "order_id": order_id,
            "mode": "mock",
            "amount_cents": config.REPORT_AMOUNT_CENTS,
            "currency": config.CURRENCY,
            "checkout_url": None,
            "mock_pay_url": f"/api/public/mock-pay/{order_id}",
            "report_url": f"/report/{access_token}?checkout=success",
            "message": "Simulated test checkout — no card is charged in mock mode.",
        }

    try:
        session = _stripe_post("/checkout/sessions", {
            "mode": "payment",
            "line_items[0][price]": config.stripe_price_report(),
            "line_items[0][quantity]": "1",
            "customer_email": email,
            "client_reference_id": order_id,
            "metadata[order_id]": order_id,
            "metadata[kind]": "single_report",
            "tax_id_collection[enabled]": "true",
            "success_url": f"{base}/report/{access_token}?checkout=success",
            "cancel_url": f"{base}/?canceled=1",
        })
    except Exception as exc:
        db.update_report_order(order_id, status="failed", error_message=str(exc)[:500])
        db.audit_log(actor="billing", action="checkout_error", sensitivity="public", details={"order_id": order_id, "error": str(exc)[:300]})
        raise BillingError(f"Could not start the card payment: {exc}") from exc

    db.update_report_order(order_id, stripe_session_id=session.get("id"))
    db.audit_log(
        actor="billing", action="report_checkout_created", sensitivity="public",
        details={"order_id": order_id, "enterprise_number": ent, "mode": "stripe", "amount_cents": config.REPORT_AMOUNT_CENTS},
    )
    return {
        "order_id": order_id,
        "mode": "stripe",
        "amount_cents": config.REPORT_AMOUNT_CENTS,
        "currency": config.CURRENCY,
        "checkout_url": session.get("url"),
        "mock_pay_url": None,
        "report_url": f"/report/{access_token}?checkout=success",
    }


# --------------------------------------------------------------------------- #
# Checkout: weekly sector radar (€49/month subscription)
# --------------------------------------------------------------------------- #
def create_radar_checkout(payload: Dict[str, Any]) -> Dict[str, Any]:
    email = str(payload.get("email") or "").strip()
    if not _valid_email(email):
        raise ValueError("A valid email address is required. / Geldig e-mailadres vereist.")
    lang = "en" if str(payload.get("lang") or "").lower() == "en" else "nl"
    company_name = str(payload.get("company_name") or "").strip()[:200] or None

    raw_sectors = payload.get("sector_nace_codes")
    if not isinstance(raw_sectors, list) or not raw_sectors:
        raise ValueError("Pick at least one sector. / Kies minstens één sector.")
    if len(raw_sectors) > 8:
        raise ValueError("Too many sectors selected (max 8).")
    clean_sectors = [str(s).strip().lower() for s in raw_sectors if str(s).strip()]
    if not config.nace_codes_for_sectors(clean_sectors):
        raise ValueError("Unknown sector selection. / Onbekende sectorkeuze.")

    region = _REGION_ALIASES.get(str(payload.get("region") or "all").strip().lower())
    if not region:
        raise ValueError("Invalid region. / Ongeldige regio.")

    def _opt_number(key: str, allow_int: bool = False) -> Optional[float]:
        v = payload.get(key)
        if v in (None, ""):
            return None
        try:
            num = float(v)
        except (TypeError, ValueError):
            raise ValueError(f"{key} must be a number.")
        if num < 0 or num != num or num > 1e12:
            raise ValueError(f"{key} must be a non-negative number.")
        return int(num) if allow_int else num

    min_equity = _opt_number("min_equity_eur")
    min_net_income = _opt_number("min_net_income_eur")
    min_years = _opt_number("min_years_active", allow_int=True)

    mode = _require_checkout_available()
    access_token = secrets.token_urlsafe(24)
    now = _now_iso()
    sub_id = db.create_radar_subscription({
        "email": email,
        "company_name": company_name,
        "lang": lang,
        "status": "pending",
        "sector_nace_codes": clean_sectors,
        "region": region,
        "min_equity_eur": min_equity,
        "min_net_income_eur": min_net_income,
        "min_years_active": min_years,
        "next_run_at": None,
        "access_token": access_token,
    })
    base = config.base_url()

    if mode == "mock":
        db.audit_log(actor="billing", action="radar_checkout_created", sensitivity="public", details={"subscription_id": sub_id, "mode": "mock", "region": region, "note": "Simulated test checkout — no payment taken."})
        return {
            "subscription_id": sub_id,
            "mode": "mock",
            "amount_cents_monthly": config.PRICING_EUR["radar_weekly_eur"] * 100,
            "currency": config.CURRENCY,
            "checkout_url": None,
            "mock_pay_url": f"/api/public/mock-pay/radar/{sub_id}",
            "message": "Simulated test checkout — no card is charged in mock mode.",
        }

    try:
        session = _stripe_post("/checkout/sessions", {
            "mode": "subscription",
            "line_items[0][price]": config.stripe_price_radar_weekly(),
            "line_items[0][quantity]": "1",
            "customer_email": email,
            "client_reference_id": f"radar:{sub_id}",
            "metadata[subscription_id]": str(sub_id),
            "metadata[kind]": "weekly_radar",
            "subscription_data[metadata][subscription_id]": str(sub_id),
            "subscription_data[metadata][kind]": "weekly_radar",
            "success_url": f"{base}/radar?subscribed=1",
            "cancel_url": f"{base}/?canceled=1#radar",
        })
    except Exception as exc:
        db.update_radar_subscription(sub_id, status="canceled")
        db.audit_log(actor="billing", action="checkout_error", sensitivity="public", details={"subscription_id": sub_id, "error": str(exc)[:300]})
        raise BillingError(f"Could not start the subscription payment: {exc}") from exc

    db.audit_log(actor="billing", action="radar_checkout_created", sensitivity="public", details={"subscription_id": sub_id, "mode": "stripe", "region": region})
    return {
        "subscription_id": sub_id,
        "mode": "stripe",
        "amount_cents_monthly": config.PRICING_EUR["radar_weekly_eur"] * 100,
        "currency": config.CURRENCY,
        "checkout_url": session.get("url"),
        "mock_pay_url": None,
    }


# --------------------------------------------------------------------------- #
# Free mode: full report and weekly radar without payment or account
# --------------------------------------------------------------------------- #
def _validate_radar_payload(payload: Dict[str, Any], require_email: bool) -> Dict[str, Any]:
    payload = payload or {}
    email = str(payload.get("email") or "").strip()
    if email and not _valid_email(email):
        raise ValueError("A valid email address is required. / Geldig e-mailadres vereist.")
    if require_email and not email:
        raise ValueError("A valid email address is required. / Geldig e-mailadres vereist.")
    lang = "en" if str(payload.get("lang") or "").lower() == "en" else "nl"
    company_name = str(payload.get("company_name") or "").strip()[:200] or None

    raw_sectors = payload.get("sector_nace_codes")
    if not isinstance(raw_sectors, list) or not raw_sectors:
        raise ValueError("Pick at least one sector. / Kies minstens één sector.")
    if len(raw_sectors) > 8:
        raise ValueError("Too many sectors selected (max 8).")
    clean_sectors = [str(s).strip().lower() for s in raw_sectors if str(s).strip()]
    if not config.nace_codes_for_sectors(clean_sectors):
        raise ValueError("Unknown sector selection. / Onbekende sectorkeuze.")

    region = _REGION_ALIASES.get(str(payload.get("region") or "all").strip().lower())
    if not region:
        raise ValueError("Invalid region. / Ongeldige regio.")

    def _opt_number(key: str, allow_int: bool = False) -> Optional[float]:
        v = payload.get(key)
        if v in (None, ""):
            return None
        try:
            num = float(v)
        except (TypeError, ValueError):
            raise ValueError(f"{key} must be a number.")
        if num < 0 or num != num or num > 1e12:
            raise ValueError(f"{key} must be a non-negative number.")
        return int(num) if allow_int else num

    return {
        "email": email,
        "lang": lang,
        "company_name": company_name,
        "sector_nace_codes": clean_sectors,
        "region": region,
        "min_equity_eur": _opt_number("min_equity_eur"),
        "min_net_income_eur": _opt_number("min_net_income_eur"),
        "min_years_active": _opt_number("min_years_active", allow_int=True),
    }


def create_free_report(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Create and generate a full IC dossier for free — no email or payment."""
    payload = payload or {}
    try:
        ent = kbo_adapter.normalize_enterprise_number(payload.get("enterprise_number"))
    except kbo_adapter.KboValidationError as exc:
        raise ValueError(str(exc))
    lang = "en" if str(payload.get("lang") or "").lower() == "en" else "nl"
    email = str(payload.get("email") or "").strip()
    email = email if _valid_email(email) else ""

    company = kbo_adapter.fetch_company(ent)  # raises CompanyNotFound / Provider errors
    metrics = scoring.compute_metrics(company)
    flags = scoring.generate_red_flags(company, metrics)
    score = scoring.acquisition_score(company, metrics, flags)

    order_id = str(uuid.uuid4())
    access_token = secrets.token_urlsafe(32)
    company_snapshot = {k: company.get(k) for k in (
        "enterprise_number", "formatted_number", "name", "legal_form", "status", "start_date",
        "years_active", "municipality", "region", "nace_codes", "company_size_category", "data_source",
    )}
    db.create_report_order({
        "id": order_id,
        "enterprise_number": ent,
        "email": email,
        "lang": lang,
        "status": "paid_generating",
        "access_token": access_token,
        "amount_cents": 0,
        "currency": config.CURRENCY,
        "company_snapshot": company_snapshot,
        "metrics": {
            "metrics": metrics,
            "red_flag_count": len(flags),
            "score_preview": {"total": score["total"], "band": score["band"]},
        },
        "instant_delivery_waiver": False,
    })
    db.audit_log(
        actor="public_report", action="free_report_requested", sensitivity="public",
        details={"order_id": order_id, "enterprise_number": ent, "lang": lang, "amount_cents": 0},
    )
    _start_report_fulfilment(order_id)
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
        "message": None if status == "ready" else (
            order.get("error_message") if status == "failed" else "Generating dossier…"
        ),
    }


def create_free_radar(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Activate a free weekly sector screening and run the first scan inline."""
    clean = _validate_radar_payload(payload, require_email=False)
    access_token = secrets.token_urlsafe(24)
    now = _now_iso()
    sub_id = db.create_radar_subscription({
        **clean,
        "status": "active",
        "next_run_at": now,
        "access_token": access_token,
    })
    db.audit_log(
        actor="public_radar", action="free_radar_created", sensitivity="public",
        details={"subscription_id": sub_id, "region": clean["region"], "sector_nace_codes": clean["sector_nace_codes"]},
    )
    run_error: Optional[str] = None
    try:
        import radar

        sub = db.get_radar_subscription(sub_id)
        if sub:
            radar.run_for_subscription(sub, trigger="initial")
    except Exception as exc:
        run_error = str(exc)[:300]
        db.audit_log(actor="public_radar", action="radar_error", sensitivity="public", details={"subscription_id": sub_id, "error": run_error})

    fresh = db.get_radar_subscription(sub_id) or {}
    return {
        "ok": run_error is None,
        "subscription_id": sub_id,
        "status": fresh.get("status", "active"),
        "access_token": access_token,
        "radar_url": f"/radar?t={access_token}",
        "export_url": f"/api/public/radar/exports/{access_token}" if fresh.get("last_export_path") else None,
        "matches": fresh.get("last_matches") or [],
        "meta": fresh.get("last_meta") or {},
        "amount_cents_monthly": 0,
        "currency": config.CURRENCY,
        "message": run_error and f"First scan failed: {run_error}" or None,
    }


# --------------------------------------------------------------------------- #
# Simulated test checkout (HARD-BLOCKED in live mode)
# --------------------------------------------------------------------------- #
def _assert_mock_pay_allowed() -> None:
    if config.is_production() or not config.mock_mode():
        db.audit_log(actor="billing", action="mock_pay_blocked", sensitivity="public", details={"mock_mode": config.mock_mode(), "app_env": config.env("APP_ENV", "development")})
        raise CheckoutForbiddenError("Simulated checkout is disabled outside mock/demo mode.")


def fulfill_report_order(order_id: str) -> None:
    """Generate the paid report (fresh data → score → LLM → PDF/XLSX → email).

    Runs in a background thread after payment. Any error marks the order failed,
    writes the error to audit_logs and alerts the owner. Never fakes a report.
    """
    order = db.get_report_order(order_id)
    if not order:
        return
    ent = order["enterprise_number"]
    lang = order.get("lang", "nl")
    try:
        company = kbo_adapter.fetch_company(ent, bypass_cache=True)
        payload = reports.build_report_payload(
            order_id, company, lang,
            mock_mode=(config.mock_mode() or company.get("data_source") == "mock"),
        )
        xlsx_bytes = reports.build_xlsx_report(payload)
        pdf_bytes = reports.build_pdf_report(payload)
        if not pdf_bytes.startswith(b"%PDF") or len(pdf_bytes) < 500:
            raise RuntimeError("PDF generation returned an invalid document.")
        if not xlsx_bytes.startswith(b"PK"):
            raise RuntimeError("Excel generation returned an invalid workbook.")

        out_dir = os.path.join(db.REPORTS_DIR, order_id)
        os.makedirs(out_dir, exist_ok=True)
        rel_pdf = f"{order_id}/report.pdf"
        rel_xlsx = f"{order_id}/report.xlsx"
        with open(os.path.join(db.REPORTS_DIR, rel_pdf), "wb") as f:
            f.write(pdf_bytes)
        with open(os.path.join(db.REPORTS_DIR, rel_xlsx), "wb") as f:
            f.write(xlsx_bytes)

        db.update_report_order(
            order_id,
            status="ready",
            report_json=json.dumps(payload, ensure_ascii=False),
            metrics_json=json.dumps(payload.get("metrics") or {}, ensure_ascii=False),
            company_snapshot_json=json.dumps(payload.get("company") or {}, ensure_ascii=False),
            pdf_path=rel_pdf,
            xlsx_path=rel_xlsx,
            completed_at=_now_iso(),
            error_message=None,
        )
        db.audit_log(
            actor="fulfilment", action="report_ready", sensitivity="public",
            details={"order_id": order_id, "enterprise_number": ent, "lang": lang, "mock_mode": bool(payload.get("mock_mode")), "model_tier": (payload.get("llm") or {}).get("_model_tier")},
        )

        report_url = f"{config.base_url()}/report/{order['access_token']}"
        company_snap = payload.get("company") or {}
        email_info = {**order, "company_name": company_snap.get("name"), "formatted_number": company_snap.get("formatted_number")}
        recipient = str(order.get("email") or "").strip()
        # Email is optional: free reports are delivered on the report page, so
        # only send a message when a valid address was supplied.
        if _valid_email(recipient):
            try:
                tpl = mailer.report_ready_email(email_info, report_url)
                res = mailer.send_email(recipient, tpl["subject"], tpl["html"], tpl["text"], kind="report_ready")
                if res.get("status") == "sent":
                    db.update_report_order(order_id, email_sent_at=_now_iso())
            except Exception as exc:
                db.audit_log(actor="fulfilment", action="email_error", sensitivity="public", details={"order_id": order_id, "kind": "report_ready", "error": str(exc)[:300]})
        try:
            alert = mailer.owner_alert_email(
                f"New report: {company_snap.get('name')}",
                [f"Order: {order_id}", f"Company: {company_snap.get('name')} ({ent})", f"Buyer: {recipient or '—'}", f"Mode: {'mock' if config.mock_mode() else 'live'}"],
                lang="en",
            )
            if alert:
                mailer.send_email(alert["to"], alert["subject"], alert["html"], alert["text"], kind="owner_alert")
        except Exception as exc:
            db.audit_log(actor="fulfilment", action="email_error", sensitivity="public", details={"order_id": order_id, "kind": "owner_alert", "error": str(exc)[:300]})
    except Exception as exc:
        db.update_report_order(order_id, status="failed", error_message=str(exc)[:500])
        db.audit_log(actor="fulfilment", action="report_failed", sensitivity="public", details={"order_id": order_id, "enterprise_number": ent, "error": str(exc)[:400]})
        try:
            alert = mailer.owner_alert_email(
                f"Report generation FAILED: {ent}",
                [f"Order: {order_id}", f"Buyer: {order.get('email') or '—'}", f"Error: {str(exc)[:300]}", "The report was not generated. Retry from the audit log."],
                lang="en",
            )
            if alert:
                mailer.send_email(alert["to"], alert["subject"], alert["html"], alert["text"], kind="owner_alert")
        except Exception:
            pass


def _start_report_fulfilment(order_id: str) -> None:
    # Serverless hosts freeze the process right after the response returns, so
    # background threads never finish there. Set PRAES_SYNC_FULFILMENT=1 to run
    # generation inline before responding (still stored and served normally).
    if config.flag("PRAES_SYNC_FULFILMENT", "false"):
        fulfill_report_order(order_id)
        return
    threading.Thread(target=fulfill_report_order, args=(order_id,), name=f"report-{order_id[:8]}", daemon=True).start()


def mock_pay_report(order_id: str) -> Dict[str, Any]:
    _assert_mock_pay_allowed()
    order = db.get_report_order(order_id)
    if not order:
        raise LookupError("order not found")
    if order["status"] == "ready":
        return {"ok": True, "mode": "mock", "status": "ready", "report_url": f"/report/{order['access_token']}?checkout=success", "message": "Simulated test payment already completed."}
    if order["status"] != "pending_payment":
        raise OrderStateError(f"order is {order['status']}, not awaiting payment")
    db.update_report_order(order_id, status="paid_generating", stripe_payment_intent_id=f"mock_pi_{uuid.uuid4().hex[:16]}")
    db.audit_log(
        actor="billing", action="mock_payment_simulated", sensitivity="public",
        details={"order_id": order_id, "amount_cents": order.get("amount_cents"), "note": "Simulated test checkout — no payment was taken; report generated for demo/QA."},
    )
    _start_report_fulfilment(order_id)
    return {
        "ok": True,
        "mode": "mock",
        "status": "paid_generating",
        "report_url": f"/report/{order['access_token']}?checkout=success",
        "message": "Simulated test checkout — no payment was taken.",
    }


def _run_first_radar_digest(subscription_id: int) -> None:
    """Serverless has no background scheduler: run the first digest inline."""
    if not config.flag("PRAES_SYNC_FULFILMENT", "false"):
        return
    try:
        import radar

        sub = db.get_radar_subscription(subscription_id)
        if sub and sub.get("status") == "active":
            radar.run_for_subscription(sub)
    except Exception as exc:
        db.audit_log(actor="billing", action="radar_error", sensitivity="public", details={"subscription_id": subscription_id, "error": str(exc)[:300]})


def mock_pay_radar(subscription_id: int) -> Dict[str, Any]:
    _assert_mock_pay_allowed()
    sub = db.get_radar_subscription(subscription_id)
    if not sub:
        raise LookupError("subscription not found")
    if sub["status"] == "active":
        return {"ok": True, "mode": "mock", "status": "active", "message": "Simulated subscription is already active."}
    if sub["status"] != "pending":
        raise OrderStateError(f"subscription is {sub['status']}, not awaiting payment")
    db.update_radar_subscription(
        subscription_id,
        status="active",
        stripe_subscription_id=f"mock_sub_{subscription_id}",
        stripe_customer_id=f"mock_cus_{subscription_id}",
        next_run_at=_now_iso(),  # the radar worker picks it up within seconds
    )
    db.audit_log(
        actor="billing", action="mock_subscription_activated", sensitivity="public",
        details={"subscription_id": subscription_id, "note": "Simulated test checkout — no payment was taken; weekly emails are draft-only in mock mode."},
    )
    sub = db.get_radar_subscription(subscription_id) or sub
    try:
        tpl = mailer.radar_welcome_email(sub)
        mailer.send_email(sub["email"], tpl["subject"], tpl["html"], tpl["text"], kind="radar_welcome")
    except Exception as exc:
        db.audit_log(actor="billing", action="email_error", sensitivity="public", details={"subscription_id": subscription_id, "kind": "radar_welcome", "error": str(exc)[:300]})
    _run_first_radar_digest(subscription_id)
    return {
        "ok": True, "mode": "mock", "status": "active",
        "message": "Simulated test checkout — no payment was taken. The first digest is drafted immediately (mock emails are draft-only).",
    }


# --------------------------------------------------------------------------- #
# Webhook verification + processing
# --------------------------------------------------------------------------- #
def _verify_signature_manual(payload: bytes, sig_header: str, secret: str, tolerance: int = 300) -> None:
    parts: Dict[str, List[str]] = {}
    for item in sig_header.split(","):
        if "=" in item:
            k, v = item.strip().split("=", 1)
            parts.setdefault(k, []).append(v)
    timestamps = parts.get("t") or []
    signatures = parts.get("v1") or []
    if not timestamps or not signatures:
        raise WebhookSignatureError("Malformed Stripe-Signature header.")
    try:
        ts = int(timestamps[0])
    except ValueError:
        raise WebhookSignatureError("Malformed Stripe-Signature timestamp.")
    if abs(int(time.time()) - ts) > tolerance:
        raise WebhookSignatureError("Stripe-Signature timestamp outside tolerance.")
    signed = f"{ts}.".encode("utf-8") + payload
    expected = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected, s) for s in signatures):
        raise WebhookSignatureError("Invalid Stripe-Signature.")


def verify_and_parse_webhook(payload: bytes, sig_header: Optional[str]) -> Dict[str, Any]:
    secret = config.stripe_webhook_secret()
    if not secret:
        raise BillingConfigError("STRIPE_WEBHOOK_SECRET is not configured; webhook rejected.")
    if not sig_header:
        raise WebhookSignatureError("Missing Stripe-Signature header.")
    verified = False
    try:
        import stripe  # type: ignore
        stripe.Webhook.construct_event(payload, sig_header, secret)
        verified = True
    except ImportError:
        pass
    except Exception as exc:
        raise WebhookSignatureError(f"Invalid Stripe-Signature: {exc}")
    if not verified:
        _verify_signature_manual(payload, sig_header, secret)
    try:
        event = json.loads(payload.decode("utf-8"))
    except Exception as exc:
        raise WebhookSignatureError("Webhook payload is not valid JSON.") from exc
    if not isinstance(event, dict) or not event.get("id") or not event.get("type"):
        raise WebhookSignatureError("Malformed Stripe event.")
    return event


def _obj(event: Dict[str, Any]) -> Dict[str, Any]:
    data = event.get("data") or {}
    obj = data.get("object") or {}
    return obj if isinstance(obj, dict) else {}


def _radar_from_event_object(obj: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    stripe_sub_id = obj.get("id") or obj.get("subscription")
    if isinstance(stripe_sub_id, dict):  # some API versions wrap subscription in an object
        stripe_sub_id = stripe_sub_id.get("id")
    if stripe_sub_id:
        sub = db.get_radar_subscription_by_session(str(stripe_sub_id))
        if sub:
            return sub
    meta = obj.get("metadata") or {}
    if meta.get("subscription_id"):
        try:
            return db.get_radar_subscription(int(meta["subscription_id"]))
        except (TypeError, ValueError):
            return None
    return None


_STRIPE_STATUS_MAP = {
    "active": "active", "trialing": "active",
    "past_due": "past_due", "unpaid": "past_due", "incomplete": "past_due",
    "canceled": "canceled", "incomplete_expired": "canceled", "paused": "past_due",
}


def _handle_checkout_completed(obj: Dict[str, Any]) -> str:
    meta = obj.get("metadata") or {}
    kind = meta.get("kind")
    if kind == "single_report":
        order_id = str(meta.get("order_id") or "")
        order = db.get_report_order(order_id)
        if not order:
            db.audit_log(actor="webhook", action="webhook_order_missing", sensitivity="public", details={"order_id": order_id})
            return "order_missing"
        if order["status"] in ("ready", "paid_generating"):
            return "already_processing"
        db.update_report_order(
            order_id,
            status="paid_generating",
            stripe_payment_intent_id=obj.get("payment_intent"),
            stripe_session_id=obj.get("id"),
        )
        db.audit_log(actor="webhook", action="report_payment_received", sensitivity="public", details={"order_id": order_id, "session_id": obj.get("id"), "amount_total": obj.get("amount_total"), "currency": obj.get("currency")})
        _start_report_fulfilment(order_id)
        return "report_paid_generating"
    if kind == "weekly_radar":
        try:
            sub_id = int(meta.get("subscription_id"))
        except (TypeError, ValueError):
            return "bad_subscription_metadata"
        sub = db.get_radar_subscription(sub_id)
        if not sub:
            return "subscription_missing"
        db.update_radar_subscription(
            sub_id,
            status="active",
            stripe_customer_id=obj.get("customer"),
            stripe_subscription_id=obj.get("subscription") or sub.get("stripe_subscription_id"),
            next_run_at=_now_iso(),
        )
        db.audit_log(actor="webhook", action="radar_subscription_activated", sensitivity="public", details={"subscription_id": sub_id, "stripe_subscription_id": obj.get("subscription")})
        sub = db.get_radar_subscription(sub_id) or sub
        try:
            tpl = mailer.radar_welcome_email(sub)
            mailer.send_email(sub["email"], tpl["subject"], tpl["html"], tpl["text"], kind="radar_welcome")
        except Exception as exc:
            db.audit_log(actor="webhook", action="email_error", sensitivity="public", details={"subscription_id": sub_id, "kind": "radar_welcome", "error": str(exc)[:300]})
        _run_first_radar_digest(sub_id)
        return "radar_activated"
    return "ignored_checkout_kind"


def _handle_subscription_change(obj: Dict[str, Any]) -> str:
    sub = _radar_from_event_object(obj)
    if not sub:
        return "subscription_not_found"
    stripe_status = str(obj.get("status") or "").lower()
    new_status = _STRIPE_STATUS_MAP.get(stripe_status, sub["status"])
    db.update_radar_subscription(
        sub["id"],
        status=new_status,
        stripe_customer_id=obj.get("customer") or sub.get("stripe_customer_id"),
        stripe_subscription_id=obj.get("id") or sub.get("stripe_subscription_id"),
    )
    db.audit_log(actor="webhook", action="radar_subscription_updated", sensitivity="public", details={"subscription_id": sub["id"], "stripe_status": stripe_status, "status": new_status})
    return f"subscription_{new_status}"


def _handle_invoice_failed(obj: Dict[str, Any]) -> str:
    sub_id = obj.get("subscription")
    if isinstance(sub_id, dict):
        sub_id = sub_id.get("id")
    if not sub_id:
        parent = obj.get("parent") or {}
        details = parent.get("subscription_details") or {}
        sub_id = details.get("subscription")
    if not sub_id:
        return "invoice_without_subscription"
    sub = db.get_radar_subscription_by_session(str(sub_id))
    if not sub:
        return "subscription_not_found"
    db.update_radar_subscription(sub["id"], status="past_due")
    db.audit_log(actor="webhook", action="radar_payment_failed", sensitivity="public", details={"subscription_id": sub["id"], "invoice_id": obj.get("id")})
    try:
        alert = mailer.owner_alert_email(
            "Radar subscription payment failed",
            [f"Subscription: #{sub['id']}", f"Customer: {sub['email']}", f"Stripe subscription: {sub_id}", "Status set to past_due."],
            lang="en",
        )
        if alert:
            mailer.send_email(alert["to"], alert["subject"], alert["html"], alert["text"], kind="owner_alert")
    except Exception:
        pass
    return "subscription_past_due"


def handle_stripe_event(event: Dict[str, Any]) -> Dict[str, Any]:
    """Process a verified Stripe event exactly once (idempotent on event id)."""
    event_id = str(event["id"])
    event_type = str(event["type"])
    if not db.claim_webhook_event(event_id, event_type):
        return {"received": True, "duplicate": True, "event_id": event_id, "type": event_type}
    try:
        obj = _obj(event)
        result = "ignored"
        if event_type == "checkout.session.completed":
            result = _handle_checkout_completed(obj)
        elif event_type in ("customer.subscription.updated", "customer.subscription.deleted"):
            result = _handle_subscription_change(obj)
        elif event_type == "invoice.payment_failed":
            result = _handle_invoice_failed(obj)
        db.finish_webhook_event(event_id, "processed")
        db.audit_log(actor="webhook", action="stripe_event", sensitivity="public", details={"event_id": event_id, "type": event_type, "result": result})
        return {"received": True, "duplicate": False, "event_id": event_id, "type": event_type, "result": result}
    except Exception as exc:
        db.finish_webhook_event(event_id, "failed")
        db.audit_log(actor="webhook", action="webhook_error", sensitivity="public", details={"event_id": event_id, "type": event_type, "error": str(exc)[:300]})
        raise


# --------------------------------------------------------------------------- #
# Customer billing portal (never lets anonymous callers enumerate portals)
# --------------------------------------------------------------------------- #
def request_billing_portal(email: str, lang: str = "nl") -> Dict[str, Any]:
    email = (email or "").strip()
    lang = "en" if lang == "en" else "nl"
    generic = {"ok": True, "message": "If this email is linked to an active subscription, a secure billing link will be sent to it."}
    if not _valid_email(email):
        raise ValueError("A valid email address is required. / Geldig e-mailadres vereist.")
    sub = db.get_radar_subscription_by_email(email)
    db.audit_log(actor="billing", action="billing_portal_requested", sensitivity="public", details={"subscription_found": bool(sub and sub.get("stripe_customer_id")), "mode": checkout_mode()})
    if not sub:
        return generic
    if checkout_mode() == "mock" or not sub.get("stripe_customer_id"):
        try:
            tpl = mailer.billing_portal_request_email(email, lang)
            mailer.send_email(email, tpl["subject"], tpl["html"], tpl["text"], kind="billing_portal_generic")
        except Exception as exc:
            db.audit_log(actor="billing", action="email_error", sensitivity="public", details={"kind": "billing_portal", "error": str(exc)[:300]})
        return generic
    try:
        session = _stripe_post("/billing_portal/sessions", {
            "customer": sub["stripe_customer_id"],
            "return_url": config.stripe_billing_portal_return_url(),
        })
        url = session.get("url")
        if url:
            tpl = mailer.billing_portal_email(email, url, lang)
            mailer.send_email(email, tpl["subject"], tpl["html"], tpl["text"], kind="billing_portal")
    except Exception as exc:
        db.audit_log(actor="billing", action="billing_portal_error", sensitivity="public", details={"error": str(exc)[:300]})
    return generic
