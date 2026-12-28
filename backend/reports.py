"""Report payloads and downloadable artefacts for Praes.

- build_report_payload : deterministic scoring + validated LLM prose → stored JSON
- build_xlsx_report    : 5-tab institutional Excel workbook (openpyxl)
- build_pdf_report     : A4 PDF briefing (ReportLab; WeasyPrint tried first if installed)
- build_radar_xlsx     : weekly sector-radar workbook (summary + up to 25 ranked matches)
"""

from __future__ import annotations

import io
import os
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional
from xml.sax.saxutils import escape as _xml_escape

import config
import db
import kbo_adapter
import scoring

# --------------------------------------------------------------------------- #
# copy / labels
# --------------------------------------------------------------------------- #
DISCLAIMER = {
    "nl": (
        "Analytische briefing op basis van uitsluitend openbare Belgische ondernemings- en "
        "jaarrekeninggegevens (KBO/BCE, NBB). Dit is geen juridisch, fiscaal, financieel of "
        "beleggingsadvies en geen aanbod of uitnodiging tot een aanbod. Cijfers zijn historisch "
        "en niet gecontroleerd door de koper; verifieer alles in due diligence."
    ),
    "en": (
        "Analytical briefing derived solely from public Belgian corporate filings (KBO/BCE, NBB). "
        "Not legal, tax, financial or investment advice, and not an offer or solicitation. Figures "
        "are historical and have not been audited for the buyer; verify everything in due diligence."
    ),
}

BAND_LABEL = {
    "nl": {"strong": "Sterk profiel", "moderate": "Gemiddeld profiel", "weak": "Zwak profiel"},
    "en": {"strong": "Strong profile", "moderate": "Moderate profile", "weak": "Weak profile"},
}
SEVERITY_LABEL = {
    "nl": {"high": "Hoog", "medium": "Gemiddeld", "low": "Laag"},
    "en": {"high": "High", "medium": "Medium", "low": "Low"},
}
REGION_LABEL = {
    "nl": {"flanders": "Vlaanderen", "brussels": "Brussel", "wallonia": "Wallonië", "all": "Heel België"},
    "en": {"flanders": "Flanders", "brussels": "Brussels", "wallonia": "Wallonia", "all": "All of Belgium"},
}

L = {
    "nl": {
        "eyebrow": "IC ONE-PAGER · PUBLIEKE DATA",
        "generated": "Gegenereerd op",
        "score": "Acquisition Fit Score",
        "pillar": "Pijler",
        "component": "Onderdeel",
        "points": "Punten",
        "max": "Max",
        "note": "Toelichting",
        "exec_summary": "Samenvatting",
        "thesis": "Beleggingsthese",
        "financials": "Financieel beeld",
        "ratios": "Kernratio's en delta's",
        "chart": "Omzet per boekjaar (EUR)",
        "red_flags": "Rode vlaggen",
        "no_flags": "Geen materiële rode vlaggen gedetecteerd in de neergelegde cijfers.",
        "redteam": "Red-team kritiek",
        "dd": "Diligence-checklist",
        "valuation": "Waarderingsgesprek — kwalitatieve drijfers",
        "governance": "Bestuur & Gazette",
        "roles": "Publieke mandaten",
        "events": "Recente KBO/Gazette-publicaties",
        "no_roles": "Geen publieke mandaten beschikbaar.",
        "no_events": "Geen recente gebeurtenissen beschikbaar.",
        "year": "Boekjaar",
        "filing_model": "Schema",
        "turnover": "Omzet",
        "gross_margin": "Brutomarge",
        "ebitda_proxy": "EBITDA-proxy",
        "operating_profit": "Bedrijfsresultaat",
        "depreciation": "Afschrijvingen",
        "net_income": "Nettoresultaat",
        "equity": "Eigen vermogen",
        "total_assets": "Totaal activa",
        "current_assets": "Lopende middelen",
        "st_debt": "Korte schulden",
        "lt_debt": "Lange schulden",
        "cash": "Liquide middelen",
        "employees": "Werknemers (FTE)",
        "net_margin": "Nettomarge",
        "gross_margin_pct": "Brutomarge %",
        "roe": "ROE",
        "solvency": "Solvabiliteit",
        "current_ratio": "Current ratio",
        "net_debt": "Netto schuld (proxy)",
        "equity_growth": "Groei eigen vermogen j-o-j",
        "ni_growth": "Groei nettoresultaat j-o-j",
        "turnover_growth": "Groei omzet j-o-j",
        "filing_date": "Neerlegging",
        "late": "Laattijdig",
        "yes": "Ja",
        "no": "Nee",
        "na": "N/A",
        "mock_note": "Demo-data (mock): fictieve onderneming, geen echte KBO/NBB-gegevens.",
        "sources": "Bronnen",
        "role": "Rol",
        "name": "Naam",
        "start": "Start",
        "end": "Einde",
        "date": "Datum",
        "type": "Type",
        "summary": "Samenvatting",
        "evidence": "Bewijs",
        "title": "Titel",
        "severity": "Ernst",
        "score_band": "Profiel",
        "verdict": "Eindoordeel",
        "page": "Pagina",
    },
    "en": {
        "eyebrow": "IC ONE-PAGER · PUBLIC DATA",
        "generated": "Generated on",
        "score": "Acquisition Fit Score",
        "pillar": "Pillar",
        "component": "Component",
        "points": "Points",
        "max": "Max",
        "note": "Note",
        "exec_summary": "Executive summary",
        "thesis": "Investment thesis",
        "financials": "Financials",
        "ratios": "Key ratios and deltas",
        "chart": "Turnover by financial year (EUR)",
        "red_flags": "Red flags",
        "no_flags": "No material red flags detected in the filed figures.",
        "redteam": "Red-team critique",
        "dd": "Diligence checklist",
        "valuation": "Valuation discussion — qualitative drivers",
        "governance": "Governance & Gazette",
        "roles": "Public mandates",
        "events": "Recent KBO/Gazette publications",
        "no_roles": "No public mandates available.",
        "no_events": "No recent events available.",
        "year": "Financial year",
        "filing_model": "Schema",
        "turnover": "Turnover",
        "gross_margin": "Gross margin",
        "ebitda_proxy": "EBITDA proxy",
        "operating_profit": "Operating profit",
        "depreciation": "Depreciation",
        "net_income": "Net result",
        "equity": "Equity",
        "total_assets": "Total assets",
        "current_assets": "Current assets",
        "st_debt": "Short-term debt",
        "lt_debt": "Long-term debt",
        "cash": "Cash",
        "employees": "Employees (FTE)",
        "net_margin": "Net margin",
        "gross_margin_pct": "Gross margin %",
        "roe": "ROE",
        "solvency": "Solvency",
        "current_ratio": "Current ratio",
        "net_debt": "Net debt (proxy)",
        "equity_growth": "Equity growth YoY",
        "ni_growth": "Net result growth YoY",
        "turnover_growth": "Turnover growth YoY",
        "filing_date": "Filed",
        "late": "Late",
        "yes": "Yes",
        "no": "No",
        "na": "N/A",
        "mock_note": "Demo data (mock): fictional company, not real KBO/NBB data.",
        "sources": "Sources",
        "role": "Role",
        "name": "Name",
        "start": "Start",
        "end": "End",
        "date": "Date",
        "type": "Type",
        "summary": "Summary",
        "evidence": "Evidence",
        "title": "Title",
        "severity": "Severity",
        "score_band": "Profile",
        "verdict": "Verdict",
        "page": "Page",
    },
}

