"""Public Belgian company data adapter — KBO/BCE register + NBB annual accounts.

Providers
---------
- mock         : deterministic fictional fixtures (ONLY allowed in mock/demo mode;
                 never when MOCK_MODE=false, PUBLIC_DATA_MODE=live or APP_ENV=production)
- api_bce      : API BCE v2 (https://companybelgium.be/api/v2), documented endpoints
                 GET /enterprise/{num}, /enterprise/{num}/financial?years=3, /roles
- cbeapi       : CBEAPI (https://cbeapi.be/api), identity + NACE. The financial
                 statements schema of this third-party API is not machine-verified
                 here, so it is not guessed: API BCE or custom_http is recommended
                 when annual accounts are needed.
- custom_http  : your own endpoint returning the normalized company document.

Every number comes from the provider or is computed in Python (scoring.py). Missing
fields are None — never 0, never invented. Provider failures raise ProviderError;
configuration gaps raise ProviderConfigError naming the env var / field to confirm.
"""

from __future__ import annotations

import base64
import calendar
import csv
import datetime as dt
import hashlib
import io
import json
import re
import secrets
import uuid
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote
from xml.sax.saxutils import escape as xml_escape

import config
import db

# --------------------------------------------------------------------------- #
# exceptions
# --------------------------------------------------------------------------- #


class KboValidationError(ValueError):
    """Invalid Belgian enterprise number (format or mod-97 check digit)."""


class CompanyNotFoundError(LookupError):
    """The provider does not know this enterprise number."""


class ProviderError(RuntimeError):
    """The external provider failed (network, HTTP status, unexpected payload)."""


class ProviderConfigError(ProviderError):
    """The provider is not configured correctly; the message says what to fix."""


# --------------------------------------------------------------------------- #
# validation / normalisation helpers
# --------------------------------------------------------------------------- #
_NUM_RE = re.compile(r"^\d{10}$")


def normalize_enterprise_number(raw: Any) -> str:
    """Return the 10-digit Belgian enterprise number or raise KboValidationError.

    Accepts 0403.170.701, BE0403170701, be 0403 170 701, 0403-170-701, ...
    """
    s = re.sub(r"[\s.\-]", "", str(raw or "").strip().upper())
    if s.startswith("BE"):
        s = s[2:]
    if not _NUM_RE.match(s):
        raise KboValidationError(
            "Invalid enterprise number: enter 10 digits, e.g. 0403.170.701 or BE0403170701. "
            "/ Ongeldig ondernemingsnummer: gebruik 10 cijfers (bv. 0403.170.701)."
        )
    if s[0] not in ("0", "1"):
        raise KboValidationError(
            "Invalid enterprise number: a Belgian KBO/BCE number starts with 0 or 1. "
            "/ Een Belgisch KBO-nummer begint met 0 of 1."
        )
    if 97 - (int(s[:8]) % 97) != int(s[8:]):
        raise KboValidationError(
            "Invalid enterprise number: the mod-97 check digit does not match. "
            "/ Ongeldig ondernemingsnummer: het controlecijfer (mod 97) klopt niet."
        )
    return s


def is_valid_enterprise_number(raw: Any) -> bool:
    try:
        normalize_enterprise_number(raw)
        return True
    except KboValidationError:
        return False


def format_enterprise_number(normalized: str) -> str:
    return f"{normalized[:4]}.{normalized[4:7]}.{normalized[7:]}"


def region_from_postal(postal_code: Optional[str]) -> Optional[str]:
    """Map a Belgian postal code to flanders / brussels / wallonia (best effort)."""
    if not postal_code:
        return None
    digits = re.sub(r"\D", "", str(postal_code))
    if len(digits) < 4:
        return None
    n = int(digits[:4])
    if 1000 <= n <= 1299:
        return "brussels"
    if 1300 <= n <= 1499 or 4000 <= n <= 7999:
        return "wallonia"
    if 1500 <= n <= 3999 or 8000 <= n <= 9999:
        return "flanders"
    return None


def _years_since(start_date: Optional[str]) -> Optional[int]:
    if not start_date:
        return None
    try:
        start = dt.date.fromisoformat(str(start_date)[:10])
    except ValueError:
        return None
    today = dt.date.today()
    if start > today:
        return 0
    return (today - start).days // 365


FINANCIAL_YEAR_DEFAULTS: Dict[str, Any] = {
    "year": None,
    "filing_model": None,
    "turnover_eur": None,
    "gross_margin_eur": None,
    "ebitda_eur": None,
    "operating_profit_eur": None,
    "depreciation_eur": None,
    "net_income_eur": None,
    "equity_eur": None,
    "total_assets_eur": None,
    "current_assets_eur": None,
    "short_term_debt_eur": None,
    "long_term_debt_eur": None,
    "cash_eur": None,
    "employees_fte": None,
    "filing_date": None,
    "is_late_filing": None,
}


