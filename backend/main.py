"""Public FastAPI application for Praes: free dossiers and sector screening."""

from __future__ import annotations

import hashlib
import hmac
import os
import re
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

import config
import db
import kbo_adapter
import public_services
import reports
import seed_kbo

MEDIA_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MEDIA_PDF = "application/pdf"
FRONTEND_DIST = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend", "dist"))
DISCLAIMER = {
    "nl": "Analytische briefing op basis van openbare KBO/BCE- en NBB-gegevens. Geen juridisch, fiscaal, financieel of beleggingsadvies. Cijfers zijn historisch; controleer ze tijdens due diligence.",
    "en": "Analytical briefing based on public KBO/BCE and NBB filings. Not legal, tax, financial or investment advice. Figures are historical; verify them during due diligence.",
}


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    db.init_db()
    seed_kbo.ensure_kbo_seed()
    yield


app = FastAPI(
    title="Praes — Free Belgian M&A Screening",
    description="Free company screening and acquisition dossiers from public Belgian filings.",
    version="3.0.0",
    lifespan=lifespan,
)

extra_origins = [origin.strip() for origin in os.environ.get("CORS_ORIGINS", "").split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=extra_origins,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


def _client_ip(request: Request) -> str:
    if config.trust_proxy_headers():
        forwarded = request.headers.get("x-forwarded-for") or ""
        if forwarded.strip():
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _rate_limit(request: Request, action: str) -> None:
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    salt = config.env("IP_HASH_SALT", "") or "praes-public-rate-limit-v1"
    value = f"{day}:{action}:{_client_ip(request)}:{salt}"
    ip_hash = hashlib.sha256(value.encode("utf-8")).hexdigest()[:32]
    limit = config.report_rate_limit() if action == "report" else config.radar_rate_limit()
    allowed, count = db.increment_rate_limit(ip_hash, day, limit)
    if not allowed:
        db.audit_log(
            actor="rate_limit",
            action=f"{action}_rate_limited",
            sensitivity="public",
            details={"day": day, "count": count, "limit": limit},
        )
        raise HTTPException(
            status_code=429,
            detail="Daily limit reached. Please try again tomorrow. / Daglimiet bereikt; probeer het morgen opnieuw.",
            headers={"Retry-After": "3600"},
        )


def _provider_error(exc: Exception, context: str) -> HTTPException:
    db.audit_log(
        actor="public_api",
        action="public_data_error",
        sensitivity="public",
        details={"context": context, "error_type": type(exc).__name__, "error": str(exc)[:300]},
    )
    if isinstance(exc, kbo_adapter.KboValidationError):
        return HTTPException(status_code=400, detail=str(exc))
    if isinstance(exc, kbo_adapter.CompanyNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, kbo_adapter.ProviderConfigError):
        return HTTPException(status_code=503, detail=f"Public company data is not configured: {exc}")
    if isinstance(exc, kbo_adapter.ProviderError):
        return HTTPException(status_code=502, detail=f"The public data provider failed: {exc}")
    return HTTPException(status_code=500, detail="Unexpected error")


@app.get("/health")
def health() -> Dict[str, Any]:
    return {"status": "ok", "mode": "free-public-product", "time": datetime.now(timezone.utc).isoformat()}


@app.get("/api/public/config")
def public_config() -> Dict[str, Any]:
    mock_allowed = config.public_mock_allowed()
    return {
        "app_env": config.env("APP_ENV", "development"),
        "mock_mode": config.mock_mode(),
        "public_data_mode": config.public_data_mode(),
        "mock_public_data": mock_allowed,
        "data_provider": "mock" if mock_allowed else config.env("KBO_PROVIDER", "be_public").strip().lower(),
        "checkout_mode": "free",
        "free_mode": True,
        "stripe_enabled": False,
        "pricing": {"report_eur": 0, "radar_weekly_eur": 0, "radar_custom_eur": 0, "currency": "EUR", "vat_note": ""},
        "presets": config.SECTOR_PRESETS,
        "regions": config.REGIONS,
        "sample_companies": kbo_adapter.sample_companies() if mock_allowed else [],
        "legal": config.legal_info(),
        "verdict_labels": config.VERDICT_LABELS,
        "disclaimer": DISCLAIMER,
    }


@app.post("/api/public/report")
def create_report(payload: Dict[str, Any], request: Request, response: Response) -> Dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    _rate_limit(request, "report")
    try:
        result = public_services.create_free_report(payload or {})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise _provider_error(exc, "free_report")
    if result.get("status") == "failed":
        raise HTTPException(status_code=503, detail=result.get("message") or "The dossier could not be generated.")
    return result


@app.post("/api/public/radar")
def create_radar(payload: Dict[str, Any], request: Request, response: Response) -> Dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    _rate_limit(request, "radar")
    try:
        return public_services.create_free_radar(payload or {})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise _provider_error(exc, "free_radar")


@app.get("/api/public/radar/{token}")
def get_radar(token: str, response: Response) -> Dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    if len(token) < 12:
        raise HTTPException(status_code=404, detail="screening not found")
    subscription = db.get_radar_subscription_by_token(token)
    if not subscription:
        raise HTTPException(status_code=404, detail="screening not found")
    lang = "en" if subscription.get("lang") == "en" else "nl"
    sector_labels = []
    for raw in subscription.get("sector_nace_codes") or []:
        code = str(raw or "").strip().lower()
        preset = config.SECTOR_PRESETS_BY_ID.get(code)
        if preset:
            sector_labels.append(preset["label_nl" if lang == "nl" else "label_en"])
        elif code:
            sector_labels.append(f"NACE {code}")
    return {
        "status": subscription.get("status"),
        "lang": lang,
        "company_name": subscription.get("company_name"),
        "region": subscription.get("region") or "all",
        "sector_nace_codes": subscription.get("sector_nace_codes") or [],
        "sector_labels": sector_labels,
        "min_equity_eur": subscription.get("min_equity_eur"),
        "min_net_income_eur": subscription.get("min_net_income_eur"),
        "min_years_active": subscription.get("min_years_active"),
        "matches": subscription.get("last_matches") or [],
        "meta": subscription.get("last_meta") or {},
        "last_run_at": subscription.get("last_run_at"),
        "next_run_at": subscription.get("next_run_at"),
        "created_at": subscription.get("created_at"),
        "export_url": f"/api/public/radar/exports/{token}" if subscription.get("last_export_path") else None,
    }


def _verify_cron(request: Request) -> None:
    secret = config.env("CRON_SECRET", "").strip()
    if secret:
        authorization = request.headers.get("authorization", "")
        if not hmac.compare_digest(authorization, f"Bearer {secret}"):
            raise HTTPException(status_code=401, detail="invalid cron secret")
    elif config.is_production():
        user_agent = request.headers.get("user-agent", "").lower()
        if request.headers.get("x-vercel-cron") != "1" and not user_agent.startswith("vercel-cron"):
            raise HTTPException(status_code=403, detail="cron only")


@app.get("/api/cron/radar")
def run_radar_cron(request: Request, response: Response) -> Dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    _verify_cron(request)
    import radar
    results = radar.run_due_subscriptions()
    summary = [
        {key: result.get(key) for key in ("subscription_id", "new_matches", "candidates_scanned", "errors", "error") if result.get(key) is not None}
        for result in results
    ]
    return {"ok": True, "processed": len(summary), "results": summary}


@app.get("/api/public/reports/{access_token}")
def get_report(access_token: str, response: Response) -> Dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    if len(access_token) < 16:
        raise HTTPException(status_code=404, detail="report not found")
    order = db.get_report_order_by_token(access_token)
    if not order:
        raise HTTPException(status_code=404, detail="report not found")
    company = order.get("company_snapshot") or {}
    result = {
        "status": order.get("status"),
        "lang": order.get("lang", "nl"),
        "company_name": company.get("name"),
        "formatted_number": company.get("formatted_number"),
        "enterprise_number": order.get("enterprise_number"),
    }
    if order.get("status") == "ready":
        report = order.get("report") or {}
        result.update({
            "report": report,
            "generated_at": report.get("generated_at") or order.get("completed_at"),
            "mock_mode": bool(report.get("mock_mode")),
            "data_source": report.get("data_source"),
            "downloads": {"pdf": f"/api/public/reports/{access_token}/pdf", "xlsx": f"/api/public/reports/{access_token}/xlsx"},
        })
    elif order.get("status") == "failed":
        result["message"] = "Het dossier kon niet worden opgesteld." if order.get("lang") != "en" else "The dossier could not be generated."
    return result


def _download_report(access_token: str, kind: str) -> FileResponse:
    if len(access_token) < 16:
        raise HTTPException(status_code=404, detail="report not found")
    order = db.get_report_order_by_token(access_token)
    if not order:
        raise HTTPException(status_code=404, detail="report not found")
    if order.get("status") != "ready":
        raise HTTPException(status_code=409, detail="Dossier is not ready.")
    relative_path = order.get("pdf_path") if kind == "pdf" else order.get("xlsx_path")
    file_path = reports.resolve_report_file(relative_path)
    if not file_path:
        raise HTTPException(status_code=404, detail="file not available")
    company = order.get("company_snapshot") or {}
    safe_name = re.sub(r"[^A-Za-z0-9]+", "_", str(company.get("name") or order.get("enterprise_number") or "dossier")).strip("_")[:60] or "dossier"
    extension = "pdf" if kind == "pdf" else "xlsx"
    media_type = MEDIA_PDF if kind == "pdf" else MEDIA_XLSX
    return FileResponse(file_path, media_type=media_type, filename=f"Praes_{safe_name}.{extension}", headers={"Cache-Control": "no-store"})


@app.get("/api/public/reports/{access_token}/pdf")
def get_report_pdf(access_token: str) -> FileResponse:
    return _download_report(access_token, "pdf")


@app.get("/api/public/reports/{access_token}/xlsx")
def get_report_xlsx(access_token: str) -> FileResponse:
    return _download_report(access_token, "xlsx")


@app.get("/api/public/radar/exports/{token}")
def get_radar_export(token: str) -> FileResponse:
    if len(token) < 12:
        raise HTTPException(status_code=404, detail="export not found")
    subscription = db.get_radar_subscription_by_token(token)
    if not subscription or not subscription.get("last_export_path"):
        raise HTTPException(status_code=404, detail="export not found")
    file_path = reports.resolve_report_file(subscription.get("last_export_path"))
    if not file_path:
        raise HTTPException(status_code=404, detail="export not found")
    return FileResponse(file_path, media_type=MEDIA_XLSX, filename="Praes_sector_screening.xlsx", headers={"Cache-Control": "no-store"})


@app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
def api_not_found(rest: str) -> None:
    raise HTTPException(status_code=404, detail="not found")


if os.path.isfile(os.path.join(FRONTEND_DIST, "index.html")):
    DIST_ROOT = os.path.realpath(FRONTEND_DIST)
    INDEX_FILE = os.path.join(DIST_ROOT, "index.html")

    @app.api_route("/{full_path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def serve_frontend(full_path: str) -> FileResponse:
        if full_path:
            candidate = os.path.realpath(os.path.join(DIST_ROOT, full_path))
            if candidate.startswith(DIST_ROOT + os.sep) and os.path.isfile(candidate):
                return FileResponse(candidate)
        return FileResponse(INDEX_FILE, media_type="text/html", headers={"Cache-Control": "no-cache"})
else:
    from fastapi.responses import HTMLResponse

    @app.get("/", include_in_schema=False)
    def frontend_missing() -> HTMLResponse:
        return HTMLResponse(
            "<!doctype html><meta charset='utf-8'><title>Praes</title>"
            "<body style='font-family:Inter,Arial,sans-serif;background:#f2efe8;color:#0c0e10;padding:48px;line-height:1.6'>"
            "<h1>Praes</h1><p>The web interface has not been built. Run <code>cd frontend && npm run build</code>.</p></body>",
            status_code=503,
        )