INK = "0E0F10"
INK_LIGHT = "2D3033"
BRASS = "8A1C24"
BRASS_LIGHT = "8A1C24"
PAPER = "F2F0EA"
CARD2 = "F4F2EC"
LINE = "D8D4CA"
MUTED = "64625C"
RED = "8A1C24"
RED_BG = "F4E9E7"
GREEN = "23533F"
AMBER = "7A571A"


# --------------------------------------------------------------------------- #
# payload
# --------------------------------------------------------------------------- #
_SOURCE_LABELS = {
    "be_public": "KBO/BCE + NBB",
    "be_official": "KBO/BCE + NBB",
    "api_bce": "KBO/BCE",
    "cbeapi": "KBO/BCE",
    "mock": "Demo / mock",
}


def source_label(source: Any) -> str:
    text = str(source or "").strip()
    return _SOURCE_LABELS.get(text, text)


def build_report_payload(order_id: str, company: Dict[str, Any], lang: str = "nl", mock_mode: bool = False) -> Dict[str, Any]:
    """Compute all facts deterministically, then get validated prose."""
    import agents  # local import avoids a module import cycle at load time

    lang = "en" if lang == "en" else "nl"
    metrics = scoring.compute_metrics(company)
    raw_flags = scoring.generate_red_flags(company, metrics)
    flags = scoring.localize_red_flags(raw_flags, lang)
    score = scoring.localize_score(scoring.acquisition_score(company, metrics, raw_flags), lang)
    questions = scoring.generate_diligence_questions(raw_flags, lang)
    llm = agents.generate_public_ic_report(company, metrics, raw_flags, lang)

    company_public = {
        k: company.get(k)
        for k in (
            "enterprise_number", "formatted_number", "name", "legal_form", "status", "start_date",
            "years_active", "municipality", "postal_code", "region", "nace_codes", "website",
            "company_size_category", "data_source", "fetched_at", "management_roles",
            "recent_gazette_events",
        )
    }
    return {
        "order_id": order_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "lang": lang,
        "mock_mode": bool(mock_mode or llm.get("_mock_mode")),
        "data_source": company.get("data_source"),
        "company": company_public,
        "score": score,
        "metrics": metrics,
        "red_flags": flags,
        "red_flag_count": len(flags),
        "diligence_questions": questions,
        "llm": llm,
        "verdict_label": llm.get("verdict_label"),
        "disclaimer": DISCLAIMER[lang],
        "sources": ["KBO / BCE (FOD Economie)", "NBB Jaarrekeningen (CBSO)"] if lang == "en" else ["KBO / BCE (FOD Economie)", "NBB Jaarrekeningen (CBSO)"],
    }


def resolve_report_file(rel_path: Optional[str]) -> Optional[str]:
    """Resolve a stored relative report path inside db.REPORTS_DIR safely."""
    if not rel_path:
        return None
    base = os.path.abspath(db.REPORTS_DIR)
    full = os.path.abspath(os.path.join(base, rel_path))
    if os.path.commonpath([base, full]) != base:
        return None
    return full if os.path.isfile(full) else None


# --------------------------------------------------------------------------- #
# Excel helper styling
# --------------------------------------------------------------------------- #
def _xl_style_header(ws, row: int, ncols: int, fill: str = INK) -> None:
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    fill_obj = PatternFill("solid", fgColor=fill)
    thin = Side(style="thin", color=LINE)
    border = Border(bottom=Side(style="medium", color=BRASS_LIGHT))
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row, column=c)
        cell.font = Font(name="Arial", bold=True, color="FFFFFF", size=9)
        cell.fill = fill_obj
        cell.alignment = Alignment(vertical="center", horizontal="left", wrap_text=True)
        cell.border = border
    ws.row_dimensions[row].height = 22


def _xl_title(ws, title: str, subtitle: str = "", ncols: int = 8) -> int:
    from openpyxl.styles import Font

    ws.cell(row=1, column=1, value=title).font = Font(name="Arial", bold=True, size=14, color=INK)
    if subtitle:
        ws.cell(row=2, column=1, value=subtitle).font = Font(name="Arial", size=9, color=MUTED, italic=True)
    return 4


def _xl_widths(ws, widths: List[int]) -> None:
    from openpyxl.utils import get_column_letter

    for i, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = width


def _xl_section(ws, row: int, label: str, ncols: int = 8) -> int:
    from openpyxl.styles import Font

    ws.cell(row=row, column=1, value=label).font = Font(name="Arial", bold=True, size=11, color=INK)
    row += 1
    return row


def _band_label(band: str, lang: str) -> str:
    return BAND_LABEL.get(lang, BAND_LABEL["nl"]).get(band, band)


def _region_label(region: Optional[str], lang: str) -> str:
    return REGION_LABEL.get(lang, REGION_LABEL["nl"]).get(region or "", region or "N/A")


def _nace_text(company: Dict[str, Any]) -> str:
    return ", ".join(f"{n.get('code')} {n.get('label') or ''}".strip() for n in company.get("nace_codes") or []) or "N/A"


def _fmt_date(iso: Optional[str]) -> str:
    if not iso:
        return "N/A"
    return str(iso)[:10]


# --------------------------------------------------------------------------- #
# Excel: paid report (5 tabs)
# --------------------------------------------------------------------------- #
FIN_ROWS: List[tuple] = [
    # (label key, metric key, kind)
    ("turnover", "turnover_eur", "eur"),
    ("gross_margin", "gross_margin_eur", "eur"),
    ("ebitda_proxy", "ebitda_proxy_eur", "eur"),
    ("operating_profit", "operating_profit_eur", "eur"),
    ("depreciation", "depreciation_eur", "eur"),
    ("net_income", "net_income_eur", "eur"),
    ("equity", "equity_eur", "eur"),
    ("total_assets", "total_assets_eur", "eur"),
    ("current_assets", "current_assets_eur", "eur"),
    ("st_debt", "short_term_debt_eur", "eur"),
    ("lt_debt", "long_term_debt_eur", "eur"),
    ("cash", "cash_eur", "eur"),
    ("employees", "employees_fte", "int"),
    ("net_margin", "net_margin_pct", "pct"),
    ("gross_margin_pct", "gross_margin_pct", "pct"),
    ("roe", "roe_pct", "pct"),
    ("solvency", "solvency_pct", "pct"),
    ("current_ratio", "current_ratio", "ratio"),
    ("net_debt", "net_debt_proxy_eur", "eur"),
    ("equity_growth", "equity_growth_yoy_pct", "pct"),
    ("ni_growth", "net_income_growth_yoy_pct", "pct"),
    ("turnover_growth", "turnover_growth_yoy_pct", "pct"),
]