def _normalize_year(raw: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(FINANCIAL_YEAR_DEFAULTS)
    for key in FINANCIAL_YEAR_DEFAULTS:
        if key in raw and raw[key] is not None:
            out[key] = raw[key]
    # numeric coercion (never turn missing/blank into 0)
    for key, default in FINANCIAL_YEAR_DEFAULTS.items():
        if key in ("year", "filing_model", "filing_date", "is_late_filing"):
            continue
        val = out.get(key)
        if val is not None and not isinstance(val, bool):
            try:
                out[key] = float(val)
            except (TypeError, ValueError):
                out[key] = None
    if out.get("year") is not None:
        try:
            out["year"] = int(out["year"])
        except (TypeError, ValueError):
            out["year"] = None
    return out


def finalize_company(company: Dict[str, Any], provider: str) -> Dict[str, Any]:
    """Fill every normalized field explicitly (None/[] when unknown) and sort years."""
    num = normalize_enterprise_number(company.get("enterprise_number"))
    years = [_normalize_year(y) for y in (company.get("financial_years") or [])]
    years = [y for y in years if y.get("year") is not None]
    years.sort(key=lambda y: int(y["year"]), reverse=True)
    out: Dict[str, Any] = {
        "enterprise_number": num,
        "formatted_number": format_enterprise_number(num),
        "name": company.get("name"),
        "legal_form": company.get("legal_form"),
        "status": company.get("status"),
        "start_date": company.get("start_date"),
        "years_active": _years_since(company.get("start_date")),
        "municipality": company.get("municipality"),
        "postal_code": company.get("postal_code"),
        "region": company.get("region") or region_from_postal(company.get("postal_code")),
        "nace_codes": list(company.get("nace_codes") or []),
        "website": company.get("website"),
        "company_size_category": company.get("company_size_category"),
        "financial_years": years[:3],
        "management_roles": list(company.get("management_roles") or []),
        "recent_gazette_events": list(company.get("recent_gazette_events") or []),
        "data_source": provider,
        "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    if not out["name"]:
        raise ProviderError("Provider response has no company name; refusing to continue without identity data.")
    return out


# --------------------------------------------------------------------------- #
# Mock fixtures — fictional Belgian SMEs (clearly marked data_source="mock")
# Enterprise numbers pass the real mod-97 check so the UI flow is identical.
# --------------------------------------------------------------------------- #
def _fy(
    year: int,
    *,
    turnover: Optional[float] = None,
    gross_margin: Optional[float] = None,
    operating_profit: Optional[float] = None,
    depreciation: Optional[float] = None,
    net_income: Optional[float] = None,
    equity: Optional[float] = None,
    total_assets: Optional[float] = None,
    current_assets: Optional[float] = None,
    short_term_debt: Optional[float] = None,
    long_term_debt: Optional[float] = None,
    cash: Optional[float] = None,
    employees: Optional[float] = None,
    filing_date: Optional[str] = None,
    is_late_filing: Optional[bool] = None,
    filing_model: Optional[str] = "full",
) -> Dict[str, Any]:
    return {
        "year": year,
        "filing_model": filing_model,
        "turnover_eur": turnover,
        "gross_margin_eur": gross_margin,
        "ebitda_eur": None,
        "operating_profit_eur": operating_profit,
        "depreciation_eur": depreciation,
        "net_income_eur": net_income,
        "equity_eur": equity,
        "total_assets_eur": total_assets,
        "current_assets_eur": current_assets,
        "short_term_debt_eur": short_term_debt,
        "long_term_debt_eur": long_term_debt,
        "cash_eur": cash,
        "employees_fte": employees,
        "filing_date": filing_date,
        "is_late_filing": is_late_filing,
    }


def _mock_companies() -> Dict[str, Dict[str, Any]]:
    n = lambda code, label: {"code": code, "label": label}  # noqa: E731
    companies: List[Dict[str, Any]] = [
        {
            "enterprise_number": "0437123471",
            "name": "Vandermeer HVAC & Installaties",
            "legal_form": "Besloten vennootschap (BV)",
            "status": "active",
            "start_date": "2009-04-15",
            "municipality": "Antwerpen",
            "postal_code": "2018",
            "region": "flanders",
            "website": "https://vandermeerhvac.be",
            "nace_codes": [n("43220", "Installatie van verwarming, klimaatregeling en ventilatie")],
            "company_size_category": "small",
            "financial_years": [
                _fy(2025, turnover=10_400_000, gross_margin=3_016_000, operating_profit=1_392_000, depreciation=116_000, net_income=962_000, equity=3_520_000, total_assets=6_000_000, current_assets=4_250_000, short_term_debt=1_850_000, long_term_debt=630_000, cash=1_140_000, employees=42, filing_date="2026-05-12", is_late_filing=False),
                _fy(2024, turnover=9_600_000, gross_margin=2_736_000, operating_profit=1_236_000, depreciation=108_000, net_income=842_000, equity=3_050_000, total_assets=5_600_000, current_assets=3_950_000, short_term_debt=1_800_000, long_term_debt=750_000, cash=920_000, employees=39, filing_date="2025-05-20", is_late_filing=False),
                _fy(2023, turnover=8_900_000, gross_margin=2_492_000, operating_profit=1_101_500, depreciation=100_000, net_income=738_000, equity=2_650_000, total_assets=5_200_000, current_assets=3_650_000, short_term_debt=1_750_000, long_term_debt=800_000, cash=780_000, employees=36, filing_date="2024-05-28", is_late_filing=False),
            ],
            "management_roles": [
                {"role": "Bestuurder", "name": "L. Peeters", "start_date": "2025-11-18", "end_date": None},
                {"role": "Bestuurder", "name": "M. Claes", "start_date": "2019-09-01", "end_date": "2026-03-05"},
                {"role": "Zaakvoerder", "name": "J. Vandermeer", "start_date": "2009-04-15", "end_date": "2025-11-18"},
            ],
            "recent_gazette_events": [
                {"date": "2026-05-12", "type": "Annual accounts filed", "summary": "FY2025 annual accounts filed (full schema)."},
                {"date": "2026-03-05", "type": "Director change", "summary": "Resignation of director M. Claes."},
                {"date": "2025-11-18", "type": "Director change", "summary": "J. Vandermeer steps down; L. Peeters appointed director."},
            ],
        },
        {
            "enterprise_number": "0744122335",
            "name": "Bracke IT Solutions",
            "legal_form": "Besloten vennootschap (BV)",
            "status": "active",
            "start_date": "2015-06-01",
            "municipality": "Gent",
            "postal_code": "9000",
            "region": "flanders",
            "website": "https://brackeit.be",
            "nace_codes": [n("62010", "Programmeren van computerprogramma's")],
            "company_size_category": "small",
            "financial_years": [
                _fy(2025, turnover=4_250_000, gross_margin=1_870_000, operating_profit=620_000, depreciation=44_000, net_income=436_000, equity=1_940_000, total_assets=2_820_000, current_assets=2_260_000, short_term_debt=530_000, long_term_debt=90_000, cash=1_050_000, employees=29, filing_date="2026-04-22", is_late_filing=False),
                _fy(2024, turnover=3_950_000, gross_margin=1_698_500, operating_profit=548_000, depreciation=40_000, net_income=384_000, equity=1_680_000, total_assets=2_520_000, current_assets=2_000_000, short_term_debt=500_000, long_term_debt=120_000, cash=900_000, employees=27, filing_date="2025-04-18", is_late_filing=False),
                _fy(2023, turnover=3_600_000, gross_margin=1_512_000, operating_profit=486_000, depreciation=36_000, net_income=338_000, equity=1_420_000, total_assets=2_250_000, current_assets=1_780_000, short_term_debt=460_000, long_term_debt=150_000, cash=760_000, employees=24, filing_date="2024-04-30", is_late_filing=False),
            ],
            "management_roles": [
                {"role": "Bestuurder", "name": "T. Bracke", "start_date": "2015-06-01", "end_date": None},
                {"role": "Bestuurder", "name": "S. De Meyer", "start_date": "2015-06-01", "end_date": None},
            ],
            "recent_gazette_events": [
                {"date": "2026-04-22", "type": "Annual accounts filed", "summary": "FY2025 annual accounts filed."},
            ],
        },
        {
            "enterprise_number": "0699881427",
            "name": "Van Dijck & Co Accountants",
            "legal_form": "Besloten vennootschap (BV)",
            "status": "active",
            "start_date": "1998-01-12",
            "municipality": "Brugge",
            "postal_code": "8000",
            "region": "flanders",
            "website": "https://vandijckaccountants.be",
            "nace_codes": [n("69201", "Boekhoudkundige activiteiten")],
            "company_size_category": "small",
            "financial_years": [
                _fy(2025, turnover=2_800_000, gross_margin=1_400_000, operating_profit=455_000, depreciation=27_000, net_income=322_000, equity=1_450_000, total_assets=1_930_000, current_assets=1_480_000, short_term_debt=350_000, long_term_debt=90_000, cash=660_000, employees=18, filing_date="2026-05-04", is_late_filing=False),
                _fy(2024, turnover=2_700_000, gross_margin=1_350_000, operating_profit=442_000, depreciation=26_000, net_income=312_000, equity=1_300_000, total_assets=1_800_000, current_assets=1_380_000, short_term_debt=340_000, long_term_debt=100_000, cash=600_000, employees=18, filing_date="2025-05-06", is_late_filing=False),
                _fy(2023, turnover=2_600_000, gross_margin=1_300_000, operating_profit=420_000, depreciation=25_000, net_income=300_000, equity=1_150_000, total_assets=1_650_000, current_assets=1_250_000, short_term_debt=320_000, long_term_debt=120_000, cash=520_000, employees=17, filing_date="2024-05-09", is_late_filing=False),
            ],
            "management_roles": [
                {"role": "Bestuurder", "name": "K. Van Dijck", "start_date": "2025-10-02", "end_date": None},
                {"role": "Bestuurder", "name": "W. Van Dijck", "start_date": "1998-01-12", "end_date": "2025-10-02"},
            ],
            "recent_gazette_events": [
                {"date": "2026-04-21", "type": "Director change", "summary": "Representation powers amended after family succession."},
                {"date": "2025-10-02", "type": "Director change", "summary": "W. Van Dijck steps down; K. Van Dijck appointed director."},
                {"date": "2026-05-04", "type": "Annual accounts filed", "summary": "FY2025 annual accounts filed."},
            ],
        },
        {
            "enterprise_number": "0633774145",
            "name": "Meulemans Logistics",
            "legal_form": "Naamloze vennootschap (NV)",
            "status": "active",
            "start_date": "2004-03-01",
            "municipality": "Liège",
            "postal_code": "4000",
            "region": "wallonia",
            "website": "https://meulemanslogistics.be",
            "nace_codes": [n("49410", "Goederenvervoer over de weg")],
            "company_size_category": "small",
            "financial_years": [
                _fy(2025, turnover=18_200_000, gross_margin=2_366_000, operating_profit=310_000, depreciation=470_000, net_income=-120_000, equity=1_780_000, total_assets=11_200_000, current_assets=5_900_000, short_term_debt=6_700_000, long_term_debt=2_100_000, cash=410_000, employees=69, filing_date="2026-06-30", is_late_filing=False),
                _fy(2024, turnover=19_000_000, gross_margin=2_660_000, operating_profit=520_000, depreciation=460_000, net_income=110_000, equity=3_100_000, total_assets=12_600_000, current_assets=6_600_000, short_term_debt=5_900_000, long_term_debt=2_450_000, cash=560_000, employees=74, filing_date="2025-06-12", is_late_filing=False),
                _fy(2023, turnover=19_500_000, gross_margin=2_925_000, operating_profit=690_000, depreciation=450_000, net_income=250_000, equity=3_700_000, total_assets=12_800_000, current_assets=6_900_000, short_term_debt=5_600_000, long_term_debt=2_400_000, cash=700_000, employees=78, filing_date="2024-05-31", is_late_filing=False),
            ],
            "management_roles": [
                {"role": "Bestuurder", "name": "P. Meulemans", "start_date": "2004-03-01", "end_date": None},
                {"role": "Bestuurder", "name": "C. Leclercq", "start_date": "2016-02-01", "end_date": None},
            ],
            "recent_gazette_events": [
                {"date": "2025-09-18", "type": "Capital reduction", "summary": "Share capital reduced by EUR 1,200,000 to strengthen liquidity."},
                {"date": "2026-06-30", "type": "Annual accounts filed", "summary": "FY2025 annual accounts filed."},
            ],
        },
        {
            "enterprise_number": "0712550815",
            "name": "De Smet Bouw & Renovatie",
            "legal_form": "Besloten vennootschap (BV)",
            "status": "active",
            "start_date": "2011-05-19",
            "municipality": "Kortrijk",
            "postal_code": "8500",
            "region": "flanders",
            "website": "https://desmetbouw.be",
            "nace_codes": [n("41200", "Algemene bouw van residentiële gebouwen")],
            "company_size_category": "small",
            "financial_years": [
                _fy(2025, turnover=6_100_000, gross_margin=1_098_000, operating_profit=205_000, depreciation=90_000, net_income=96_000, equity=1_540_000, total_assets=3_700_000, current_assets=2_400_000, short_term_debt=1_780_000, long_term_debt=370_000, cash=190_000, employees=27, filing_date=None, is_late_filing=True),
                _fy(2024, turnover=6_400_000, gross_margin=1_216_000, operating_profit=350_000, depreciation=88_000, net_income=215_000, equity=1_480_000, total_assets=3_750_000, current_assets=2_520_000, short_term_debt=1_850_000, long_term_debt=400_000, cash=260_000, employees=29, filing_date="2025-11-20", is_late_filing=True),
                _fy(2023, turnover=6_900_000, gross_margin=1_380_000, operating_profit=430_000, depreciation=85_000, net_income=268_000, equity=1_350_000, total_assets=3_600_000, current_assets=2_450_000, short_term_debt=1_750_000, long_term_debt=420_000, cash=320_000, employees=31, filing_date="2024-06-14", is_late_filing=False),
            ],
            "management_roles": [
                {"role": "Bestuurder", "name": "B. De Smet", "start_date": "2011-05-19", "end_date": None},
            ],
            "recent_gazette_events": [
                {"date": "2025-11-20", "type": "Annual accounts filed", "summary": "FY2024 annual accounts filed late."},
            ],
        },
        {
            "enterprise_number": "0666542032",
            "name": "TecnoMaint Industriële Onderhoud",
            "legal_form": "Naamloze vennootschap (NV)",
            "status": "active",
            "start_date": "2007-09-03",
            "municipality": "Charleroi",
            "postal_code": "6000",
            "region": "wallonia",
            "website": "https://tecnomaint.be",
            "nace_codes": [n("33120", "Reparatie en onderhoud van machines")],
            "company_size_category": "small",
            "financial_years": [
                _fy(2025, turnover=9_200_000, gross_margin=2_392_000, operating_profit=640_000, depreciation=160_000, net_income=418_000, equity=3_100_000, total_assets=5_000_000, current_assets=3_560_000, short_term_debt=1_600_000, long_term_debt=400_000, cash=720_000, employees=46, filing_date="2026-05-15", is_late_filing=False),
                _fy(2024, turnover=8_600_000, gross_margin=2_236_000, operating_profit=600_000, depreciation=155_000, net_income=392_000, equity=2_760_000, total_assets=4_650_000, current_assets=3_300_000, short_term_debt=1_520_000, long_term_debt=450_000, cash=640_000, employees=44, filing_date="2025-05-17", is_late_filing=False),
                _fy(2023, turnover=8_100_000, gross_margin=2_025_000, operating_profit=520_000, depreciation=150_000, net_income=330_000, equity=2_450_000, total_assets=4_300_000, current_assets=3_050_000, short_term_debt=1_450_000, long_term_debt=480_000, cash=560_000, employees=41, filing_date="2024-05-11", is_late_filing=False),
            ],
            "management_roles": [
                {"role": "Bestuurder", "name": "A. Renard", "start_date": "2007-09-03", "end_date": None},
            ],
            "recent_gazette_events": [
                {"date": "2026-05-15", "type": "Annual accounts filed", "summary": "FY2025 annual accounts filed."},
            ],
        },
        {
            "enterprise_number": "0455667396",
            "name": "Atelier du Hainaut Maintenance",
            "legal_form": "Naamloze vennootschap (SA)",
            "status": "active",
            "start_date": "1998-02-17",
            "municipality": "La Louvière",
            "postal_code": "7100",
            "region": "wallonia",
            "website": "https://atelierduhainaut.be",
            "nace_codes": [n("33129", "Reparatie en onderhoud van andere machines")],
            "company_size_category": "small",
            "financial_years": [
                _fy(2025, turnover=7_200_000, gross_margin=1_080_000, operating_profit=-260_000, depreciation=200_000, net_income=-390_000, equity=-420_000, total_assets=4_350_000, current_assets=2_500_000, short_term_debt=2_800_000, long_term_debt=1_780_000, cash=70_000, employees=40, filing_date="2026-06-08", is_late_filing=False),
                _fy(2024, turnover=7_900_000, gross_margin=1_343_000, operating_profit=-60_000, depreciation=195_000, net_income=-180_000, equity=170_000, total_assets=4_700_000, current_assets=2_850_000, short_term_debt=2_700_000, long_term_debt=1_850_000, cash=110_000, employees=44, filing_date="2025-06-03", is_late_filing=False),
                _fy(2023, turnover=8_400_000, gross_margin=1_680_000, operating_profit=160_000, depreciation=190_000, net_income=30_000, equity=350_000, total_assets=4_900_000, current_assets=3_100_000, short_term_debt=2_650_000, long_term_debt=1_900_000, cash=180_000, employees=47, filing_date="2024-05-29", is_late_filing=False),
            ],
            "management_roles": [
                {"role": "Bestuurder", "name": "M. Dubois", "start_date": "1998-02-17", "end_date": None},
                {"role": "Bestuurder", "name": "F. Lambert", "start_date": "2023-01-15", "end_date": None},
            ],
            "recent_gazette_events": [
                {"date": "2026-06-08", "type": "Annual accounts filed", "summary": "FY2025 annual accounts filed."},
            ],
        },
        {
            "enterprise_number": "0763982193",
            "name": "Lenaerts IT Partners",
            "legal_form": "Besloten vennootschap (BV)",
            "status": "active",
            "start_date": "2018-10-01",
            "municipality": "Elsene",
            "postal_code": "1050",
            "region": "brussels",
            "website": "https://lenaertsit.be",
            "nace_codes": [n("62020", "Advies op het gebied van computerapparatuur")],
            "company_size_category": "micro",
            "financial_years": [
                _fy(2025, net_income=171_000, equity=640_000, total_assets=820_000, current_assets=660_000, short_term_debt=180_000, long_term_debt=0, cash=380_000, employees=10, filing_date="2026-09-12", is_late_filing=True, filing_model="micro"),
                _fy(2024, net_income=148_000, equity=520_000, total_assets=710_000, current_assets=560_000, short_term_debt=190_000, long_term_debt=0, cash=300_000, employees=9, filing_date="2025-10-14", is_late_filing=True, filing_model="micro"),
                _fy(2023, net_income=121_000, equity=420_000, total_assets=590_000, current_assets=430_000, short_term_debt=170_000, long_term_debt=0, cash=240_000, employees=8, filing_date="2024-10-30", is_late_filing=True, filing_model="micro"),
            ],
            "management_roles": [
                {"role": "Bestuurder", "name": "E. Lenaerts", "start_date": "2018-10-01", "end_date": None},
            ],
            "recent_gazette_events": [
                {"date": "2026-09-12", "type": "Annual accounts filed", "summary": "FY2025 micro-schema annual accounts filed (turnover not disclosed)."},
            ],
        },
        {
            "enterprise_number": "0833441123",
            "name": "Peeters Transport & Warehousing",
            "legal_form": "Naamloze vennootschap (NV)",
            "status": "active",
            "start_date": "2006-08-22",
            "municipality": "Antwerpen",
            "postal_code": "2030",
            "region": "flanders",
            "website": "https://peeterstransport.be",
            "nace_codes": [n("52290", "Overige ondersteunende activiteiten voor vervoer")],
            "company_size_category": "small",
            "financial_years": [
                _fy(2025, turnover=14_100_000, gross_margin=2_679_000, operating_profit=640_000, depreciation=440_000, net_income=372_000, equity=4_150_000, total_assets=9_900_000, current_assets=5_250_000, short_term_debt=3_900_000, long_term_debt=1_900_000, cash=680_000, employees=60, filing_date="2026-05-08", is_late_filing=False),
                _fy(2024, turnover=13_800_000, gross_margin=2_622_000, operating_profit=610_000, depreciation=430_000, net_income=350_000, equity=3_880_000, total_assets=9_700_000, current_assets=5_100_000, short_term_debt=3_950_000, long_term_debt=2_000_000, cash=600_000, employees=58, filing_date="2025-05-09", is_late_filing=False),
                _fy(2023, turnover=13_200_000, gross_margin=2_508_000, operating_profit=560_000, depreciation=420_000, net_income=310_000, equity=3_600_000, total_assets=9_400_000, current_assets=4_900_000, short_term_debt=3_900_000, long_term_debt=2_100_000, cash=520_000, employees=55, filing_date="2024-05-17", is_late_filing=False),
            ],
            "management_roles": [
                {"role": "Bestuurder", "name": "G. Peeters", "start_date": "2006-08-22", "end_date": None},
            ],
            "recent_gazette_events": [
                {"date": "2026-05-08", "type": "Annual accounts filed", "summary": "FY2025 annual accounts filed."},
            ],
        },
        {
            "enterprise_number": "0701556260",
            "name": "De Wilde Renovatie & Dakwerken",
            "legal_form": "Besloten vennootschap (BV)",
            "status": "active",
            "start_date": "2013-03-11",
            "municipality": "Gent",
            "postal_code": "9040",
            "region": "flanders",
            "website": "https://dewilderenovatie.be",
            "nace_codes": [n("43999", "Overige gespecialiseerde bouwactiviteiten")],
            "company_size_category": "micro",
            "financial_years": [
                _fy(2025, turnover=2_380_000, gross_margin=618_800, operating_profit=128_000, depreciation=44_000, net_income=92_000, equity=780_000, total_assets=1_330_000, current_assets=930_000, short_term_debt=540_000, long_term_debt=150_000, cash=130_000, employees=15, filing_date="2026-06-19", is_late_filing=False, filing_model="abbreviated"),
                _fy(2024, turnover=2_320_000, gross_margin=672_800, operating_profit=218_000, depreciation=42_000, net_income=150_000, equity=700_000, total_assets=1_270_000, current_assets=890_000, short_term_debt=590_000, long_term_debt=175_000, cash=170_000, employees=15, filing_date="2025-06-25", is_late_filing=False, filing_model="abbreviated"),
                _fy(2023, turnover=2_150_000, gross_margin=645_000, operating_profit=205_000, depreciation=40_000, net_income=142_000, equity=610_000, total_assets=1_180_000, current_assets=820_000, short_term_debt=560_000, long_term_debt=190_000, cash=150_000, employees=14, filing_date="2024-06-21", is_late_filing=False, filing_model="abbreviated"),
            ],
            "management_roles": [
                {"role": "Bestuurder", "name": "D. De Wilde", "start_date": "2013-03-11", "end_date": None},
            ],
            "recent_gazette_events": [
                {"date": "2026-06-19", "type": "Annual accounts filed", "summary": "FY2025 annual accounts filed (abbreviated schema)."},
            ],
        },
    ]
    return {c["enterprise_number"]: finalize_company(c, "mock") for c in companies}


_MOCK: Optional[Dict[str, Dict[str, Any]]] = None


def _mock_db() -> Dict[str, Dict[str, Any]]:
    global _MOCK
    if _MOCK is None:
        _MOCK = _mock_companies()
    return _MOCK


def sample_companies() -> List[Dict[str, str]]:
    """Sample KBO numbers for the storefront chips (only when mock data is allowed)."""
    if not config.public_mock_allowed():
        return []
    out = []
    for num in ("0437123471", "0763982193", "0712550815", "0699881427", "0633774145"):
        c = _mock_db().get(num)
        if c:
            out.append({
                "enterprise_number": num,
                "formatted_number": c["formatted_number"],
                "name": c["name"],
            })
    return out


# --------------------------------------------------------------------------- #
# HTTP helper (httpx, timeout, 2 retries with exponential backoff on 429/5xx)
# --------------------------------------------------------------------------- #
def _http_get_json(
    url: str,
    headers: Dict[str, str],
    timeout: float,
    what: str,
) -> Tuple[int, Any]:
    try:
        import httpx
    except ImportError as exc:  # pragma: no cover - dependency is in requirements.txt
        raise ProviderConfigError("The 'httpx' package is required for live KBO providers.") from exc

    last_error: Optional[Exception] = None
    for attempt in range(3):  # 1 try + 2 retries
        try:
            resp = httpx.get(url, headers=headers, timeout=timeout, follow_redirects=False)
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                import time as _time

                _time.sleep(1.0 * (2 ** attempt))
                continue
            try:
                body = resp.json()
            except Exception:
                body = None
            return resp.status_code, body
        except Exception as exc:  # network / timeout
            last_error = exc
            if attempt < 2:
                import time as _time

                _time.sleep(0.5 * (2 ** attempt))
                continue
    raise ProviderError(f"KBO provider request failed for {what}: {last_error}")


def _provider_name() -> str:
    name = config.env("KBO_PROVIDER", "mock").strip().lower() or "mock"
    if name not in ("mock", "be_public", "be_official", "api_bce", "cbeapi", "custom_http"):
        raise ProviderConfigError(
            f"Unknown KBO_PROVIDER '{name}'. Use mock | be_public | be_official | api_bce | cbeapi | custom_http."
        )
    return name


# --------------------------------------------------------------------------- #
# Provider: API BCE v2 (https://api-bce.be/en/docs/enterprise)
# --------------------------------------------------------------------------- #
def _api_bce_call(path: str, what: str) -> Tuple[int, Any]:
    base = (config.env("KBO_API_BASE_URL", "").strip() or "https://companybelgium.be/api/v2").rstrip("/")
    key = config.env("KBO_API_KEY", "").strip()
    secret = config.env("KBO_API_SECRET", "").strip()
    if not key or not secret:
        raise ProviderConfigError(
            "KBO_PROVIDER=api_bce needs KBO_API_KEY and KBO_API_SECRET "
            "(sent as X-API-Key and X-API-Secret headers; see https://api-bce.be/en/docs/authentication)."
        )
    timeout = config.float_env("KBO_API_TIMEOUT_SECONDS", 15.0)
    headers = {"X-API-Key": key, "X-API-Secret": secret, "Accept": "application/json"}
    return _http_get_json(base + path, headers, timeout, what)


def _fetch_api_bce(ent: str) -> Dict[str, Any]:
    status, body = _api_bce_call(f"/enterprise/{ent}", f"enterprise {ent}")
    if status == 404:
        raise CompanyNotFoundError("Enterprise number not found in the KBO/BCE register.")
    if status in (401, 403):
        raise ProviderConfigError(
            f"API BCE refused the credentials for /enterprise/{{num}} (HTTP {status}). Check KBO_API_KEY / KBO_API_SECRET."
        )
    if status != 200 or not isinstance(body, dict) or body.get("success") is not True or not isinstance(body.get("data"), dict):
        raise ProviderConfigError(
            f"Unexpected API BCE response for /enterprise/{{num}} (HTTP {status}). "
            "Expected envelope {success: true, data: {...}} — confirm against https://api-bce.be/en/docs/enterprise."
        )
    d = body["data"]

    # Annual accounts (NBB). 404 = no filing yet (valid); 403 = plan limitation (error).
    fin_status, fin_body = _api_bce_call(f"/enterprise/{ent}/financial?years=3", f"financials {ent}")
    fin_data: Dict[str, Any] = {}
    if fin_status == 200 and isinstance(fin_body, dict) and isinstance(fin_body.get("data"), dict):
        fin_data = fin_body["data"]
    elif fin_status == 404:
        fin_data = {}
    elif fin_status == 403:
        raise ProviderConfigError(
            "API BCE returned 403 for /enterprise/{num}/financial — your plan does not include annual accounts."
        )
    else:
        raise ProviderError(f"API BCE financial endpoint failed for {ent} (HTTP {fin_status}).")

    # Roles / governance (optional endpoint; 403/404 are tolerated, data stays empty).
    roles_raw: List[Dict[str, Any]] = []
    roles_status, roles_body = _api_bce_call(f"/enterprise/{ent}/roles", f"roles {ent}")
    if roles_status == 200 and isinstance(roles_body, dict) and isinstance(roles_body.get("data"), dict):
        src = roles_body["data"].get("source") or {}
        for r in roles_body["data"].get("roles") or []:
            if not isinstance(r, dict):
                continue
            roles = r.get("roles") or []
            role_label = ", ".join(str(x) for x in roles) if isinstance(roles, list) and roles else None
            if not role_label:
                continue
            roles_raw.append({
                "role": role_label,
                "name": r.get("fullName"),
                "start_date": (src.get("publicationDate") or "")[:10] or None,
                "end_date": None,
            })

    return normalize_api_bce(ent, d, fin_data, roles_raw)


def normalize_api_bce(ent: str, d: Dict[str, Any], fin: Dict[str, Any], roles: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Map the documented API BCE v2 payload to the normalized schema."""
    addr = d.get("addressDetail") or {}
    activities: List[Dict[str, str]] = []
    for a in (d.get("activities") or []) + (d.get("secondaryActivities") or []):
        if isinstance(a, dict) and a.get("naceCode"):
            activities.append({"code": str(a["naceCode"]), "label": a.get("description") or ""})
    langs = d.get("languages") or {}
    region = (langs.get("region") or "").lower() or region_from_postal(addr.get("zipcode"))
    if region not in ("flanders", "brussels", "wallonia"):
        region = region_from_postal(addr.get("zipcode"))
    postal = addr.get("zipcode")
    status_raw = str(d.get("statusCode") or d.get("status") or "").upper()
    status = "active" if status_raw in ("AC", "ACTIVE") else "stopped"

    # financial series: documented fields year, profitLoss, turnover, equity, grossMargin, totalAssets, debts, employees
    years: List[Dict[str, Any]] = []
    ratios = {str(r.get("year")): r for r in (fin.get("ratios") or []) if isinstance(r, dict)}
    for s in fin.get("series") or []:
        if not isinstance(s, dict) or s.get("year") is None:
            continue
        year = int(s["year"])
        years.append({
            "year": year,
            "filing_model": None,
            "turnover_eur": s.get("turnover"),
            "gross_margin_eur": s.get("grossMargin"),
            "ebitda_eur": None,
            "operating_profit_eur": None,
            "depreciation_eur": None,
            "net_income_eur": s.get("profitLoss"),
            "equity_eur": s.get("equity"),
            "total_assets_eur": s.get("totalAssets"),
            "current_assets_eur": None,
            "short_term_debt_eur": None,
            "long_term_debt_eur": None,
            "cash_eur": None,
            "employees_fte": s.get("employees"),
            "filing_date": (s.get("exerciseEnd") or "")[:10] or None,
            "is_late_filing": None,
        })

    nace_list = activities or [{"code": "", "label": ""}]
    company = {
        "enterprise_number": ent,
        "name": d.get("name"),
        "legal_form": d.get("juridicalForm"),
        "status": status,
        "start_date": (d.get("startDate") or "")[:10] or None,
        "municipality": addr.get("city") or addr.get("municipalityFr"),
        "postal_code": postal,
        "region": region,
        "nace_codes": [n for n in nace_list if n.get("code")],
        "website": d.get("website"),
        "company_size_category": ((fin.get("companySize") or {}).get("size") or "").lower() or None,
        "financial_years": years,
        "management_roles": roles,
        "recent_gazette_events": [],
    }
    return finalize_company(company, "api_bce")


# --------------------------------------------------------------------------- #
# Provider: CBEAPI (https://cbeapi.be/api) — identity + NACE
# Verified against the public sample response on cbeapi.be (July 2026 crawl):
#   GET {base}/companies/{cbe_number} -> { data: [ { cbe_number, cbe_number_formatted,
#     denomination, juridical_form, status, address{street, street_number, post_code,
#     city, country_code}, contact_infos{web}, nace_activities[{code, description}] } ] }
# NOTE: the financial-statements schema of CBEAPI is not machine-verified from the
# public docs; it is therefore NOT guessed. Use api_bce or custom_http when annual
# accounts are required.
# --------------------------------------------------------------------------- #
def _fetch_cbeapi(ent: str) -> Dict[str, Any]:
    base = (config.env("KBO_API_BASE_URL", "").strip() or "https://cbeapi.be/api").rstrip("/")
    key = config.env("KBO_API_KEY", "").strip()
    if not key:
        raise ProviderConfigError(
            "KBO_PROVIDER=cbeapi needs KBO_API_KEY (sent as 'Authorization: Bearer <key>')."
        )
    timeout = config.float_env("KBO_API_TIMEOUT_SECONDS", 15.0)
    headers = {"Authorization": f"Bearer {key}", "Accept": "application/json"}
    status, body = _http_get_json(f"{base}/companies/{ent}?lang=nl", headers, timeout, f"company {ent}")
    if status == 404:
        raise CompanyNotFoundError("Enterprise number not found in the CBE register.")
    if status in (401, 403):
        raise ProviderConfigError(f"CBEAPI refused the API key (HTTP {status}). Check KBO_API_KEY.")
    if status != 200 or not isinstance(body, dict) or "data" not in body:
        raise ProviderConfigError(
            f"Unexpected CBEAPI response for /companies/{{number}} (HTTP {status}). "
            "Expected {data: [...]} — confirm against https://cbeapi.be/docs/api."
        )
    data = body["data"]
    if isinstance(data, list):
        if not data:
            raise CompanyNotFoundError("Enterprise number not found in the CBE register.")
        d = data[0]
    elif isinstance(data, dict):
        d = data
    else:
        raise ProviderConfigError("CBEAPI returned an unexpected 'data' type; confirm the schema.")
    if not isinstance(d, dict) or not (d.get("denomination") or d.get("name")):
        raise ProviderConfigError(
            "CBEAPI company record has no 'denomination' field; confirm the endpoint/schema at https://cbeapi.be/docs/api."
        )
    addr = d.get("address") or {}
    activities = []
    for a in d.get("nace_activities") or []:
        if isinstance(a, dict) and a.get("code"):
            activities.append({"code": str(a["code"]), "label": a.get("description") or ""})
    contact = d.get("contact_infos") or {}
    company = {
        "enterprise_number": ent,
        "name": d.get("denomination") or d.get("name"),
        "legal_form": d.get("juridical_form"),
        "status": "active" if str(d.get("status") or "").lower() in ("active", "actief", "ac") else str(d.get("status") or "").lower() or None,
        "start_date": (d.get("start_date") or "")[:10] or None,
        "municipality": addr.get("city"),
        "postal_code": addr.get("post_code") or addr.get("postal_code"),
        "region": region_from_postal(addr.get("post_code") or addr.get("postal_code")),
        "nace_codes": activities,
        "website": contact.get("web") or contact.get("website"),
        "company_size_category": None,
        "financial_years": [],
        "management_roles": [],
        "recent_gazette_events": [],
    }
    return finalize_company(company, "cbeapi")


# --------------------------------------------------------------------------- #
# Provider: custom_http — your own endpoint returning the normalized contract
# --------------------------------------------------------------------------- #
def _fetch_custom_http(ent: str) -> Dict[str, Any]:
    base = config.env("KBO_API_BASE_URL", "").strip().rstrip("/")
    if not base:
        raise ProviderConfigError("KBO_PROVIDER=custom_http needs KBO_API_BASE_URL (e.g. https://data.yourdomain.be).")
    timeout = config.float_env("KBO_API_TIMEOUT_SECONDS", 15.0)
    headers = {"Accept": "application/json"}
    key = config.env("KBO_API_KEY", "").strip()
    if key:
        headers["X-API-Key"] = key
    status, body = _http_get_json(f"{base}/company/{ent}", headers, timeout, f"company {ent}")
    if status == 404:
        raise CompanyNotFoundError("Enterprise number not found by the custom KBO endpoint.")
    if status != 200 or not isinstance(body, dict):
        raise ProviderError(f"custom_http provider failed for {ent} (HTTP {status}).")
    d = body.get("data") if isinstance(body.get("data"), dict) else body
    if not isinstance(d, dict) or not (d.get("name") or d.get("enterprise_number")):
        raise ProviderConfigError(
            "custom_http response must contain {name, enterprise_number, start_date, financial_years:[...]} "
            "— confirm the contract in DEPLOY.md."
        )
    if not isinstance(d.get("financial_years"), list):
        raise ProviderConfigError("custom_http response must include 'financial_years' as a list (may be empty).")
    d = dict(d)
    d.setdefault("enterprise_number", ent)
    return finalize_company(d, "custom_http")


# --------------------------------------------------------------------------- #
# Provider: be_official — free official Belgian sources
#   - KBO/BCE Public Search SOAP (identity, NACE, address, functions)
#   - NBB CBSO Authentic Data Query (annual accounts, JSON-XBRL)
# Never guesses missing figures: absent rubrics stay None.
# --------------------------------------------------------------------------- #
_KBO_SOAP_NS = {
    "soapenv": "http://schemas.xmlsoap.org/soap/envelope/",
    "wsse": "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd",
    "wsu": "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd",
    "mes": "http://economie.fgov.be/kbopub/webservices/v1/messages",
    "dat": "http://economie.fgov.be/kbopub/webservices/v1/datamodel",
}


def _norm_ws(value: Any) -> str:
    return " ".join(str(value or "").split())


def _iso_date(value: Any) -> Optional[str]:
    """Return YYYY-MM-DD for KBO timestamps such as 1968-01-01+01:00."""
    if value is None:
        return None
    text = _norm_ws(value)[:10]
    try:
        dt.date.fromisoformat(text)
    except ValueError:
        return None
    return text


def _kbo_soap_envelope(ent: str, username: str, password: str, language: str = "nl") -> str:
    """Build a ReadEnterprise SOAP request with WS-Security UsernameToken digest."""
    now = dt.datetime.now(dt.timezone.utc)
    created = now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"
    expires_dt = now + dt.timedelta(minutes=5)
    expires = expires_dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{expires_dt.microsecond // 1000:03d}Z"
    nonce = secrets.token_bytes(16)
    digest = base64.b64encode(
        hashlib.sha1(nonce + created.encode("utf-8") + password.encode("utf-8")).digest()
    ).decode("ascii")
    nonce_b64 = base64.b64encode(nonce).decode("ascii")
    request_id = str(uuid.uuid4())
    lang = "fr" if language == "fr" else "nl"
    ns = _KBO_SOAP_NS
    return (
        f'<soapenv:Envelope xmlns:soapenv="{ns["soapenv"]}" xmlns:wsse="{ns["wsse"]}" '
        f'xmlns:wsu="{ns["wsu"]}" xmlns:mes="{ns["mes"]}" xmlns:dat="{ns["dat"]}">'
        "<soapenv:Header>"
        "<wsse:Security>"
        f"<wsu:Timestamp><wsu:Created>{created}</wsu:Created><wsu:Expires>{expires}</wsu:Expires></wsu:Timestamp>"
        "<wsse:UsernameToken>"
        f"<wsse:Username>{xml_escape(username)}</wsse:Username>"
        f"<wsse:Password>{digest}</wsse:Password>"
        f"<wsse:Nonce>{nonce_b64}</wsse:Nonce>"
        f"<wsu:Created>{created}</wsu:Created>"
        "</wsse:UsernameToken>"
        "</wsse:Security>"
        "<mes:RequestContext>"
        f"<mes:Id>{request_id}</mes:Id>"
        f"<mes:Language>{lang}</mes:Language>"
        "</mes:RequestContext>"
        "</soapenv:Header>"
        "<soapenv:Body>"
        "<mes:ReadEnterpriseRequest>"
        f"<dat:EnterpriseNumber>{xml_escape(str(ent))}</dat:EnterpriseNumber>"
        "</mes:ReadEnterpriseRequest>"
        "</soapenv:Body>"
        "</soapenv:Envelope>"
    )


def _xml_local(tag: Any) -> str:
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _xml_children(el: Optional[ET.Element], name: str) -> List[ET.Element]:
    if el is None:
        return []
    return [c for c in list(el) if _xml_local(c.tag) == name]


def _xml_child(el: Optional[ET.Element], name: str) -> Optional[ET.Element]:
    children = _xml_children(el, name)
    return children[0] if children else None


def _xml_text(el: Optional[ET.Element], name: str) -> str:
    child = _xml_child(el, name)
    return _norm_ws(child.text) if child is not None else ""


def _xml_text_of(el: Optional[ET.Element]) -> str:
    return _norm_ws(el.text) if el is not None else ""


def _xml_matches(root: ET.Element, name: str) -> List[ET.Element]:
    return [n for n in root.iter() if _xml_local(n.tag) == name]


def _xml_first(root: ET.Element, name: str) -> Optional[ET.Element]:
    matches = _xml_matches(root, name)
    return matches[0] if matches else None


def _description_value(descriptions: List[ET.Element], lang: str) -> Optional[str]:
    """Pick the value for `lang`, then nl, fr, then any language."""
    values: List[Tuple[str, str]] = []
    for desc in descriptions:
        value = _xml_text(desc, "Value")
        if not value:
            continue
        language = _xml_text(desc, "Language").lower()
        values.append((language, value))
    if not values:
        return None
    for preferred in (lang, "nl", "fr", ""):
        for language, value in values:
            if preferred == "" or language == preferred:
                return value
    return values[0][1]


def _container_description(container: Optional[ET.Element], lang: str) -> Optional[str]:
    if container is None:
        return None
    return _description_value(_xml_children(container, "Description"), lang)


def _parse_kbo_enterprise(xml_text: str, ent: str, lang: str = "nl") -> Dict[str, Any]:
    """Parse a ReadEnterpriseReply SOAP envelope into the normalized company fields."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ProviderError(f"KBO Public Search returned invalid XML: {exc}") from exc

    fault = _xml_first(root, "Fault")
    if fault is not None:
        messages: List[str] = []
        for node in fault.iter():
            if _xml_local(node.tag) in ("faultstring", "Text", "Message"):
                text = _norm_ws(node.text)
                if text and text not in messages:
                    messages.append(text)
        msg = " — ".join(messages) or "unknown SOAP fault"
        low = msg.lower()
        if any(k in low for k in ("security token", "authenticat", "not authorized", "unauthorized", "login", "password")):
            raise ProviderConfigError(
                f"KBO Public Search rejected the credentials ({msg}). "
                "Check KBO_WS_USERNAME / KBO_WS_PASSWORD and accept the terms in the KBO portal."
            )
        if any(k in low for k in ("terms", "conditions", "agreement", "accept")):
            raise ProviderConfigError(
                f"KBO Public Search requires accepting the terms of use in your KBO portal account ({msg})."
            )
        if any(k in low for k in ("quota", "balance is empty", "maximum allowed")):
            raise ProviderError(f"KBO Public Search quota exhausted ({msg}). Try again later.")
        raise ProviderError(f"KBO Public Search returned a SOAP fault: {msg}")

    reply_status = _xml_first(root, "ReplyStatus")
    status_code = _xml_text(reply_status, "Code")
    status_desc = _xml_text(reply_status, "Description")
    if status_code == "10001":
        status_code = "00001"
    elif status_code == "10003":
        status_code = "00003"

    if status_code == "00005":
        raise KboValidationError(
            "KBO Public Search rejected the enterprise number as invalid (code 00005)."
        )
    if status_code in ("00010", "00003"):
        raise CompanyNotFoundError("Enterprise number not found in the KBO/BCE register.")
    if status_code == "00014":
        raise CompanyNotFoundError("Enterprise number is cancelled in the KBO/BCE register.")
    if status_code == "00016":
        raise CompanyNotFoundError(
            "Enterprise number is registered in the KBO/BCE register but is not yet active."
        )
    if status_code and status_code != "00001":
        raise ProviderError(
            f"KBO Public Search error {status_code}: {status_desc or 'request failed'}"
        )

    enterprise = _xml_first(root, "Enterprise")
    if enterprise is None:
        if not status_code or status_code == "00001":
            raise CompanyNotFoundError("Enterprise number not found in the KBO/BCE register.")
        raise ProviderError("KBO Public Search response did not contain an Enterprise element.")

    # --- legal situation: prefer an active status over historic ST entries ---
    situations = _xml_children(enterprise, "JuridicalSituation")
    situation_statuses: List[Tuple[str, Optional[ET.Element]]] = []
    for s in situations:
        st = _xml_child(s, "Status")
        code = _xml_text(st, "Code").upper()
        situation_statuses.append((code, s))
    active_situation = None
    status: Optional[str] = None
    for preferred in ("AC", "BK", "JU"):
        active_situation = next((s for code, s in situation_statuses if code == preferred), None)
        if active_situation is not None:
            status = "active"
            break
    if active_situation is None and situation_statuses:
        active_situation = situation_statuses[0][1]
        status = "stopped"

    period = _xml_child(enterprise, "Period")
    start_date = _iso_date(_xml_text(period, "Begin"))
    if start_date is None and active_situation is not None:
        start_date = _iso_date(_xml_text(_xml_child(active_situation, "ValidityPeriod"), "Begin"))

    # --- name: legal name (001) preferred, then trade name / abbreviation ---
    denomination_terms: List[Tuple[str, str, str]] = []
    for den in _xml_children(enterprise, "Denomination"):
        code = _xml_text(den, "Code")
        for desc in _xml_children(den, "Description"):
            value = _xml_text(desc, "Value")
            if value:
                denomination_terms.append((code, _xml_text(desc, "Language").lower(), value))
    name: Optional[str] = None
    for preferred_code in ("001", "003", "002", "004"):
        for preferred_lang in (lang, "nl", "fr", ""):
            name = next(
                (
                    value
                    for code, language, value in denomination_terms
                    if code == preferred_code and (preferred_lang == "" or language == preferred_lang)
                ),
                None,
            )
            if name:
                break
        if name:
            break
    if not name:
        name = _description_value(_xml_children(enterprise, "PrimaryDenomination"), lang)

    # --- address: REGO (main office), not struck off ---
    addresses = _xml_children(enterprise, "Address")
    usable = [a for a in addresses if not _xml_text(a, "StrikingOff")]
    address_pool = usable or addresses

    def _address_rank(a: ET.Element) -> int:
        type_code = _xml_text(_xml_child(a, "TypeOfAddress"), "Code").upper()
        return 0 if type_code == "REGO" else 1

    chosen_address = sorted(address_pool, key=_address_rank)[0] if address_pool else None
    postal_code = _xml_text(chosen_address, "Zipcode") or None
    municipality = (
        _container_description(_xml_child(chosen_address, "Municipality"), lang)
        if chosen_address is not None
        else None
    )

    # --- contact: website (type 003), newest first ---
    contacts: List[Tuple[str, str, str]] = []
    for c in _xml_children(enterprise, "ContactInformation"):
        ctype = _xml_text(c, "ContactType")
        value = _xml_text(c, "Value")
        if ctype == "003" and value:
            contacts.append((_xml_text(c, "Begin"), value, ctype))
    contacts.sort(key=lambda x: x[0], reverse=True)
    website = contacts[0][1] if contacts else None

    # --- activities: keep the 003 activity group, latest version per code ---
    raw_activities: List[Dict[str, Any]] = []
    for a in _xml_children(enterprise, "Activity"):
        code = _xml_text(a, "Code")
        if not code:
            continue
        group = _xml_text(_xml_child(a, "ActivityGroupAdministration"), "ActivityGroup")
        version_raw = _xml_text(a, "Version")
        version = int(version_raw) if version_raw.isdigit() else 0
        classification = _xml_text(_xml_child(a, "ActivityClassification"), "Code").upper()
        raw_activities.append({
            "code": code,
            "group": group,
            "version": version,
            "classification": classification,
            "label": _container_description(a, lang) or "",
        })
    if any(a["group"] == "003" for a in raw_activities):
        raw_activities = [a for a in raw_activities if a["group"] == "003"]
    best_activity: Dict[str, Tuple[Tuple[int, int], Dict[str, Any]]] = {}
    for a in raw_activities:
        rank = (a["version"], 1 if a["classification"] == "MAIN" else 0)
        current = best_activity.get(a["code"])
        if current is None or rank > current[0]:
            best_activity[a["code"]] = (rank, a)
    activities = [v[1] for v in best_activity.values()]
    activities.sort(key=lambda a: 0 if a["classification"] == "MAIN" else 1)
    nace_codes = [{"code": a["code"], "label": a["label"]} for a in activities]

    # --- functions (directors / representation): active + recent changes ---
    cutoff = dt.date.today() - dt.timedelta(days=int(18 * 30.44))
    roles: List[Dict[str, Any]] = []
    seen_roles: set[Tuple[str, str, Optional[str]]] = set()
    for fn in _xml_children(enterprise, "Function"):
        striking = _xml_text(fn, "StrikingOff")
        fn_period = _xml_child(fn, "Period")
        period_end = _iso_date(_xml_text(fn_period, "End"))
        end_date = _iso_date(striking) or period_end
        if end_date is not None:
            try:
                if dt.date.fromisoformat(end_date) < cutoff:
                    continue
            except ValueError:
                pass
        active_flag = _xml_text(fn, "ActiveFlag").lower()
        if active_flag == "false":
            continue
        role = _container_description(fn, lang) or _xml_text(fn, "Code") or None
        if not role:
            continue
        person = _xml_child(fn, "Person")
        person_name: Optional[str] = None
        if person is not None:
            parts = [p for p in (_xml_text(person, "GivenName"), _xml_text(person, "Surname")) if p]
            person_name = " ".join(parts) or None
        if not person_name:
            legal_person = _xml_text(fn, "EnterpriseNumber")
            if legal_person:
                person_name = (
                    format_enterprise_number(legal_person)
                    if len(legal_person) == 10 and legal_person.isdigit()
                    else legal_person
                )
        if not person_name:
            continue
        start = _iso_date(_xml_text(fn_period, "Begin"))
        key = (role, person_name, start)
        if key in seen_roles:
            continue
        seen_roles.add(key)
        roles.append({
            "role": role,
            "name": person_name,
            "start_date": start,
            "end_date": end_date,
        })

    return {
        "enterprise_number": ent,
        "name": name,
        "legal_form": _container_description(_xml_child(enterprise, "JuridicalForm"), lang),
        "status": status,
        "start_date": start_date,
        "municipality": municipality,
        "postal_code": postal_code,
        "region": region_from_postal(postal_code),
        "nace_codes": nace_codes,
        "website": website,
        "company_size_category": None,
        "financial_years": [],
        "management_roles": roles,
        "recent_gazette_events": [],
    }


def _http_post_soap(
    url: str, body: str, headers: Dict[str, str], timeout: float, what: str
) -> Tuple[int, str]:
    try:
        import httpx
    except ImportError as exc:  # pragma: no cover - dependency is in requirements.txt
        raise ProviderConfigError("The 'httpx' package is required for live KBO providers.") from exc

    import time as _time

    last_error: Optional[Exception] = None
    for attempt in range(3):
        try:
            resp = httpx.post(
                url,
                content=body.encode("utf-8"),
                headers=headers,
                timeout=timeout,
                follow_redirects=False,
            )
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                if "Fault" not in resp.text and "faultstring" not in resp.text:
                    _time.sleep(0.5 * (2 ** attempt))
                    continue
            return resp.status_code, resp.text
        except Exception as exc:
            last_error = exc
            if attempt < 2:
                _time.sleep(0.5 * (2 ** attempt))
                continue
    raise ProviderError(f"KBO Public Search request failed for {what}: {last_error}")


def _fetch_kbo_enterprise_xml(ent: str, username: str, password: str, lang: str = "nl") -> str:
    timeout = config.float_env("KBO_API_TIMEOUT_SECONDS", 15.0)
    headers = {
        "Content-Type": "text/xml; charset=utf-8",
        "Accept": "text/xml",
        "SOAPAction": '"http://fgov.economie.be/kbopub/ReadEnterprise"',
    }
    body = _kbo_soap_envelope(ent, username, password, lang)
    status, text = _http_post_soap(config.kbo_ws_url(), body, headers, timeout, f"enterprise {ent}")
    if status in (401, 403):
        raise ProviderConfigError(
            f"KBO Public Search refused the credentials (HTTP {status}). "
            "Check KBO_WS_USERNAME / KBO_WS_PASSWORD."
        )
    if not text.strip():
        raise ProviderError(f"KBO Public Search returned an empty response (HTTP {status}).")
    if status >= 400 and "Envelope" not in text and "Fault" not in text:
        raise ProviderError(f"KBO Public Search returned HTTP {status}.")
    return text


# ---- NBB CBSO Authentic Data Query (JSON / JSON-XBRL) --------------------- #
_NBB_MODEL_TYPES: Dict[str, str] = {
    "m01": "abbreviated",
    "m04": "abbreviated",
    "m81": "abbreviated",
    "m02": "full",
    "m05": "full",
    "m82": "full",
    "m07": "micro",
    "m08": "micro",
    "m87": "micro",
}


def _nbb_headers(api_key: str, accept: str) -> Dict[str, str]:
    return {
        "NBB-CBSO-Subscription-Key": api_key,
        "X-Request-Id": str(uuid.uuid4()),
        "Accept": accept,
    }


def _ci_get(obj: Any, key: str) -> Any:
    if not isinstance(obj, dict):
        return None
    if key in obj:
        return obj[key]
    lowered = key.lower()
    for k, v in obj.items():
        if str(k).lower() == lowered:
            return v
    return None


def _nbb_model_schema(model: Any) -> Optional[str]:
    """Map an NBB model id to full/abbreviated/micro; non-statutory models -> None."""
    text = str(model or "").strip().lower()
    if not text:
        return None
    parts = text.split("-")
    if len(parts) > 1 and "o" in parts[1:]:
        return None  # "other documents" filings are not annual accounts
    return _NBB_MODEL_TYPES.get(parts[0])


def _nbb_reference_items(body: Any) -> List[Dict[str, Any]]:
    if isinstance(body, list):
        return [item for item in body if isinstance(item, dict)]
    if isinstance(body, dict):
        if _ci_get(body, "ReferenceNumber") is not None:
            return [body]
        for key in ("references", "items", "data", "value", "result", "results"):
            value = _ci_get(body, key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
            if isinstance(value, dict) and _ci_get(value, "ReferenceNumber") is not None:
                return [value]
        nested = [v for v in body.values() if isinstance(v, dict) and _ci_get(v, "ReferenceNumber") is not None]
        if nested:
            return nested
    return []


def _parse_nbb_references(body: Any) -> List[Dict[str, Any]]:
    """Normalize NBB reference objects to the fields needed to pick filings."""
    out: List[Dict[str, Any]] = []
    seen_refs: set[str] = set()
    for item in _nbb_reference_items(body):
        reference = _ci_get(item, "ReferenceNumber")
        if reference is None:
            continue
        reference = str(reference).strip()
        if not reference or reference in seen_refs:
            continue
        schema = _nbb_model_schema(_ci_get(item, "ModelType"))
        if schema is None:
            continue
        exercise = _ci_get(item, "ExerciseDates")
        if not isinstance(exercise, dict):
            exercise = {}
        end_raw = _ci_get(exercise, "endDate") or _ci_get(exercise, "EndDate") or _ci_get(exercise, "end")
        start_raw = _ci_get(exercise, "startDate") or _ci_get(exercise, "StartDate") or _ci_get(exercise, "start")
        end_date = _iso_date(end_raw)
        start_date = _iso_date(start_raw)
        deposit_date = _iso_date(_ci_get(item, "DepositDate"))
        year: Optional[int] = None
        if end_date:
            year = int(end_date[:4])
        elif start_date:
            year = int(start_date[:4])
        if year is None:
            continue
        seen_refs.add(reference)
        out.append({
            "reference": reference,
            "model": str(_ci_get(item, "ModelType") or "").strip(),
            "schema": schema,
            "start_date": start_date,
            "end_date": end_date,
            "deposit_date": deposit_date,
            "year": year,
        })
    return out


def _nbb_select_references(refs: List[Dict[str, Any]], max_candidates: int = 6) -> List[Dict[str, Any]]:
    """Latest filing per fiscal year (corrections replace older deposits), newest first."""
    best: Dict[int, Tuple[Tuple[str, str, str], Dict[str, Any]]] = {}
    for ref in refs:
        year = ref.get("year")
        if year is None:
            continue
        rank = (
            str(ref.get("end_date") or ""),
            str(ref.get("deposit_date") or ""),
            str(ref.get("reference") or ""),
        )
        current = best.get(year)
        if current is None or rank > current[0]:
            best[year] = (rank, ref)
    selected = [v[1] for v in best.values()]
    selected.sort(
        key=lambda r: (str(r.get("end_date") or ""), str(r.get("reference") or "")),
        reverse=True,
    )
    return selected[:max_candidates]


def _nbb_number(raw: Any) -> Optional[float]:
    if raw is None or isinstance(raw, bool):
        return None
    text = str(raw).strip().replace("\u00a0", "").replace(" ", "")
    if not text or text.lower() in ("n/a", "na", "-", "null", "none"):
        return None
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")
    if text.count(".") > 1:
        # Multiple dots without commas: treat as thousands separators.
        text = text.replace(".", "")
    try:
        return float(text)
    except ValueError:
        return None


def _nbb_rubric_values(rubrics: Any) -> Dict[str, str]:
    """Map rubric code -> current-period value (Period N or absent; never NM1)."""
    out: Dict[str, str] = {}
    if not isinstance(rubrics, list):
        return out
    for rubric in rubrics:
        if not isinstance(rubric, dict):
            continue
        code_raw = _ci_get(rubric, "Code")
        if code_raw is None:
            continue
        code = str(code_raw).strip().replace(" ", "")
        if not code:
            continue
        period_raw = _ci_get(rubric, "Period")
        period = str(period_raw).strip().upper() if period_raw is not None else ""
        if period and period != "N":
            continue
        value_raw = _ci_get(rubric, "Value")
        if value_raw is None:
            continue
        value = str(value_raw).strip()
        if not value:
            continue
        if code not in out:
            out[code] = value
    return out


def _add_calendar_months(value: dt.date, months: int) -> dt.date:
    total = value.year * 12 + (value.month - 1) + months
    year, month0 = divmod(total, 12)
    month = month0 + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return dt.date(year, month, day)


def _nbb_is_late(end_date: Optional[str], deposit_date: Optional[str]) -> Optional[bool]:
    if not end_date or not deposit_date:
        return None
    try:
        end = dt.date.fromisoformat(end_date[:10])
        deposited = dt.date.fromisoformat(deposit_date[:10])
    except ValueError:
        return None
    # Belgian companies must file within 7 months; allow a 30-day margin before flagging.
    deadline = _add_calendar_months(end, 7) + dt.timedelta(days=30)
    return deposited > deadline


def _map_nbb_accounting_data(body: Any, ref: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if not isinstance(body, dict):
        return None
    values = _nbb_rubric_values(_ci_get(body, "Rubrics"))
    if not values:
        return None

    def pick(*codes: str) -> Optional[float]:
        for code in codes:
            if code in values:
                parsed = _nbb_number(values[code])
                if parsed is not None:
                    return parsed
        return None

    turnover = pick("70")
    gross_margin = pick("9900")
    if gross_margin is None:
        cost_goods = pick("60")
        cost_services = pick("61")
        if turnover is not None and cost_goods is not None and cost_services is not None:
            gross_margin = round(turnover - cost_goods - cost_services, 2)
    operating_profit = pick("9901")
    depreciation = pick("630")
    net_income = pick("9904")
    equity = pick("10/15")
    total_assets = pick("20/58")
    current_assets = pick("29/58")
    short_term_debt = pick("42/48")
    long_term_debt = pick("17")
    cash = pick("54/58", "50/58")
    employees_fte = pick("9087", "1003")

    metrics = (
        turnover, gross_margin, operating_profit, depreciation, net_income, equity,
        total_assets, current_assets, short_term_debt, long_term_debt, cash, employees_fte,
    )
    if all(v is None for v in metrics):
        return None

    filing_date = ref.get("deposit_date")
    return {
        "year": ref.get("year"),
        "filing_model": ref.get("schema"),
        "turnover_eur": turnover,
        "gross_margin_eur": gross_margin,
        "ebitda_eur": None,
        "operating_profit_eur": operating_profit,
        "depreciation_eur": depreciation,
        "net_income_eur": net_income,
        "equity_eur": equity,
        "total_assets_eur": total_assets,
        "current_assets_eur": current_assets,
        "short_term_debt_eur": short_term_debt,
        "long_term_debt_eur": long_term_debt,
        "cash_eur": cash,
        "employees_fte": employees_fte,
        "filing_date": filing_date,
        "is_late_filing": _nbb_is_late(ref.get("end_date"), filing_date),
    }


def _fetch_nbb_financials(ent: str, api_key: str) -> List[Dict[str, Any]]:
    base = config.nbb_api_base_url()
    timeout = config.float_env("NBB_API_TIMEOUT_SECONDS", 20.0)

    ref_url = f"{base}/authentic/legalEntity/{ent}/references"
    status, body = _http_get_json(
        ref_url, _nbb_headers(api_key, "application/json"), timeout, f"NBB references {ent}"
    )
    if status in (401, 403):
        raise ProviderConfigError(
            f"NBB refused NBB_API_KEY for the authentic references endpoint (HTTP {status}). "
            "Check that the key is active and subscribed to the 'authentic' product."
        )
    if status == 404:
        return []
    if status == 429:
        raise ProviderError("NBB rate limit exceeded while fetching references. Try again later.")
    if status != 200:
        raise ProviderError(f"NBB references request failed for {ent} (HTTP {status}).")

    refs = _nbb_select_references(_parse_nbb_references(body))
    if not refs:
        return []

    years: List[Dict[str, Any]] = []
    for ref in refs:
        ref_number = ref["reference"]
        url = f"{base}/authentic/deposit/{quote(ref_number, safe='')}/accountingData"
        st, accounting = _http_get_json(
            url,
            _nbb_headers(api_key, "application/x.jsonxbrl"),
            timeout,
            f"NBB accounting data {ref_number}",
        )
        if st in (401, 403):
            raise ProviderConfigError(
                f"NBB refused NBB_API_KEY for the authentic accountingData endpoint (HTTP {st}). "
                "Check that the key is active and subscribed to the 'authentic' product."
            )
        if st == 429:
            raise ProviderError("NBB rate limit exceeded while fetching annual accounts. Try again later.")
        if st in (400, 404, 406, 415):
            continue  # no JSON-XBRL representation for this deposit (e.g. old or PDF-only)
        if st >= 500:
            raise ProviderError(f"NBB accountingData request failed for {ref_number} (HTTP {st}).")
        if st != 200:
            continue
        mapped = _map_nbb_accounting_data(accounting, ref)
        if mapped is None:
            continue
        years.append(mapped)
        if len(years) >= 3:
            break
    return years


def _fetch_be_official(ent: str) -> Dict[str, Any]:
    username = config.kbo_ws_username()
    password = config.kbo_ws_password()
    if not username or not password:
        raise ProviderConfigError(
            "KBO_PROVIDER=be_official needs KBO_WS_USERNAME and KBO_WS_PASSWORD "
            "(free KBO Public Search account: https://kbopub.economie.fgov.be/kbo-open-data/login?lang=nl)."
        )
    nbb_key = config.nbb_api_key()
    if not nbb_key:
        raise ProviderConfigError(
            "KBO_PROVIDER=be_official needs NBB_API_KEY "
            "(free NBB CBSO developer portal key for the 'authentic' product: https://developer.cbso.nbb.be/)."
        )
    xml_text = _fetch_kbo_enterprise_xml(ent, username, password, "nl")
    company = _parse_kbo_enterprise(xml_text, ent, "nl")
    company["financial_years"] = _fetch_nbb_financials(ent, nbb_key)
    return finalize_company(company, "be_official")




# --------------------------------------------------------------------------- #
# Provider: be_public — free official Belgian sources, no account required
#   - KBO/BCE Public Search (public consultation page: identity, address, NACE, functions)
#   - NBB CBSO consultation (published deposits + annual accounts CSV)
# Never guesses missing figures: absent rubrics stay None.
# --------------------------------------------------------------------------- #
class _HtmlNode:
    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag: str, attrs: Optional[List[Tuple[str, Any]]] = None, parent: Optional["_HtmlNode"] = None):
        self.tag = tag
        self.attrs = {str(k).lower(): (v or "") for k, v in (attrs or [])}
        self.children: List[Any] = []
        self.parent = parent


_HTML_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}


class _DomBuilder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = _HtmlNode("")
        self._stack: List[_HtmlNode] = [self.root]
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        tag = tag.lower()
        if tag in ("script", "style"):
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        node = _HtmlNode(tag, attrs, self._stack[-1])
        self._stack[-1].children.append(node)
        if tag not in _HTML_VOID:
            self._stack.append(node)

    def handle_startendtag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        tag = tag.lower()
        if tag in ("script", "style") or self._skip_depth:
            return
        self._stack[-1].children.append(_HtmlNode(tag, attrs, self._stack[-1]))

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in ("script", "style"):
            if self._skip_depth:
                self._skip_depth -= 1
            return
        if self._skip_depth:
            return
        for i in range(len(self._stack) - 1, 0, -1):
            if self._stack[i].tag == tag:
                del self._stack[i:]
                break

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        self._stack[-1].children.append(data)


def _dom_walk(node: _HtmlNode) -> List[_HtmlNode]:
    out: List[_HtmlNode] = []
    stack = [node]
    while stack:
        cur = stack.pop()
        out.append(cur)
        for child in reversed(cur.children):
            if isinstance(child, _HtmlNode):
                stack.append(child)
    return out


def _dom_find(node: _HtmlNode, tag: Optional[str] = None, node_id: Optional[str] = None) -> Optional[_HtmlNode]:
    for cur in _dom_walk(node):
        if tag and cur.tag != tag:
            continue
        if node_id and cur.attrs.get("id") != node_id:
            continue
        return cur
    return None


def _dom_collect(node: Any, out: List[str], skip_classes: Tuple[str, ...] = ()) -> None:
    if isinstance(node, str):
        out.append(re.sub(r"\s+", " ", node.replace("\xa0", " ")))
        return
    if not isinstance(node, _HtmlNode):
        return
    if node.tag in ("script", "style"):
        return
    classes = node.attrs.get("class", "").split()
    if skip_classes and any(c in skip_classes for c in classes):
        return
    if node.tag == "br":
        out.append("\n")
        return
    for child in node.children:
        _dom_collect(child, out, skip_classes)


def _dom_lines(node: Optional[_HtmlNode], skip_classes: Tuple[str, ...] = ()) -> List[str]:
    if node is None:
        return []
    parts: List[str] = []
    _dom_collect(node, parts, skip_classes)
    text = "".join(parts)
    lines = [_norm_ws(line) for line in text.split("\n")]
    return [line for line in lines if line]


def _dom_direct_rows(table: _HtmlNode) -> List[_HtmlNode]:
    rows: List[_HtmlNode] = []

    def walk(node: _HtmlNode) -> None:
        for child in node.children:
            if not isinstance(child, _HtmlNode):
                continue
            if child.tag == "tr":
                rows.append(child)
            elif child.tag != "table":
                walk(child)

    walk(table)
    return rows


def _dom_row_cells(row: _HtmlNode) -> List[_HtmlNode]:
    cells: List[_HtmlNode] = []

    def walk(node: _HtmlNode) -> None:
        for child in node.children:
            if not isinstance(child, _HtmlNode):
                continue
            if child.tag in ("td", "th"):
                cells.append(child)
            elif child.tag != "table":
                walk(child)

    walk(row)
    return cells


_KBO_MONTHS = {
    "januari": 1, "februari": 2, "maart": 3, "april": 4, "mei": 5, "juni": 6,
    "juli": 7, "augustus": 8, "september": 9, "oktober": 10, "november": 11, "december": 12,
    "jan": 1, "feb": 2, "mrt": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "sept": 9,
    "okt": 10, "nov": 11, "dec": 12,
    "janvier": 1, "février": 2, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6,
    "juillet": 7, "août": 8, "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11, "décembre": 12, "decembre": 12,
}


def _kbo_public_date(text: str) -> Optional[str]:
    raw = _norm_ws(text)
    raw = re.sub(r"^sinds\s+", "", raw, flags=re.I)
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", raw)
    if m:
        return _iso_date(m.group(0))
    m = re.search(r"(\d{1,2})\s+([A-Za-zÀ-ÿ.]+)\s+(\d{4})", raw)
    if m:
        month = _KBO_MONTHS.get(m.group(2).lower().rstrip("."))
        if month:
            try:
                return dt.date(int(m.group(3)), month, int(m.group(1))).isoformat()
            except ValueError:
                return None
    return None


def _kbo_public_nace(root: _HtmlNode) -> List[Dict[str, str]]:
    """Collect current NACE-BEL activities from the highest version Btw section."""
    sections: Dict[int, List[Tuple[str, str]]] = {}
    for table in _dom_walk(root):
        if table.tag != "table":
            continue
        version: Optional[int] = None
        for row in _dom_direct_rows(table):
            headings = [n for n in _dom_walk(row) if n.tag == "h2"]
            if headings:
                heading = " ".join(_dom_lines(headings[0]))
                m = re.match(r"^Btw-activiteiten\s+Nacebelcode\s+versie\s+(\d{4})", heading, re.I)
                version = int(m.group(1)) if m else None
                continue
            if version is None:
                continue
            cells = _dom_row_cells(row)
            if not cells:
                continue
            for line in _dom_lines(cells[0]):
                if not line.lower().startswith("btw"):
                    continue
                m = re.search(r"(\d{2}\.\d{3})\s*-\s*(.+)$", line)
                if not m:
                    continue
                code = m.group(1).replace(".", "")
                label = _norm_ws(m.group(2))
                label = re.sub(r"\s+Sinds\s+.*$", "", label)
                sections.setdefault(version, []).append((code, label))
    if not sections:
        return []
    latest = max(sections)
    seen: set[str] = set()
    out: List[Dict[str, str]] = []
    for code, label in sections[latest]:
        if code in seen:
            continue
        seen.add(code)
        out.append({"code": code, "label": label})
        if len(out) >= 12:
            break
    return out


def _kbo_public_person(cell: _HtmlNode) -> Optional[str]:
    parts: List[str] = []
    enterprise_numbers: List[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, str):
            parts.append(node.replace("\xa0", " "))
            return
        if not isinstance(node, _HtmlNode):
            return
        if node.tag == "a":
            m = re.search(r"ondernemingsnummer=(\d+)", node.attrs.get("href", ""))
            if m:
                digits = m.group(1)
                if digits.isdigit() and len(digits) <= 10:
                    digits = digits.zfill(10)
                    enterprise_numbers.append(format_enterprise_number(digits))
                else:
                    enterprise_numbers.append(digits)
                return
        for child in node.children:
            walk(child)

    walk(cell)
    raw = _norm_ws("".join(parts))
    raw = re.sub(r"\(\s*\)", "", raw)
    raw = raw.strip(" ,;")
    if raw:
        if "," in raw:
            surname, given = raw.split(",", 1)
            surname = _norm_ws(surname)
            given = _norm_ws(given).strip(" ,")
            if surname and given:
                return f"{given} {surname}"
        return raw
    return enterprise_numbers[0] if enterprise_numbers else None


def _parse_kbo_public_html(html_text: str, ent: str) -> Dict[str, Any]:
    """Parse the public KBO/BCE consultation page for one enterprise."""
    low = html_text.lower()
    if (
        "bestaat niet in kbo" in low
        or "bestaat niet in de kbo" in low
        or "geen gegevens van de entiteit gevonden" in low
        or "does not exist in the" in low
        or "n'existe pas" in low
    ):
        raise CompanyNotFoundError("Enterprise number not found in the KBO/BCE register.")
    try:
        builder = _DomBuilder()
        builder.feed(html_text)
        root = builder.root
    except Exception as exc:
        raise ProviderError(f"KBO Public Search returned unreadable HTML: {exc}") from exc

    info: Dict[str, _HtmlNode] = {}
    for table in _dom_walk(root):
        if table.tag != "table":
            continue
        for row in _dom_direct_rows(table):
            cells = _dom_row_cells(row)
            if len(cells) < 2:
                continue
            label = " ".join(_dom_lines(cells[0]))
            if label.endswith(":") and label not in info:
                info[label] = cells[1]
    if "Ondernemingsnummer:" not in info:
        raise ProviderError("KBO Public Search page did not contain company details.")

    number_lines = _dom_lines(info.get("Ondernemingsnummer:"))
    page_number = normalize_enterprise_number(number_lines[0]) if number_lines else None
    if page_number != ent:
        raise ProviderError("KBO Public Search returned a different enterprise number.")

    name_lines = _dom_lines(info.get("Naam:"), skip_classes=("upd",))
    name = name_lines[0] if name_lines else None
    if not name:
        alt = _dom_lines(info.get("Commerciële Naam:"), skip_classes=("upd",))
        name = alt[0] if alt else None

    status_lines = _dom_lines(info.get("Status:"), skip_classes=("upd",))
    status_text = (status_lines[0] if status_lines else "").lower()
    if "actief" in status_text:
        status: Optional[str] = "active"
    elif "stopgezet" in status_text or "werd stopgezet" in low:
        status = "stopped"
    else:
        status = None

    start_lines = _dom_lines(info.get("Begindatum:"), skip_classes=("upd",))
    start_date = _kbo_public_date(start_lines[0]) if start_lines else None

    form_lines = _dom_lines(info.get("Rechtsvorm:"), skip_classes=("upd",))
    legal_form = form_lines[0] if form_lines else None

    postal_code: Optional[str] = None
    municipality: Optional[str] = None
    addr_lines = _dom_lines(info.get("Adres van de zetel:"), skip_classes=("upd",))
    for line in addr_lines:
        m = re.match(r"^(\d{4})\s+(.+)$", line)
        if m:
            postal_code = m.group(1)
            municipality = _norm_ws(m.group(2))
            break

    website: Optional[str] = None
    site_node = info.get("Webadres:")
    if site_node is not None:
        site_text = " ".join(_dom_lines(site_node))
        if "geen gegevens" not in site_text.lower():
            for node in _dom_walk(site_node):
                href = node.attrs.get("href", "").strip() if node.tag == "a" else ""
                if href.lower().startswith(("http://", "https://")):
                    website = href
                    break
            if not website:
                lines = _dom_lines(site_node, skip_classes=("upd",))
                if lines and "geen gegevens" not in lines[0].lower():
                    website = lines[0]

    functions: List[Dict[str, Any]] = []
    fn_table = _dom_find(root, tag="table", node_id="toonfctie")
    if fn_table is not None:
        seen_roles: set[Tuple[str, str, Optional[str]]] = set()
        for row in _dom_direct_rows(fn_table):
            cells = _dom_row_cells(row)
            if len(cells) < 2:
                continue
            role = " ".join(_dom_lines(cells[0]))
            person = _kbo_public_person(cells[1])
            if not role or not person:
                continue
            start: Optional[str] = None
            if len(cells) >= 3:
                date_text = " ".join(_dom_lines(cells[2]))
                start = _kbo_public_date(date_text) if date_text else None
            key = (role, person, start)
            if key in seen_roles:
                continue
            seen_roles.add(key)
            functions.append({"role": role, "name": person, "start_date": start, "end_date": None})

    return {
        "enterprise_number": ent,
        "name": name,
        "legal_form": legal_form,
        "status": status,
        "start_date": start_date,
        "municipality": municipality,
        "postal_code": postal_code,
        "region": region_from_postal(postal_code),
        "nace_codes": _kbo_public_nace(root),
        "website": website,
        "company_size_category": None,
        "financial_years": [],
        "management_roles": functions,
        "recent_gazette_events": [],
    }


def _http_get_text(
    url: str,
    headers: Dict[str, str],
    timeout: float,
    what: str,
) -> Tuple[int, str]:
    try:
        import httpx
    except ImportError as exc:  # pragma: no cover - dependency is in requirements.txt
        raise ProviderConfigError("The 'httpx' package is required for live KBO providers.") from exc

    last_error: Optional[Exception] = None
    for attempt in range(3):  # 1 try + 2 retries
        try:
            resp = httpx.get(url, headers=headers, timeout=timeout, follow_redirects=True)
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                import time as _time

                _time.sleep(1.0 * (2 ** attempt))
                continue
            return resp.status_code, resp.text
        except Exception as exc:  # network / timeout
            last_error = exc
            if attempt < 2:
                import time as _time

                _time.sleep(0.5 * (2 ** attempt))
                continue
    raise ProviderError(f"Public data request failed for {what}: {last_error}")


_PUBLIC_USER_AGENT = "Praes/1.0 (+https://praes.vercel.app)"


def _fetch_kbo_public_html(ent: str, lang: str = "nl") -> str:
    timeout = config.float_env("KBO_API_TIMEOUT_SECONDS", 15.0)
    language = "fr" if lang == "fr" else "nl"
    url = f"https://kbopub.economie.fgov.be/kbopub/toonondernemingps.html?lang={language}&ondernemingsnummer={ent}"
    headers = {"Accept": "text/html,application/xhtml+xml", "User-Agent": _PUBLIC_USER_AGENT}
    status, text = _http_get_text(url, headers, timeout, f"KBO public page {ent}")
    if status == 404:
        raise CompanyNotFoundError("Enterprise number not found in the KBO/BCE register.")
    if status >= 400:
        raise ProviderError(f"KBO Public Search returned HTTP {status} for {ent}.")
    if not text.strip():
        raise ProviderError(f"KBO Public Search returned an empty page for {ent}.")
    return text


# ---- NBB public consultation (no subscription key needed) ----------------- #
_NBB_PUBLIC_BASE = "https://consult.cbso.nbb.be"


def _nbb_public_base() -> str:
    return (config.env("NBB_PUBLIC_BASE_URL", "").strip() or _NBB_PUBLIC_BASE).rstrip("/")


def _iso_from_timestamp(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return dt.date.fromisoformat(text[:10]).isoformat()
    except ValueError:
        return None


def _parse_nbb_public_deposits(body: Any) -> List[Dict[str, Any]]:
    if isinstance(body, dict):
        content = _ci_get(body, "content")
    elif isinstance(body, list):
        content = body
    else:
        content = None
    if not isinstance(content, list):
        return []
    out: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()
    for item in content:
        if not isinstance(item, dict):
            continue
        deposit_id = str(_ci_get(item, "id") or "").strip()
        if not deposit_id or deposit_id in seen_ids:
            continue
        status = str(_ci_get(item, "status") or "PUBLISHED").strip().upper()
        if status and status != "PUBLISHED":
            continue
        model_id = str(_ci_get(item, "modelId") or _ci_get(item, "model") or "").strip()
        schema = _nbb_model_schema(model_id)
        if schema is None:
            continue
        end_date = _iso_from_timestamp(_ci_get(item, "periodEndDate"))
        start_date = _iso_from_timestamp(_ci_get(item, "periodStartDate"))
        deposit_date = _iso_from_timestamp(_ci_get(item, "depositDate"))
        year: Optional[int] = None
        if end_date:
            year = int(end_date[:4])
        else:
            year_raw = _ci_get(item, "periodEndDateYear")
            try:
                year = int(year_raw) if year_raw is not None else None
            except (TypeError, ValueError):
                year = None
        if year is None:
            continue
        file_type = str(_ci_get(item, "importFileType") or "").strip().upper()
        migration = bool(_ci_get(item, "migration"))
        downloadable = file_type in ("XBRL", "ZIP") and not migration
        language = str(_ci_get(item, "language") or "").strip().upper()
        seen_ids.add(deposit_id)
        out.append({
            "id": deposit_id,
            "model_id": model_id,
            "schema": schema,
            "language": language,
            "year": year,
            "start_date": start_date,
            "end_date": end_date,
            "deposit_date": deposit_date,
            "reference": str(_ci_get(item, "reference") or "").strip() or None,
            "file_type": file_type,
            "migration": migration,
            "downloadable": downloadable,
        })
    return out


def _select_nbb_public_deposits(deposits: List[Dict[str, Any]], max_candidates: int = 3) -> List[Dict[str, Any]]:
    """Latest downloadable filing per fiscal year, preferring the Dutch deposit."""
    language_rank = {"NL": 4, "FR": 3, "EN": 2, "DE": 1}
    best: Dict[int, Tuple[Tuple[str, int, str], Dict[str, Any]]] = {}
    for dep in deposits:
        if not dep.get("downloadable"):
            continue
        year = dep.get("year")
        if year is None:
            continue
        rank = (
            str(dep.get("deposit_date") or ""),
            language_rank.get(str(dep.get("language") or "").upper(), 0),
            str(dep.get("id") or ""),
        )
        current = best.get(year)
        if current is None or rank > current[0]:
            best[year] = (rank, dep)
    selected = [v[1] for v in best.values()]
    selected.sort(key=lambda d: (str(d.get("end_date") or ""), str(d.get("deposit_date") or ""), str(d.get("id") or "")), reverse=True)
    return selected[:max_candidates]


def _parse_nbb_public_csv(csv_text: str) -> Dict[str, Any]:
    """Parse the NBB consultation CSV: metadata rows + rubric code/value rows."""
    meta: Dict[str, str] = {}
    rubrics: List[Dict[str, str]] = []
    reader = csv.reader(io.StringIO(csv_text))
    for row in reader:
        if len(row) < 2:
            continue
        key = str(row[0] or "").strip()
        value = str(row[1] or "").strip()
        if not key:
            continue
        if re.match(r"^[0-9][0-9A-Za-z/]*$", key):
            if value != "":
                rubrics.append({"Code": key, "Value": value, "Period": "N"})
        else:
            meta[key.lower()] = value
    return {"meta": meta, "rubrics": rubrics}


def _map_nbb_public_csv(csv_text: str, deposit: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    parsed = _parse_nbb_public_csv(csv_text)
    rubrics = parsed["rubrics"]
    meta = parsed["meta"]
    if not rubrics:
        return None
    end_date = _iso_from_timestamp(meta.get("accounting period end date")) or deposit.get("end_date")
    year: Optional[int] = None
    if end_date:
        year = int(end_date[:4])
    elif deposit.get("year") is not None:
        year = int(deposit["year"])
    if year is None:
        return None
    model_code = meta.get("model code") or deposit.get("model_id")
    schema = _nbb_model_schema(model_code) or deposit.get("schema")
    ref = {
        "year": year,
        "schema": schema,
        "end_date": end_date,
        "deposit_date": deposit.get("deposit_date"),
    }
    return _map_nbb_accounting_data({"Rubrics": rubrics}, ref)


def _fetch_nbb_public_financials(ent: str) -> List[Dict[str, Any]]:
    base = _nbb_public_base()
    timeout = config.float_env("NBB_API_TIMEOUT_SECONDS", 20.0)
    headers = {"Accept": "application/json", "User-Agent": _PUBLIC_USER_AGENT}
    url = (
        f"{base}/api/rs-consult/published-deposits"
        f"?page=0&size=50&enterpriseNumber={ent}&sort=depositDate,desc"
    )
    status, body = _http_get_json(url, headers, timeout, f"NBB public deposits {ent}")
    if status == 404:
        return []
    if status == 429:
        raise ProviderError("NBB consultation rate limit exceeded. Try again later.")
    if status != 200:
        raise ProviderError(f"NBB consultation references request failed for {ent} (HTTP {status}).")

    deposits = _select_nbb_public_deposits(_parse_nbb_public_deposits(body))
    if not deposits:
        return []

    years: List[Dict[str, Any]] = []
    csv_headers = {"Accept": "text/csv, */*", "User-Agent": _PUBLIC_USER_AGENT}
    for dep in deposits:
        csv_url = (
            f"{base}/api/external/broker/public/deposits/consult/csv/"
            f"{quote(str(dep['id']), safe='')}"
        )
        st, text = _http_get_text(csv_url, csv_headers, timeout, f"NBB public accounts {dep['id']}")
        if st in (400, 403, 404, 406):
            continue
        if st == 429:
            raise ProviderError("NBB consultation rate limit exceeded. Try again later.")
        if st != 200:
            continue  # skip unusable deposit, keep any other years
        mapped = _map_nbb_public_csv(text, dep)
        if mapped is None:
            continue
        years.append(mapped)
        if len(years) >= 3:
            break
    return years


def _fetch_be_public(ent: str) -> Dict[str, Any]:
    html_text = _fetch_kbo_public_html(ent, "nl")
    company = _parse_kbo_public_html(html_text, ent)
    company["financial_years"] = _fetch_nbb_public_financials(ent)
    return finalize_company(company, "be_public")


# --------------------------------------------------------------------------- #
# public API
# --------------------------------------------------------------------------- #
def _provider_used() -> str:
    provider = _provider_name()
    if provider == "mock" and not config.public_mock_allowed():
        raise ProviderConfigError(
            "Public mock data is not allowed in this mode (MOCK_MODE=false, APP_ENV=production or "
            "PUBLIC_DATA_MODE=live). Configure KBO_PROVIDER=be_public (free official KBO/NBB sources, "
            "no account needed), be_official, api_bce, cbeapi or custom_http."
        )
    return provider


def _fetch_live(provider: str, ent: str) -> Dict[str, Any]:
    if provider == "be_public":
        return _fetch_be_public(ent)
    if provider == "be_official":
        return _fetch_be_official(ent)
    if provider == "api_bce":
        return _fetch_api_bce(ent)
    if provider == "cbeapi":
        return _fetch_cbeapi(ent)
    if provider == "custom_http":
        return _fetch_custom_http(ent)
    raise ProviderConfigError(f"Unknown live provider '{provider}'.")


def fetch_company(ent: str, bypass_cache: bool = False) -> Dict[str, Any]:
    """Fetch one company (cache-first, 24h TTL by default).

    Raises KboValidationError (bad number), CompanyNotFoundError, ProviderError or
    ProviderConfigError. Never returns fabricated data outside mock/demo mode.
    """
    provider = _provider_used()
    if not bypass_cache:
        cached = db.get_cached_company(ent, provider)
        if cached and isinstance(cached.get("normalized"), dict) and cached["normalized"].get("name"):
            return cached["normalized"]

    if provider == "mock":
        company = _mock_db().get(ent)
        if not company:
            raise CompanyNotFoundError(
                "This enterprise number is not in the mock demo dataset. "
                "Try one of the sample numbers (e.g. 0437.123.471 or 0403.170.701 is not included)."
            )
        normalized = dict(company)
        db.set_cached_company(ent, provider, {"source": "mock", "enterprise_number": ent}, normalized, config.cache_ttl_hours())
        return normalized

    # live providers
    try:
        normalized = _fetch_live(provider, ent)
    except CompanyNotFoundError:
        raise
    except ProviderError:
        # Upstream (e.g. NBB consultation) may rate-limit bursts. Fall back to a
        # previously cached profile even when its TTL elapsed so recurring
        # lookups keep working during upstream throttling.
        stale = db.get_cached_company(ent, provider, allow_expired=True)
        if stale and isinstance(stale.get("normalized"), dict) and stale["normalized"].get("name"):
            return stale["normalized"]
        raise
    db.set_cached_company(
        ent, provider,
        {"source": provider, "enterprise_number": ent, "fetched_at": normalized.get("fetched_at")},
        normalized,
        config.cache_ttl_hours(),
    )
    return normalized


def search_companies(
    nace_prefixes: List[str],
    region: str = "all",
    limit: int = 200,
) -> List[Dict[str, Any]]:
    """Return candidate enterprises for the weekly radar.

    - mock provider: filters the mock fixtures by NACE prefix and region.
    - live providers: reads the imported KBO seed list (backend/scripts/import_kbo_seed.py)
      so sector scans do not burn API quota, then callers fetch profiles per candidate.
    """
    provider = _provider_used()
    prefixes = [str(p) for p in (nace_prefixes or []) if str(p).strip()]
    region = (region or "all").lower()

    if provider == "mock":
        mock_prefixes = config.mock_nace_prefixes(prefixes)
        out: List[Dict[str, Any]] = []
        for c in _mock_db().values():
            if region != "all" and (c.get("region") or "").lower() != region:
                continue
            codes = [n.get("code", "") for n in c.get("nace_codes") or []]
            if mock_prefixes and not any(code.startswith(p) for code in codes for p in mock_prefixes):
                continue
            if str(c.get("status") or "").lower() not in ("active", "actief"):
                continue
            out.append({"enterprise_number": c["enterprise_number"], "name": c.get("name"), "data_source": "mock"})
        return out[:limit]

    rows = db.search_kbo_seed(prefixes, region=region, limit=limit)
    return [
        {"enterprise_number": r["enterprise_number"], "name": r.get("name"), "data_source": provider}
        for r in rows
        if str(r.get("status") or "active").lower() in ("active", "actief")
    ]
