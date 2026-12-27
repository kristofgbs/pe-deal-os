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

import datetime as dt
import re
from typing import Any, Dict, List, Optional, Tuple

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

                _time.sleep(0.5 * (2 ** attempt))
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
    if name not in ("mock", "api_bce", "cbeapi", "custom_http"):
        raise ProviderConfigError(
            f"Unknown KBO_PROVIDER '{name}'. Use mock | api_bce | cbeapi | custom_http."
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
# public API
# --------------------------------------------------------------------------- #
def _provider_used() -> str:
    provider = _provider_name()
    if provider == "mock" and not config.public_mock_allowed():
        raise ProviderConfigError(
            "Public mock data is not allowed in this mode (MOCK_MODE=false, APP_ENV=production or "
            "PUBLIC_DATA_MODE=live). Configure KBO_PROVIDER=api_bce, cbeapi or custom_http."
        )
    return provider


def _fetch_live(provider: str, ent: str) -> Dict[str, Any]:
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
    normalized = _fetch_live(provider, ent)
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
        out: List[Dict[str, Any]] = []
        for c in _mock_db().values():
            if region != "all" and (c.get("region") or "").lower() != region:
                continue
            codes = [n.get("code", "") for n in c.get("nace_codes") or []]
            if prefixes and not any(code.startswith(p) for code in codes for p in prefixes):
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