def build_xlsx_report(payload: Dict[str, Any]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    lang = payload.get("lang", "nl")
    T = L[lang]
    company = payload.get("company") or {}
    score = payload.get("score") or {}
    metrics = payload.get("metrics") or {}
    yearly = metrics.get("yearly") or []
    llm = payload.get("llm") or {}
    flags = payload.get("red_flags") or []
    questions = payload.get("diligence_questions") or []

    wb = Workbook()

    # ---------------- Tab 1: Overview & Score ---------------- #
    ws = wb.active
    ws.title = "Overview & Score"
    r = _xl_title(ws, "Praes — IC one-pager",
                  f"{company.get('name')} · KBO {company.get('formatted_number')} · {T['generated']} {_fmt_date(payload.get('generated_at'))}" + (f" · {T['mock_note']}" if payload.get("mock_mode") else ""), 8)
    identity = [
        (T["name"], company.get("name")),
        ("KBO / BCE", company.get("formatted_number")),
        (T["role"], company.get("legal_form") or "N/A"),
        ("Status", company.get("status") or "N/A"),
        (T["start"], _fmt_date(company.get("start_date"))),
        (T["points"], f"{company.get('years_active')} " + ("jaar" if lang == "nl" else "years") if company.get("years_active") is not None else "N/A"),
        ("NACE", _nace_text(company)),
        ("Regio" if lang == "nl" else "Region", f"{company.get('municipality') or ''} · {_region_label(company.get('region'), lang)}"),
        ("Website", company.get("website") or "N/A"),
        (T["sources"][0] if isinstance(T["sources"], list) else T["sources"], f"{source_label(company.get('data_source'))} · {_fmt_date(company.get('fetched_at'))}"),
    ]
    for label, value in identity:
        ws.cell(row=r, column=1, value=label).font = Font(name="Arial", bold=True, size=9, color=MUTED)
        c = ws.cell(row=r, column=2, value=value)
        c.font = Font(name="Arial", size=10, color=INK)
        r += 1

    r += 1
    r = _xl_section(ws, r, T["score"], 8)
    ws.cell(row=r, column=1, value=T["score"]).font = Font(name="Arial", bold=True, size=12, color=INK)
    sc = ws.cell(row=r, column=2, value=f"{score.get('total')}/100 · {_band_label(score.get('band', ''), lang)}")
    sc.font = Font(name="Arial", bold=True, size=14, color=BRASS)
    r += 1
    ws.cell(row=r, column=1, value=T["verdict"]).font = Font(name="Arial", bold=True, size=9, color=MUTED)
    ws.cell(row=r, column=2, value=payload.get("verdict_label") or "N/A").font = Font(name="Arial", bold=True, size=10, color=INK)
    r += 2

    # breakdown table
    header = [T["pillar"], T["points"], T["max"], T["component"], T["points"], T["max"], T["note"], ""]
    for i, h in enumerate(header, start=1):
        if h:
            ws.cell(row=r, column=i, value=h)
    _xl_style_header(ws, r, 7)
    r += 1
    for block in score.get("breakdown") or []:
        ws.cell(row=r, column=1, value=block["label"]).font = Font(name="Arial", bold=True, size=10, color=INK)
        ws.cell(row=r, column=2, value=block["points"]).font = Font(name="Arial", bold=True, size=10, color=INK)
        ws.cell(row=r, column=3, value=block["max"]).font = Font(name="Arial", size=9, color=MUTED)
        for c in range(1, 8):
            ws.cell(row=r, column=c).fill = PatternFill("solid", fgColor=CARD2)
        r += 1
        for it in block.get("items") or []:
            ws.cell(row=r, column=4, value=it["label"]).font = Font(name="Arial", size=9, color=INK)
            ws.cell(row=r, column=5, value=it["points"]).font = Font(name="Arial", size=9, color=INK)
            ws.cell(row=r, column=6, value=it["max"]).font = Font(name="Arial", size=9, color=MUTED)
            note = ws.cell(row=r, column=7, value=it["note"])
            note.font = Font(name="Arial", size=9, color=MUTED)
            note.alignment = Alignment(wrap_text=False, vertical="top")
            r += 1
    r += 1
    r = _xl_section(ws, r, T["exec_summary"], 8)
    ws.merge_cells(start_row=r, start_column=1, end_row=r + 3, end_column=7)
    cell = ws.cell(row=r, column=1, value=llm.get("executive_summary") or "")
    cell.alignment = Alignment(wrap_text=True, vertical="top")
    cell.font = Font(name="Arial", size=10, color=INK)
    ws.row_dimensions[r].height = 60
    _xl_widths(ws, [30, 12, 8, 26, 9, 8, 70, 4])
    ws.sheet_view.showGridLines = False

    # ---------------- Tab 2: Financials ---------------- #
    ws2 = wb.create_sheet("Financials")
    r = _xl_title(ws2, f"{T['financials']} — {company.get('name')}", T["na"] + ": " + ("niet neergelegd of niet bekendgemaakt" if lang == "nl" else "not filed or not disclosed"), 12)
    headers = [T["year"], T["filing_model"]] + [T[k] for k, _, _ in FIN_ROWS] + [T["filing_date"], T["late"]]
    for i, h in enumerate(headers, start=1):
        ws2.cell(row=r, column=i, value=h)
    _xl_style_header(ws2, r, len(headers))
    r += 1
    eur_fmt = '€#,##0;[Red]-€#,##0'
    pct_fmt = '0.0%;[Red]-0.0%'
    for y in yearly:
        vals = [y.get("year"), y.get("filing_model") or T["na"]]
        for _, key, kind in FIN_ROWS:
            vals.append(y.get(key))
        vals += [y.get("filing_date") or T["na"], (T["yes"] if y.get("is_late_filing") else (T["no"] if y.get("is_late_filing") is False else T["na"]))]
        for ci, v in enumerate(vals, start=1):
            kind = FIN_ROWS[ci - 3][2] if 3 <= ci <= len(FIN_ROWS) + 2 else None
            cell = ws2.cell(row=r, column=ci)
            if v is None:
                cell.value = T["na"]
                cell.font = Font(name="Arial", size=9, color=MUTED, italic=True)
            else:
                cell.value = v
                cell.font = Font(name="Arial", size=9, color=INK)
                if kind == "eur":
                    cell.number_format = eur_fmt
                elif kind == "pct":
                    cell.value = float(v) / 100.0
                    cell.number_format = pct_fmt
                elif kind == "ratio":
                    cell.number_format = '0.00'
                elif kind == "int":
                    cell.number_format = '0'
        r += 1
    r += 1
    ws2.cell(row=r, column=1, value=(
        "EBITDA-proxy = bedrijfsresultaat + afschrijvingen (of gerapporteerde EBITDA indien beschikbaar). "
        "Netto schuld (proxy) = korte + lange schulden - liquide middelen. N/A = niet neergelegd of niet bekendgemaakt (verkort/microschema)."
        if lang == "nl" else
        "EBITDA proxy = operating profit + depreciation (or reported EBITDA when available). "
        "Net debt (proxy) = short + long-term debt - cash. N/A = not filed or not disclosed (abbreviated/micro schema)."
    )).font = Font(name="Arial", size=8, italic=True, color=MUTED)
    _xl_widths(ws2, [8, 11] + [14] * len(FIN_ROWS) + [11, 8])
    ws2.freeze_panes = "C5"
    ws2.sheet_view.showGridLines = False

    # ---------------- Tab 3: Red Flags & DD ---------------- #
    ws3 = wb.create_sheet("Red Flags & DD")
    r = _xl_title(ws3, f"{T['red_flags']} & {T['dd']} — {company.get('name')}", payload.get("verdict_label") or "", 5)
    if not flags:
        ws3.cell(row=r, column=1, value=T["no_flags"]).font = Font(name="Arial", italic=True, size=10, color=MUTED)
        r += 2
    else:
        for i, h in enumerate([T["severity"], T["title"], T["evidence"], T["year"]], start=1):
            ws3.cell(row=r, column=i, value=h)
        _xl_style_header(ws3, r, 4)
        r += 1
        sev_fill = {"high": "F6E6E2", "medium": "F6EDD9", "low": "EEF0F2"}
        for f in flags:
            c1 = ws3.cell(row=r, column=1, value=SEVERITY_LABEL[lang].get(f["severity"], f["severity"]).upper())
            c1.font = Font(name="Arial", bold=True, size=9, color={"high": RED, "medium": AMBER, "low": MUTED}.get(f["severity"], MUTED))
            c1.fill = PatternFill("solid", fgColor=sev_fill.get(f["severity"], CARD2))
            c2 = ws3.cell(row=r, column=2, value=f.get("title"))
            c2.font = Font(name="Arial", bold=True, size=9, color=INK)
            c3 = ws3.cell(row=r, column=3, value=f.get("evidence"))
            c3.font = Font(name="Arial", size=9, color=INK)
            c3.alignment = Alignment(wrap_text=True, vertical="top")
            ws3.cell(row=r, column=4, value=f.get("year") or T["na"]).font = Font(name="Arial", size=9, color=MUTED)
            ws3.row_dimensions[r].height = 36
            r += 1
        r += 1
    r = _xl_section(ws3, r, T["dd"], 5)
    for i, q in enumerate(questions, start=1):
        ws3.cell(row=r, column=1, value=i).font = Font(name="Arial", bold=True, size=9, color=BRASS)
        c = ws3.cell(row=r, column=2, value=q)
        c.font = Font(name="Arial", size=10, color=INK)
        c.alignment = Alignment(wrap_text=True, vertical="top")
        ws3.merge_cells(start_row=r, start_column=2, end_row=r, end_column=4)
        ws3.row_dimensions[r].height = 30
        r += 1
    _xl_widths(ws3, [12, 34, 80, 8])
    ws3.sheet_view.showGridLines = False

    # ---------------- Tab 4: Governance & Gazette ---------------- #
    ws4 = wb.create_sheet("Governance & Gazette")
    r = _xl_title(ws4, f"{T['governance']} — {company.get('name')}", "", 5)
    r = _xl_section(ws4, r, T["roles"], 5)
    roles = company.get("management_roles") or []
    if not roles:
        ws4.cell(row=r, column=1, value=T["no_roles"]).font = Font(name="Arial", italic=True, size=9, color=MUTED)
        r += 2
    else:
        for i, h in enumerate([T["role"], T["name"], T["start"], T["end"]], start=1):
            ws4.cell(row=r, column=i, value=h)
        _xl_style_header(ws4, r, 4)
        r += 1
        for role in roles:
            ws4.cell(row=r, column=1, value=role.get("role") or T["na"]).font = Font(name="Arial", size=9, color=INK)
            ws4.cell(row=r, column=2, value=role.get("name") or T["na"]).font = Font(name="Arial", size=9, color=INK)
            ws4.cell(row=r, column=3, value=_fmt_date(role.get("start_date"))).font = Font(name="Arial", size=9, color=MUTED)
            ws4.cell(row=r, column=4, value=_fmt_date(role.get("end_date")) if role.get("end_date") else "—").font = Font(name="Arial", size=9, color=MUTED)
            r += 1
        r += 1
    r = _xl_section(ws4, r, T["events"], 5)
    events = company.get("recent_gazette_events") or []
    if not events:
        ws4.cell(row=r, column=1, value=T["no_events"]).font = Font(name="Arial", italic=True, size=9, color=MUTED)
    else:
        for i, h in enumerate([T["date"], T["type"], T["summary"]], start=1):
            ws4.cell(row=r, column=i, value=h)
        _xl_style_header(ws4, r, 3)
        r += 1
        for ev in events:
            ws4.cell(row=r, column=1, value=_fmt_date(ev.get("date"))).font = Font(name="Arial", size=9, color=MUTED)
            ws4.cell(row=r, column=2, value=ev.get("type") or T["na"]).font = Font(name="Arial", size=9, color=INK)
            c = ws4.cell(row=r, column=3, value=ev.get("summary") or "")
            c.font = Font(name="Arial", size=9, color=INK)
            c.alignment = Alignment(wrap_text=True, vertical="top")
            ws4.row_dimensions[r].height = 28
            r += 1
    r += 1
    ws4.cell(row=r, column=1, value=("Publieke bestuursmandaten en KBO-publicaties; geen privégegevens." if lang == "nl" else "Public corporate mandates and KBO publications; no personal contact data.")).font = Font(name="Arial", size=8, italic=True, color=MUTED)
    _xl_widths(ws4, [30, 24, 16, 60])
    ws4.sheet_view.showGridLines = False

    # ---------------- Tab 5: Red-Team Critique ---------------- #
    ws5 = wb.create_sheet("Red-Team Critique")
    r = _xl_title(ws5, f"{T['redteam']} — {company.get('name')}", payload.get("verdict_label") or "", 6)
    crit = ws5.cell(row=r, column=1, value=llm.get("red_team_critique") or "")
    crit.alignment = Alignment(wrap_text=True, vertical="top")
    crit.font = Font(name="Arial", size=10, color=INK)
    ws5.merge_cells(start_row=r, start_column=1, end_row=r + 4, end_column=6)
    ws5.row_dimensions[r].height = 18 * 5
    r += 6
    r = _xl_section(ws5, r, T["valuation"], 6)
    for i, point in enumerate(llm.get("valuation_discussion_points") or [], start=1):
        c = ws5.cell(row=r, column=1, value=f"{i}. {point}")
        c.alignment = Alignment(wrap_text=True, vertical="top")
        c.font = Font(name="Arial", size=10, color=INK)
        ws5.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
        ws5.row_dimensions[r].height = 28
        r += 1
    r += 1
    ws5.cell(row=r, column=1, value="Order " + str(payload.get("order_id")) + " · " + _fmt_date(payload.get("generated_at"))).font = Font(name="Arial", size=8, color=MUTED)
    r += 1
    disc = ws5.cell(row=r, column=1, value=payload.get("disclaimer") or "")
    disc.alignment = Alignment(wrap_text=True, vertical="top")
    disc.font = Font(name="Arial", size=8, italic=True, color=MUTED)
    ws5.merge_cells(start_row=r, start_column=1, end_row=r + 3, end_column=6)
    _xl_widths(ws5, [28, 22, 22, 22, 22, 22])
    ws5.sheet_view.showGridLines = False

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# --------------------------------------------------------------------------- #
# PDF (ReportLab primary, optional WeasyPrint path)
# --------------------------------------------------------------------------- #
def build_pdf_report(payload: Dict[str, Any]) -> bytes:
    engine = config.env("PDF_ENGINE", "weasyprint_or_fallback").strip().lower()
    if engine in ("weasyprint", "weasyprint_or_fallback"):
        try:
            return _build_pdf_weasyprint(payload)
        except Exception:
            if engine == "weasyprint":
                raise
    return _build_pdf_reportlab(payload)


def _pdf_labels(lang: str) -> Dict[str, str]:
    return L["nl"] if lang == "nl" else L["en"]


def _build_pdf_reportlab(payload: Dict[str, Any]) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
    )
    from reportlab.graphics.shapes import Drawing
    from reportlab.graphics.charts.barcharts import VerticalBarChart

    lang = payload.get("lang", "nl")
    T = _pdf_labels(lang)
    company = payload.get("company") or {}
    score = payload.get("score") or {}
    metrics = payload.get("metrics") or {}
    yearly = metrics.get("yearly") or []
    llm = payload.get("llm") or {}
    flags = payload.get("red_flags") or []
    questions = payload.get("diligence_questions") or []

    def esc(value: Any) -> str:
        return _xml_escape(str(value if value is not None else ""))

    def eur(v: Optional[float]) -> str:
        return scoring.fmt_eur(v, lang) if v is not None else T["na"]

    def pct(v: Optional[float]) -> str:
        return scoring.fmt_pct(v, lang) if v is not None else T["na"]

    ink = colors.HexColor("#" + INK)
    brass = colors.HexColor("#" + BRASS)
    brass_light = colors.HexColor("#" + BRASS_LIGHT)
    paper = colors.HexColor("#" + PAPER)
    card2 = colors.HexColor("#" + CARD2)
    line = colors.HexColor("#" + LINE)
    muted = colors.HexColor("#" + MUTED)
    red = colors.HexColor("#" + RED)
    red_bg = colors.HexColor("#" + RED_BG)
    green = colors.HexColor("#" + GREEN)
    amber = colors.HexColor("#" + AMBER)

    base = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=base["BodyText"], fontName="Helvetica", fontSize=8.8, leading=12.4, textColor=ink, alignment=TA_LEFT, spaceAfter=4)
    small = ParagraphStyle("small", parent=body, fontSize=7.2, leading=9.6, textColor=muted)
    h1 = ParagraphStyle("h1", parent=body, fontName="Helvetica-Bold", fontSize=19, leading=22, textColor=ink, spaceAfter=2)
    h2 = ParagraphStyle("h2", parent=body, fontName="Helvetica-Bold", fontSize=12.5, leading=15, textColor=ink, spaceBefore=10, spaceAfter=5)
    eyebrow = ParagraphStyle("eyebrow", parent=body, fontName="Helvetica-Bold", fontSize=7.2, leading=9, textColor=brass, spaceAfter=3)
    bullet = ParagraphStyle("bullet", parent=body, leftIndent=10, bulletIndent=1, spaceAfter=2.5)
    cell = ParagraphStyle("cell", parent=body, fontSize=7.8, leading=10, spaceAfter=0)
    cell_b = ParagraphStyle("cellb", parent=cell, fontName="Helvetica-Bold")
    cell_r = ParagraphStyle("cellr", parent=cell, alignment=2)
    th = ParagraphStyle("th", parent=cell, fontName="Helvetica-Bold", textColor=colors.white, fontSize=7)
    small_c = ParagraphStyle("smallc", parent=cell, fontSize=7.2, leading=9.2, textColor=muted)

    def footer(canvas, doc):
        canvas.saveState()
        w, h = A4
        # top band
        canvas.setFillColor(ink)
        canvas.rect(0, h - 52, w, 52, stroke=0, fill=1)
        canvas.setFillColor(brass_light)
        canvas.rect(0, h - 54, w, 2, stroke=0, fill=1)
        # Praes mark: bone field, geometric P, oxblood seal square
        bx, by, bs = 16 * mm, h - 37, 18.0
        u = bs / 64.0
        canvas.setFillColor(colors.HexColor("#F6F4EF"))
        canvas.rect(bx, by, bs, bs, stroke=0, fill=1)
        canvas.setFillColor(ink)
        for rx, ry, rw, rh in ((12, 12, 9, 41), (21, 12, 17, 9), (29, 21, 9, 17), (21, 29, 17, 9)):
            canvas.rect(bx + rx * u, by + (64 - ry - rh) * u, rw * u, rh * u, stroke=0, fill=1)
        canvas.setFillColor(brass)
        canvas.rect(bx + 43 * u, by + 43 * u, 9 * u, 9 * u, stroke=0, fill=1)
        canvas.setFillColor(colors.HexColor("#F6F4EF"))
        canvas.setFont("Helvetica-Bold", 13)
        canvas.drawString(bx + bs + 8, h - 32.5, "Praes")
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#B8B2A5"))
        canvas.drawRightString(w - 16 * mm, h - 31, f"{T['eyebrow']}  ·  {esc(company.get('formatted_number') or '')}")
        # footer
        canvas.setStrokeColor(line)
        canvas.setLineWidth(0.5)
        canvas.line(16 * mm, 14 * mm, w - 16 * mm, 14 * mm)
        canvas.setFont("Helvetica", 6.6)
        canvas.setFillColor(muted)
        legal = config.legal_info()
        left = legal.get("company_legal_name") or "Praes"
        canvas.drawString(16 * mm, 10 * mm, f"© {date.today().year} {left} · {T['sources']}: KBO/BCE · NBB")
        canvas.drawCentredString(w / 2, 10 * mm, "Geen beleggingsadvies — publieke bronnen" if lang == "nl" else "Not investment advice — public sources")
        canvas.drawRightString(w - 16 * mm, 10 * mm, f"{T['page']} {doc.page}")
        canvas.restoreState()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=16 * mm, rightMargin=16 * mm, topMargin=64, bottomMargin=20 * mm,
        title=f"Praes — {company.get('name')}", author="Praes",
    )
    story: List[Any] = []
    content_width = A4[0] - 32 * mm

    story.append(Paragraph(T["eyebrow"], eyebrow))
    story.append(Paragraph(esc(company.get("name")), h1))
    meta_bits = [
        f"KBO {esc(company.get('formatted_number'))}",
        esc(company.get("legal_form") or ""),
        f"{esc(company.get('municipality') or '')} · {esc(_region_label(company.get('region'), lang))}",
        f"{company.get('years_active')} " + ("jaar actief" if lang == "nl" else "years active"),
    ]
    story.append(Paragraph(" · ".join(b for b in meta_bits if b.strip()), small))
    story.append(Spacer(1, 6))

    # score banner
    band_txt = _band_label(score.get("band", ""), lang)
    score_left = Paragraph(
        f'<font name="Helvetica-Bold" size="26" color="#F6F4EF">{score.get("total")}</font>'
        f'<font name="Helvetica" size="9" color="#B8B2A5"> /100</font><br/>'
        f'<font name="Helvetica-Bold" size="7" color="#B8B2A5">{esc(T["score"]).upper()}</font>',
        ParagraphStyle("sl", parent=body, leading=30, alignment=1),
    )
    score_right = Paragraph(
        f'<font name="Helvetica-Bold" size="12.5" color="#0E0F10">{esc(payload.get("verdict_label") or "")}</font><br/>'
        f'<font name="Helvetica" size="8" color="#64625C">{esc(band_txt)} · {esc(T["mock_note"]) if payload.get("mock_mode") else esc(source_label(company.get("data_source")))}</font><br/>'
        f'<font name="Helvetica" size="7" color="#64625C">{esc(T["generated"])} {esc(_fmt_date(payload.get("generated_at")))} · Order {esc(payload.get("order_id"))}</font>',
        ParagraphStyle("sr", parent=body, leading=16),
    )
    banner = Table([[score_left, score_right]], colWidths=[content_width * 0.2, content_width * 0.8])
    banner.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), ink),
        ("BACKGROUND", (1, 0), (1, 0), card2),
        ("BOX", (0, 0), (-1, -1), 0.6, line),
        ("LINEBEFORE", (1, 0), (1, 0), 2, brass_light),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (1, 0), (1, 0), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(banner)
    story.append(Spacer(1, 8))

    # executive summary
    story.append(Paragraph(T["exec_summary"], h2))
    story.append(Paragraph(esc(llm.get("executive_summary") or ""), body))

    # ---- financials table (years as columns) ----
    story.append(Paragraph(T["financials"], h2))
    year_headers = [T["year"]] + [str(y.get("year")) for y in yearly]
    if yearly:
        th_cell = ParagraphStyle("thc", parent=cell, fontName="Helvetica-Bold", textColor=colors.white)
        th_cell_r = ParagraphStyle("thcr", parent=cell_r, fontName="Helvetica-Bold", textColor=colors.white)
        rows = [[Paragraph(T["year"], th_cell)] + [Paragraph(f"<b>{y.get('year')}</b>", th_cell_r) for y in yearly]]
        spec = [
            ("turnover", "turnover_eur", eur), ("gross_margin", "gross_margin_eur", eur),
            ("ebitda_proxy", "ebitda_proxy_eur", eur), ("net_income", "net_income_eur", eur),
            ("equity", "equity_eur", eur), ("total_assets", "total_assets_eur", eur),
            ("current_assets", "current_assets_eur", eur), ("st_debt", "short_term_debt_eur", eur),
            ("lt_debt", "long_term_debt_eur", eur), ("cash", "cash_eur", eur),
            ("employees", "employees_fte", lambda v: "N/A" if v is None else f"{v:.0f}"),
            ("net_margin", "net_margin_pct", pct), ("roe", "roe_pct", pct), ("solvency", "solvency_pct", pct),
            ("current_ratio", "current_ratio", lambda v: "N/A" if v is None else str(v).replace(".", "," if lang == "nl" else ".")),
            ("net_debt", "net_debt_proxy_eur", eur),
            ("equity_growth", "equity_growth_yoy_pct", pct), ("ni_growth", "net_income_growth_yoy_pct", pct),
            ("turnover_growth", "turnover_growth_yoy_pct", pct),
        ]
        for label_key, metric_key, fmt in spec:
            row = [Paragraph(T[label_key], cell)]
            for y in yearly:
                v = y.get(metric_key)
                txt = fmt(v) if v is not None else T["na"]
                row.append(Paragraph(esc(txt), cell_r if v is not None else ParagraphStyle("na", parent=cell_r, textColor=muted, fontName="Helvetica-Oblique")))
            rows.append(row)
        n = len(rows)
        tbl = Table(rows, colWidths=[content_width * 0.34] + [content_width * 0.66 / max(1, len(yearly))] * len(yearly), repeatRows=1)
        style = [
            ("BACKGROUND", (0, 0), (-1, 0), ink),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("LINEBELOW", (0, 0), (-1, 0), 1, brass_light),
            ("LINEBELOW", (0, 1), (-1, -1), 0.35, line),
            ("TOPPADDING", (0, 0), (-1, -1), 2.6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2.6),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]
        for ri in range(1, n):
            if ri % 2 == 0:
                style.append(("BACKGROUND", (0, ri), (-1, ri), colors.HexColor("#F7F3EC")))
        tbl.setStyle(TableStyle(style))
        tbl.hAlign = "LEFT"
        story.append(tbl)
        # fix header row paragraph colors (textcolor white above is overridden by Paragraph style)
        # (we set cell_b ink; header uses b tags -> use explicit white style)
    else:
        story.append(Paragraph(T["na"], body))

    # mini bar chart: turnover by year (oldest -> newest), only when available
    chart_years = [y for y in reversed(yearly) if y.get("turnover_eur") is not None]
    if chart_years:
        drawing = Drawing(content_width, 100)
        chart = VerticalBarChart()
        chart.x, chart.y = 10, 16
        chart.height = 70
        chart.width = content_width - 24
        chart.data = [[float(y["turnover_eur"]) for y in chart_years]]
        chart.bars[0].fillColor = ink
        chart.categoryAxis.categoryNames = [str(y["year"]) for y in chart_years]
        chart.categoryAxis.labels.fontName = "Helvetica"
        chart.categoryAxis.labels.fontSize = 7
        chart.valueAxis.visibleGrid = True
        chart.valueAxis.gridStrokeColor = line
        chart.valueAxis.labels.fontSize = 6.5
        chart.valueAxis.labelTextFormat = lambda v: f"{v/1_000_000:.1f}m"
        chart.barWidth = 8
        drawing.add(chart)
        story.append(Spacer(1, 4))
        story.append(Paragraph(T["chart"], eyebrow))
        story.append(drawing)

    # ---- score breakdown ----
    story.append(Paragraph(T["score"], h2))
    b_rows = [[Paragraph(T["pillar"], th), Paragraph(T["points"], th), Paragraph(T["component"], th), Paragraph(T["points"], th), Paragraph(T["note"], th)]]
    for block in score.get("breakdown") or []:
        first = True
        for it in block.get("items") or []:
            b_rows.append([
                Paragraph(esc(block["label"]) if first else "", cell_b),
                Paragraph(f"{block['points']}/{block['max']}" if first else "", cell_b),
                Paragraph(esc(it["label"]), cell),
                Paragraph(f"{it['points']}/{it['max']}", cell_r),
                Paragraph(esc(it["note"]), small_c),
            ])
            first = False
    b_tbl = Table(b_rows, colWidths=[content_width * 0.18, content_width * 0.08, content_width * 0.2, content_width * 0.08, content_width * 0.46], repeatRows=1)
    b_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), ink),
        ("LINEBELOW", (0, 1), (-1, -1), 0.3, line),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 2.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2),
        ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(b_tbl)

    # ---- red flags ----
    story.append(Paragraph(T["red_flags"], h2))
    if not flags:
        story.append(Paragraph(T["no_flags"], body))
    else:
        sev_col = {"high": red, "medium": amber, "low": muted}
        sev_bg = {"high": colors.HexColor("#F4E9E7"), "medium": colors.HexColor("#F3ECDD"), "low": colors.HexColor("#E9EEF1")}
        f_rows = []
        for f in flags:
            sev = f.get("severity", "low")
            f_rows.append([
                Paragraph(f"<b>{esc(SEVERITY_LABEL[lang].get(sev, sev).upper())}</b>", ParagraphStyle("sv", parent=cell, textColor=sev_col.get(sev, muted), fontSize=6.6)),
                Paragraph(f"<b>{esc(f.get('title'))}</b><br/><font color='#64625C' size='7'>{esc(f.get('evidence'))}</font>", cell),
            ])
        f_tbl = Table(f_rows, colWidths=[content_width * 0.11, content_width * 0.89])
        f_style = [
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LINEBELOW", (0, 0), (-1, -1), 0.4, line),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ]
        for i, f in enumerate(flags):
            f_style.append(("BACKGROUND", (0, i), (0, i), sev_bg.get(f.get("severity", "low"), card2)))
        f_tbl.setStyle(TableStyle(f_style))
        story.append(f_tbl)

    # ---- IC one-pager (thesis, commentary, valuation) ----
    story.append(Paragraph(T["thesis"], h2))
    for item in llm.get("investment_thesis") or []:
        story.append(Paragraph(esc(item), bullet, bulletText="•"))
    story.append(Spacer(1, 4))
    story.append(Paragraph(esc(llm.get("financial_commentary") or ""), body))

    # ---- red-team box ----
    rt = Table([[Paragraph(f"<b>{esc(T['redteam'].upper())}</b><br/><br/>{esc(llm.get('red_team_critique') or '')}", body)]], colWidths=[content_width])
    rt.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), red_bg),
        ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#DDC0BC")),
        ("LINEBEFORE", (0, 0), (0, 0), 3, red),
        ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
    ]))
    story.append(Spacer(1, 8))
    story.append(rt)

    # ---- valuation discussion points ----
    story.append(Paragraph(T["valuation"], h2))
    for point in llm.get("valuation_discussion_points") or []:
        story.append(Paragraph(esc(point), bullet, bulletText="•"))

    # ---- DD checklist ----
    story.append(Paragraph(T["dd"], h2))
    for i, q in enumerate(questions, start=1):
        story.append(Paragraph(esc(q), bullet, bulletText=f"{i}."))

    # ---- governance & gazette ----
    events = company.get("recent_gazette_events") or []
    roles = company.get("management_roles") or []
    story.append(Paragraph(T["governance"], h2))
    if events:
        g_rows = [[Paragraph(T["date"], th), Paragraph(T["type"], th), Paragraph(T["summary"], th)]]
        for ev in events[:8]:
            g_rows.append([Paragraph(esc(_fmt_date(ev.get("date"))), cell), Paragraph(esc(ev.get("type") or ""), cell), Paragraph(esc(ev.get("summary") or ""), cell)])
        g_tbl = Table(g_rows, colWidths=[content_width * 0.13, content_width * 0.25, content_width * 0.62], repeatRows=1)
        g_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), ink),
            ("LINEBELOW", (0, 1), (-1, -1), 0.35, line),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(g_tbl)
    else:
        story.append(Paragraph(T["no_events"], small))
    if roles:
        story.append(Spacer(1, 4))
        story.append(Paragraph(T["roles"], eyebrow))
        for role in roles[:8]:
            span = f"{_fmt_date(role.get('start_date'))}" + (f" – {_fmt_date(role.get('end_date'))}" if role.get("end_date") else "")
            story.append(Paragraph(f"{esc(role.get('name') or '')} — {esc(role.get('role') or '')} ({esc(span)})", small))

    # ---- disclaimer ----
    story.append(Spacer(1, 10))
    story.append(Paragraph(esc(payload.get("disclaimer") or DISCLAIMER[lang]), small))

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


