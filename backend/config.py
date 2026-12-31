"""Central configuration for the public Praes radar + the internal deal workspace.

Everything is read from environment variables at call time, so `.env`, tests and
Docker overrides all behave predictably. No secrets are ever hardcoded here.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def flag(name: str, default: str = "false") -> bool:
    return env(name, default).strip().lower() in ("1", "true", "yes", "on")


def int_env(name: str, default: int) -> int:
    try:
        return int(float(env(name, str(default)) or default))
    except (TypeError, ValueError):
        return default


def float_env(name: str, default: float) -> float:
    try:
        return float(env(name, str(default)) or default)
    except (TypeError, ValueError):
        return default


# --------------------------------------------------------------------------- #
# pricing (display + server-side bookkeeping; Stripe Price IDs decide charges)
# --------------------------------------------------------------------------- #
# Praes is fully free: all reports and the weekly sector radar cost nothing.
PRICING_EUR: Dict[str, int] = {
    "report_eur": 0,
    "radar_weekly_eur": 0,
    "radar_custom_eur": 0,
}
REPORT_AMOUNT_CENTS = PRICING_EUR["report_eur"] * 100
CURRENCY = "EUR"
VAT_NOTE = ""

VERDICT_LABELS: Dict[str, List[str]] = {
    "nl": [
        "Aantrekkelijk om te onderzoeken",
        "Voorzichtig verder kijken",
        "Hoog risico / Overslaan",
    ],
    "en": [
        "Attractive to explore",
        "Proceed with caution",
        "High risk / Pass",
    ],
}

# --------------------------------------------------------------------------- #
# sector presets for the weekly radar
# --------------------------------------------------------------------------- #
SECTOR_PRESETS: List[Dict[str, Any]] = [
    {
        "id": "hvac",
        "label_nl": "HVAC / Installatietechniek",
        "label_en": "HVAC & installation engineering",
        "nace_prefixes": ["4322"],
        "legacy_nace_prefixes": ["4322"],
    },
    {
        "id": "it",
        "label_nl": "IT-diensten",
        "label_en": "IT services",
        "nace_prefixes": ["6210", "6220", "6290", "6310"],
        "legacy_nace_prefixes": ["6201", "6202", "6209", "6311"],
    },
    {
        "id": "accounting",
        "label_nl": "Boekhouding / Trust",
        "label_en": "Accounting & trust services",
        "nace_prefixes": ["6920", "6432"],
        "legacy_nace_prefixes": ["6920", "6432"],
    },
    {
        "id": "logistics",
        "label_nl": "Logistiek",
        "label_en": "Logistics",
        "nace_prefixes": ["4941", "5210", "5231"],
        "legacy_nace_prefixes": ["4941", "5210", "5229"],
    },
    {
        "id": "construction",
        "label_nl": "Bouw / Renovatie",
        "label_en": "Construction & renovation",
        "nace_prefixes": ["4100", "4335", "4399"],
        "legacy_nace_prefixes": ["4120", "4339", "4399"],
    },
    {
        "id": "maintenance",
        "label_nl": "Industriële onderhoudsdiensten",
        "label_en": "Industrial maintenance services",
        "nace_prefixes": ["3312", "3320"],
        "legacy_nace_prefixes": ["3312", "3320"],
    },
]

REGIONS: List[Dict[str, str]] = [
    {"id": "all", "label_nl": "Heel België", "label_en": "All of Belgium"},
    {"id": "flanders", "label_nl": "Vlaanderen", "label_en": "Flanders"},
    {"id": "brussels", "label_nl": "Brussel", "label_en": "Brussels"},
    {"id": "wallonia", "label_nl": "Wallonië", "label_en": "Wallonia"},
]

def sector_preset_ids() -> List[str]:
    return [p["id"] for p in SECTOR_PRESETS]


def nace_codes_for_sectors(codes: List[str]) -> List[str]:
    """Turn preset IDs and/or raw NACE prefixes into a list of NACE prefixes."""
    prefixes: List[str] = []
    for raw in codes or []:
        value = str(raw or "").strip().lower()
        if not value:
            continue
        if value in SECTOR_PRESETS_BY_ID:
            prefixes.extend(SECTOR_PRESETS_BY_ID[value]["nace_prefixes"])
        elif value.replace("-", "").isdigit() and 2 <= len(value) <= 6:
            prefixes.append(value)
    # de-duplicate, keep order
    return list(dict.fromkeys(prefixes))


def mock_nace_prefixes(prefixes: List[str]) -> List[str]:
    """Extend NACE-BEL 2025 prefixes with the 2008 codes used by demo fixtures."""
    out = list(prefixes or [])
    for preset in SECTOR_PRESETS:
        if any(p in preset["nace_prefixes"] for p in out):
            out.extend(preset.get("legacy_nace_prefixes") or [])
        else:
            for p in out:
                if p in (preset.get("legacy_nace_prefixes") or []):
                    out.extend(preset["nace_prefixes"])
    return list(dict.fromkeys(out))


SECTOR_PRESETS_BY_ID = {p["id"]: p for p in SECTOR_PRESETS}
REGION_IDS = {r["id"] for r in REGIONS}


# --------------------------------------------------------------------------- #
# runtime mode helpers (all dynamic, read at call time)
# --------------------------------------------------------------------------- #
def mock_mode() -> bool:
    return flag("MOCK_MODE", "true")


def is_production() -> bool:
    return env("APP_ENV", "development").strip().lower() == "production"


def public_data_mode() -> str:
    value = env("PUBLIC_DATA_MODE", "mock").strip().lower()
    return "live" if value == "live" else "mock"


def public_mock_allowed() -> bool:
    """Mock public-company fixtures are only allowed in local mock/demo mode.

    In production or whenever MOCK_MODE=false, public data must come from a
    real provider — never from fixtures.
    """
    return mock_mode() and not is_production() and public_data_mode() == "mock"


def base_url() -> str:
    return (env("APP_BASE_URL", "http://127.0.0.1:8000").strip() or "http://127.0.0.1:8000").rstrip("/")


def stripe_secret_key() -> str:
    return env("STRIPE_SECRET_KEY", "").strip()


def stripe_webhook_secret() -> str:
    return env("STRIPE_WEBHOOK_SECRET", "").strip()


def stripe_price_report() -> str:
    return env("STRIPE_PRICE_ID_REPORT", "").strip()


def stripe_price_radar_weekly() -> str:
    return env("STRIPE_PRICE_ID_RADAR_WEEKLY", "").strip()


def stripe_billing_portal_return_url() -> str:
    return env("STRIPE_BILLING_PORTAL_RETURN_URL", "").strip() or f"{base_url()}/"


def stripe_configured() -> bool:
    return bool(stripe_secret_key() and stripe_price_report() and stripe_price_radar_weekly())


def stripe_enabled_for_public_config() -> bool:
    """What the storefront should tell visitors: can they pay by card here?"""
    return not mock_mode() and stripe_configured()


def cache_ttl_hours() -> float:
    return max(0.0, float_env("CACHE_TTL_HOURS", 24.0))


def preview_rate_limit() -> int:
    return max(1, int_env("PREVIEW_RATE_LIMIT_PER_IP_PER_DAY", 10))


def report_rate_limit() -> int:
    return max(1, int_env("REPORT_RATE_LIMIT_PER_IP_PER_DAY", 25))


def radar_rate_limit() -> int:
    return max(1, int_env("RADAR_RATE_LIMIT_PER_IP_PER_DAY", 10))


def radar_scan_limit() -> int:
    return max(1, int_env("RADAR_SCAN_LIMIT", 10))


def radar_scan_workers() -> int:
    return max(1, min(8, int_env("RADAR_SCAN_WORKERS", 4)))


def trust_proxy_headers() -> bool:
    return flag("TRUST_PROXY_HEADERS", "false")


def app_password() -> str:
    return env("APP_PASSWORD", "")


# --------------------------------------------------------------------------- #
# legal / footer info (all optional placeholders, rendered on the site)
# --------------------------------------------------------------------------- #
def legal_info() -> Dict[str, str]:
    return {
        "company_legal_name": env("COMPANY_LEGAL_NAME", ""),
        "company_vat": env("COMPANY_VAT", ""),
        "company_address": env("COMPANY_ADDRESS", ""),
        "support_email": env("SUPPORT_EMAIL", ""),
    }


def pro_kit_url() -> str:
    return env("PRO_KIT_URL", "").strip()


def owner_notify_email() -> str:
    return env("OWNER_NOTIFY_EMAIL", "").strip()


def email_from() -> str:
    return env("EMAIL_FROM", "noreply@yourdomain.be").strip() or "noreply@yourdomain.be"


def email_provider() -> str:
    value = env("EMAIL_PROVIDER", "mock").strip().lower()
    return value if value in ("mock", "resend", "smtp") else "mock"


# --------------------------------------------------------------------------- #
# official Belgian data providers + deterministic report writer
# --------------------------------------------------------------------------- #
def kbo_ws_username() -> str:
    return env("KBO_WS_USERNAME", "").strip()


def kbo_ws_password() -> str:
    return env("KBO_WS_PASSWORD", "").strip()


def kbo_ws_url() -> str:
    return (
        env("KBO_WS_URL", "").strip()
        or "https://kbopub.economie.fgov.be/kbopubws180000/services/wsKBOPub"
    )


def nbb_api_key() -> str:
    return env("NBB_API_KEY", "").strip()


def nbb_api_base_url() -> str:
    return (env("NBB_API_BASE_URL", "").strip() or "https://ws.cbso.nbb.be").rstrip("/")


def public_report_writer() -> str:
    """'llm' (default) or explicitly 'deterministic' (no model key needed)."""
    value = env("PUBLIC_REPORT_WRITER", "llm").strip().lower()
    return value if value in ("llm", "deterministic") else "llm"