def _build_pdf_weasyprint(payload: Dict[str, Any]) -> bytes:
    """Optional HTML→PDF path. Raises ImportError when WeasyPrint is not installed."""
    from weasyprint import HTML  # type: ignore  # noqa: F401

    lang = payload.get("lang", "nl")
    T = _pdf_labels(lang)
    company = payload.get("company") or {}
    score = payload.get("score") or {}
    metrics = payload.get("metrics") or {}
    yearly = metrics.get("yearly") or []
    llm = payload.get("llm") or {}
    flags = payload.get("red_flags") or []
    questions = payload.get("diligence_questions") or []

    def e(value: Any) -> str:
        return _xml_escape(str(value if value is not None else ""))

    rows = "".join(
        f"<tr><td><b>{y.get('year')}</b></td><td>{e(scoring.fmt_eur(y.get('turnover_eur'), lang) if y.get('turnover_eur') is not None else 'N/A')}</td>"
        f"<td>{e(scoring.fmt_eur(y.get('net_income_eur'), lang) if y.get('net_income_eur') is not None else 'N/A')}</td>"
        f"<td>{e(scoring.fmt_eur(y.get('equity_eur'), lang) if y.get('equity_eur') is not None else 'N/A')}</td>"
        f"<td>{e(scoring.fmt_pct(y.get('net_margin_pct'), lang) if y.get('net_margin_pct') is not None else 'N/A')}</td>"
        f"<td>{e(scoring.fmt_pct(y.get('solvency_pct'), lang) if y.get('solvency_pct') is not None else 'N/A')}</td></tr>"
        for y in yearly
    )
    flags_html = "".join(f"<li><b>{e(f.get('title'))}</b> — {e(f.get('evidence'))}</li>" for f in flags) or f"<li>{e(T['no_flags'])}</li>"
    thesis_html = "".join(f"<li>{e(x)}</li>" for x in (llm.get("investment_thesis") or []))
    dd_html = "".join(f"<li>{e(x)}</li>" for x in questions)
    val_html = "".join(f"<li>{e(x)}</li>" for x in (llm.get("valuation_discussion_points") or []))
    html = f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><style>
      @page {{ size: A4; margin: 22mm 16mm 18mm 16mm; }}
      body {{ font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif; color: #141618; font-size: 9.5pt; line-height: 1.5; }}
      h1 {{ font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif; font-weight: 700; letter-spacing: -0.035em; font-size: 18pt; margin: 0 0 2mm; }}
      h2 {{ font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif; font-weight: 700; letter-spacing: -0.025em; font-size: 11.5pt; margin: 5mm 0 2mm; border-bottom: 0.4pt solid #D8D4CA; padding-bottom: 1mm; }}
      .eyebrow {{ color: #8A1C24; font-size: 7pt; letter-spacing: .14em; text-transform: uppercase; font-weight: bold; }}
      .meta, .small {{ color: #64625C; font-size: 8pt; }}
      .banner {{ display: flex; background: #F4F2EC; border: 0.5pt solid #D8D4CA; margin: 4mm 0; }}
      .score {{ background: #0E0F10; color: #F6F4EF; padding: 4mm 6mm; font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif; font-weight: bold; letter-spacing: -0.035em; font-size: 21pt; }}
      .score small {{ color: #B8B2A5; font-family: Helvetica, Arial, sans-serif; font-weight: normal; letter-spacing: 0; font-size: 8pt; }}
      .banner .txt {{ padding: 3mm 5mm; }}
      .banner .txt b {{ font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif; font-weight: bold; letter-spacing: -0.02em; font-size: 12pt; }}
      table {{ width: 100%; border-collapse: collapse; margin: 2mm 0 3mm; }}
      th {{ background: #0E0F10; color: #fff; text-align: left; padding: 1.5mm 2mm; font-size: 7.5pt; }}
      td {{ padding: 1.4mm 2mm; border-bottom: 0.35pt solid #D8D4CA; font-size: 8.5pt; }}
      .redteam {{ background: #F4E9E7; border-left: 1.2mm solid #8A1C24; padding: 3mm 4mm; margin-top: 3mm; }}
      .redteam b {{ font-size: 7.5pt; letter-spacing: .1em; }}
      ul, ol {{ margin: 1mm 0 2mm 5mm; padding: 0; }} li {{ margin: 0.7mm 0; }}
      .disc {{ color: #64625C; font-size: 7.2pt; margin-top: 6mm; border-top: 0.4pt solid #D8D4CA; padding-top: 2mm; }}
    </style></head><body>
      <div class="eyebrow">{e(T['eyebrow'])}</div>
      <h1>{e(company.get('name'))}</h1>
      <div class="meta">KBO {e(company.get('formatted_number'))} · {e(company.get('legal_form') or '')} · {e(_region_label(company.get('region'), lang))} · {company.get('years_active')} {'jaar actief' if lang == 'nl' else 'years active'}</div>
      <div class="banner"><div class="score">{score.get('total')}<small> /100</small><br/><small>{e(T['score']).upper()}</small></div>
        <div class="txt"><b>{e(payload.get('verdict_label') or '')}</b><br/><span class="small">{e(_band_label(score.get('band', ''), lang))} · {e(T['generated'])} {e(_fmt_date(payload.get('generated_at')))}</span></div></div>
      <h2>{e(T['exec_summary'])}</h2><p>{e(llm.get('executive_summary') or '')}</p>
      <h2>{e(T['financials'])}</h2>
      <table><thead><tr><th>{e(T['year'])}</th><th>{e(T['turnover'])}</th><th>{e(T['net_income'])}</th><th>{e(T['equity'])}</th><th>{e(T['net_margin'])}</th><th>{e(T['solvency'])}</th></tr></thead><tbody>{rows}</tbody></table>
      <h2>{e(T['red_flags'])}</h2><ul>{flags_html}</ul>
      <h2>{e(T['thesis'])}</h2><ul>{thesis_html}</ul><p>{e(llm.get('financial_commentary') or '')}</p>
      <div class="redteam"><b>{e(T['redteam']).upper()}</b><br/><br/>{e(llm.get('red_team_critique') or '')}</div>
      <h2>{e(T['valuation'])}</h2><ul>{val_html}</ul>
      <h2>{e(T['dd'])}</h2><ol>{dd_html}</ol>
      <p class="disc">{e(payload.get('disclaimer') or DISCLAIMER[lang])}</p>
    </body></html>"""
    return HTML(string=html).write_pdf()


# --------------------------------------------------------------------------- #
# Weekly radar workbook
# --------------------------------------------------------------------------- #
def build_radar_xlsx(matches: List[Dict[str, Any]], meta: Dict[str, Any]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font

    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    lang = "en" if meta.get("lang") == "en" else "nl"
    T = _pdf_labels(lang)
    r = _xl_title(ws, "Praes — Wekelijkse Sector Screening" if lang == "nl" else "Praes — Weekly Sector Screening",
                  f"{T['generated']} {_fmt_date(meta.get('generated_at'))}", 6)
    rows = [
        ("Abonnement" if lang == "nl" else "Subscription", meta.get("company_name") or "—"),
        ("E-mail", meta.get("email") or "—"),
        ("Sectoren" if lang == "nl" else "Sectors", ", ".join(meta.get("sector_labels") or []) or "—"),
        ("Regio" if lang == "nl" else "Region", _region_label(meta.get("region"), lang)),
        ("Min. eigen vermogen" if lang == "nl" else "Min. equity", scoring.fmt_eur(meta.get("min_equity_eur"), lang) if meta.get("min_equity_eur") is not None else "—"),
        ("Min. nettoresultaat" if lang == "nl" else "Min. net result", scoring.fmt_eur(meta.get("min_net_income_eur"), lang) if meta.get("min_net_income_eur") is not None else "—"),
        ("Min. jaren actief" if lang == "nl" else "Min. years active", str(meta.get("min_years_active")) if meta.get("min_years_active") is not None else "—"),
        ("Kandidaten gescand" if lang == "nl" else "Candidates scanned", str(meta.get("candidates_scanned", 0))),
        ("Nieuwe matches" if lang == "nl" else "New matches", str(len(matches))),
        ("Eerder verzonden" if lang == "nl" else "Previously sent", str(meta.get("previously_sent", 0))),
    ]
    for label, value in rows:
        ws.cell(row=r, column=1, value=label).font = Font(name="Arial", bold=True, size=9, color=MUTED)
        ws.cell(row=r, column=2, value=value).font = Font(name="Arial", size=10, color=INK)
        r += 1
    r += 1
    ws.cell(row=r, column=1, value=("Alle cijfers zijn deterministisch berekend uit openbare KBO/NBB-gegevens. "
                                    "Dit is geen beleggingsadvies. Volledige scores en dossiers zijn beschikbaar via het eenmalige IC-rapport."
                                    if lang == "nl" else
                                    "All figures are computed deterministically from public KBO/NBB data. "
                                    "Not investment advice. Full scores and files are available via the one-off IC report.")).font = Font(name="Arial", size=8, italic=True, color=MUTED)
    _xl_widths(ws, [26, 70])
    ws.sheet_view.showGridLines = False

    ws2 = wb.create_sheet("Top matches")
    r = _xl_title(ws2, ("Top matches — gerangschikt op Acquisition Fit Score" if lang == "nl" else "Top matches — ranked by Acquisition Fit Score"), "", 18)
    headers = ([ "Nr", T["name"], "KBO", "Regio" if lang == "nl" else "Region", "NACE", "Jaren actief" if lang == "nl" else "Years active",
                "Score", T["score_band"], "Laatste boekjaar" if lang == "nl" else "Latest FY", T["turnover"], T["net_income"], T["equity"],
                T["net_margin"], T["solvency"], T["current_ratio"], "Rode vlaggen" if lang == "nl" else "Red flags", T["title"], "Bron" if lang == "nl" else "Source"])
    for i, h in enumerate(headers, start=1):
        ws2.cell(row=r, column=i, value=h)
    _xl_style_header(ws2, r, len(headers))
    r += 1
    eur_fmt = '€#,##0;[Red]-€#,##0'
    pct_fmt = '0.0%;[Red]-0.0%'
    for i, m in enumerate(matches[:25], start=1):
        vals = [
            i, m.get("name"), m.get("formatted_number"), _region_label(m.get("region"), lang), m.get("nace_text") or "N/A",
            m.get("years_active"), m.get("score"), _band_label(m.get("band") or "", lang), m.get("latest_year") or "N/A",
            m.get("turnover_eur"), m.get("net_income_eur"), m.get("equity_eur"), m.get("net_margin_pct"), m.get("solvency_pct"),
            m.get("current_ratio"), m.get("red_flag_count", 0), m.get("red_flags_text") or "—", source_label(m.get("data_source")) or "N/A",
        ]
        for ci, v in enumerate(vals, start=1):
            c = ws2.cell(row=r, column=ci)
            if v is None:
                c.value = "N/A"; c.font = Font(name="Arial", size=9, color=MUTED, italic=True)
            else:
                c.value = v
                c.font = Font(name="Arial", size=9, color=INK)
                if ci in (10, 11, 12):
                    c.number_format = eur_fmt
                elif ci in (13, 14):
                    c.value = float(v) / 100.0
                    c.number_format = pct_fmt
                elif ci == 15:
                    c.number_format = '0.00'
                c.alignment = Alignment(vertical="top")
        r += 1
    _xl_widths(ws2, [5, 30, 15, 13, 30, 7, 7, 15, 8, 14, 14, 14, 9, 10, 8, 7, 42, 10])
    ws2.freeze_panes = "C5"
    ws2.sheet_view.showGridLines = False

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
