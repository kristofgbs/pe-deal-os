"""Deterministic financial scoring, red flags and diligence questions.

EVERY figure, ratio, trend and red flag is computed here in Python from the
normalized public filing data (kbo_adapter.py). The LLM only writes prose about
these precomputed facts; `validate_report_grounding` rejects prose that invents a
euro amount, percentage or year not present in the facts.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import config

NA_LABEL = {
    "nl": "N/A — niet neergelegd / verkort schema",
    "en": "N/A — not filed / abbreviated schema",
}

SCORE_BANDS = ("strong", "moderate", "weak")


# --------------------------------------------------------------------------- #
# small safe-math helpers
# --------------------------------------------------------------------------- #
def _num(value: Any) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _round(value: Optional[float], digits: int = 1) -> Optional[float]:
    return None if value is None else round(value, digits)


def _pct(numerator: Optional[float], denominator: Optional[float]) -> Optional[float]:
    if numerator is None or denominator is None or denominator == 0:
        return None
    return round(numerator / denominator * 100.0, 1)


def _ratio(numerator: Optional[float], denominator: Optional[float]) -> Optional[float]:
    if numerator is None or denominator is None or denominator == 0:
        return None
    return round(numerator / denominator, 2)


def _growth(cur: Optional[float], prev: Optional[float]) -> Optional[float]:
    if cur is None or prev is None or prev == 0:
        return None
    return round((cur - prev) / abs(prev) * 100.0, 1)


def fmt_eur(value: Optional[float], lang: str = "nl") -> str:
    if value is None:
        return "N/A"
    n = round(float(value))
    sign = "-" if n < 0 else ""
    sep = "." if lang == "nl" else ","
    return f"{sign}€{abs(n):,.0f}".replace(",", sep)


def fmt_pct(value: Optional[float], lang: str = "nl") -> str:
    if value is None:
        return "N/A"
    text = f"{value:.1f}"
    if lang == "nl":
        text = text.replace(".", ",")
    return f"{text}%"


# --------------------------------------------------------------------------- #
# metrics (per year + multi-year deltas)
# --------------------------------------------------------------------------- #
def compute_metrics(company: Dict[str, Any]) -> Dict[str, Any]:
    years_in = sorted(
        [y for y in (company.get("financial_years") or []) if isinstance(y, dict) and y.get("year") is not None],
        key=lambda y: int(y["year"]),
        reverse=True,
    )[:3]

    yearly: List[Dict[str, Any]] = []
    for idx, y in enumerate(years_in):
        turnover = _num(y.get("turnover_eur"))
        gross = _num(y.get("gross_margin_eur"))
        op = _num(y.get("operating_profit_eur"))
        dep = _num(y.get("depreciation_eur"))
        ebitda_reported = _num(y.get("ebitda_eur"))
        net = _num(y.get("net_income_eur"))
        equity = _num(y.get("equity_eur"))
        assets = _num(y.get("total_assets_eur"))
        cur_assets = _num(y.get("current_assets_eur"))
        st_debt = _num(y.get("short_term_debt_eur"))
        lt_debt = _num(y.get("long_term_debt_eur"))
        cash = _num(y.get("cash_eur"))
        employees = _num(y.get("employees_fte"))

        # EBITDA proxy: reported EBITDA if given, else operating profit + depreciation
        ebitda_proxy: Optional[float] = ebitda_reported
        ebitda_is_proxy = False
        if ebitda_proxy is None and op is not None and dep is not None:
            ebitda_proxy = round(op + dep, 1)
            ebitda_is_proxy = True

        # net debt proxy: short + long term debt - cash (None unless cash and at least one debt are known)
        net_debt: Optional[float] = None
        if cash is not None and (st_debt is not None or lt_debt is not None):
            net_debt = round((st_debt or 0.0) + (lt_debt or 0.0) - cash, 1)

        prev = years_in[idx + 1] if idx + 1 < len(years_in) else None
        prev_net = _num(prev.get("net_income_eur")) if prev else None
        prev_equity = _num(prev.get("equity_eur")) if prev else None
        prev_turnover = _num(prev.get("turnover_eur")) if prev else None
        prev_emp = _num(prev.get("employees_fte")) if prev else None

        yearly.append({
            "year": int(y["year"]),
            "filing_model": y.get("filing_model"),
            "turnover_eur": turnover,
            "gross_margin_eur": gross,
            "ebitda_eur": ebitda_reported,
            "operating_profit_eur": op,
            "depreciation_eur": dep,
            "net_income_eur": net,
            "equity_eur": equity,
            "total_assets_eur": assets,
            "current_assets_eur": cur_assets,
            "short_term_debt_eur": st_debt,
            "long_term_debt_eur": lt_debt,
            "cash_eur": cash,
            "employees_fte": employees,
            "filing_date": y.get("filing_date"),
            "is_late_filing": y.get("is_late_filing"),
            # computed
            "net_margin_pct": _pct(net, turnover),
            "gross_margin_pct": _pct(gross, turnover),
            "ebitda_proxy_eur": ebitda_proxy,
            "ebitda_is_proxy": ebitda_is_proxy,
            "roe_pct": _pct(net, equity) if equity is not None and equity > 0 else None,
            "solvency_pct": _pct(equity, assets),
            "current_ratio": _ratio(cur_assets, st_debt),
            "net_debt_proxy_eur": net_debt,
            "employees_delta": (employees - prev_emp) if (employees is not None and prev_emp is not None) else None,
            "equity_growth_yoy_pct": _growth(equity, prev_equity),
            "net_income_growth_yoy_pct": _growth(net, prev_net),
            "turnover_growth_yoy_pct": _growth(turnover, prev_turnover),
            "has_previous_year": prev is not None,
        })

    latest = yearly[0] if yearly else {}
    return {
        "yearly": yearly,
        "latest": latest,
        "years_available": len(yearly),
        "years_active": company.get("years_active"),
    }


# --------------------------------------------------------------------------- #
# red flags (deterministic; severity high | medium | low)
# --------------------------------------------------------------------------- #
def _parse_date(value: Any) -> Optional[date]:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _months_ago(value: Any, today: date, months: int = 18) -> bool:
    d = _parse_date(value)
    if not d or d > today:
        return False
    return d >= today - timedelta(days=int(months * 30.44))


def _flag(
    code: str,
    severity: str,
    titles: Dict[str, str],
    evidence: Dict[str, str],
    year: Optional[int] = None,
) -> Dict[str, Any]:
    return {
        "code": code,
        "severity": severity,
        "title_nl": titles["nl"],
        "title_en": titles["en"],
        "evidence_nl": evidence["nl"],
        "evidence_en": evidence["en"],
        "year": year,
    }


def generate_red_flags(company: Dict[str, Any], metrics: Dict[str, Any], today: Optional[date] = None) -> List[Dict[str, Any]]:
    today = today or date.today()
    yearly = metrics.get("yearly") or []
    latest = metrics.get("latest") or {}
    if not latest:
        return []

    flags: List[Dict[str, Any]] = []
    year = latest.get("year")

    # 1. negative equity
    equity = latest.get("equity_eur")
    if equity is not None and equity < 0:
        solv = latest.get("solvency_pct")
        solv_txt = {"nl": f" (solvabiliteit {fmt_pct(solv, 'nl')})", "en": f" (solvency {fmt_pct(solv, 'en')})"} if solv is not None else {"nl": "", "en": ""}
        flags.append(_flag(
            "negative_equity", "high",
            {"nl": "Negatief eigen vermogen", "en": "Negative equity"},
            {
                "nl": f"Het eigen vermogen bedroeg {fmt_eur(equity, 'nl')} op het einde van boekjaar {year}{solv_txt['nl']}.",
                "en": f"Equity was {fmt_eur(equity, 'en')} at the end of financial year {year}{solv_txt['en']}.",
            },
            year,
        ))

    # 2. two or more consecutive loss years (starting from the latest year)
    streak: List[Dict[str, Any]] = []
    for row in yearly:
        ni = row.get("net_income_eur")
        if ni is not None and ni < 0:
            streak.append(row)
        else:
            break
    if len(streak) >= 2:
        parts_nl = ", ".join(f"{fmt_eur(r['net_income_eur'], 'nl')} ({r['year']})" for r in reversed(streak))
        parts_en = ", ".join(f"{fmt_eur(r['net_income_eur'], 'en')} ({r['year']})" for r in reversed(streak))
        flags.append(_flag(
            "negative_net_income_streak", "high",
            {"nl": "Verlieslatend in twee of meer opeenvolgende jaren", "en": "Loss-making in two or more consecutive years"},
            {
                "nl": f"Nettoverlies in {len(streak)} opeenvolgende jaren: {parts_nl}.",
                "en": f"Net loss in {len(streak)} consecutive years: {parts_en}.",
            },
            year,
        ))

    # 3. sharp profit drop (>30% YoY on a positive prior profit)
    if len(yearly) >= 2:
        cur_ni, prev_ni = yearly[0].get("net_income_eur"), yearly[1].get("net_income_eur")
        cur_y, prev_y = yearly[0].get("year"), yearly[1].get("year")
        if cur_ni is not None and prev_ni is not None and prev_ni > 0 and cur_ni < prev_ni:
            drop = (prev_ni - cur_ni) / prev_ni * 100.0
            if drop > 30:
                severity = "high" if drop > 50 else "medium"
                flags.append(_flag(
                    "profit_drop", severity,
                    {"nl": f"Scherpe winstdaling ({fmt_pct(round(drop, 1), 'nl')} j-o-j)", "en": f"Sharp profit drop ({fmt_pct(round(drop, 1), 'en')} YoY)"},
                    {
                        "nl": f"De nettowinst daalde met {fmt_pct(round(drop, 1), 'nl')} van {fmt_eur(prev_ni, 'nl')} ({prev_y}) naar {fmt_eur(cur_ni, 'nl')} ({cur_y}).",
                        "en": f"Net profit fell {fmt_pct(round(drop, 1), 'en')} from {fmt_eur(prev_ni, 'en')} ({prev_y}) to {fmt_eur(cur_ni, 'en')} ({cur_y}).",
                    },
                    cur_y,
                ))

    # 4. liquidity crunch (current ratio < 1.0)
    cr = latest.get("current_ratio")
    if cr is not None and cr < 1.0:
        ca, st = latest.get("current_assets_eur"), latest.get("short_term_debt_eur")
        severity = "high" if cr < 0.8 else "medium"
        flags.append(_flag(
            "liquidity_crunch", severity,
            {"nl": "Liquiditeitskrapte (current ratio onder 1,0)", "en": "Liquidity crunch (current ratio below 1.0)"},
            {
                "nl": f"Lopende middelen {fmt_eur(ca, 'nl')} tegenover korte schulden {fmt_eur(st, 'nl')} in {year} (current ratio {str(cr).replace('.', ',')}).",
                "en": f"Current assets {fmt_eur(ca, 'en')} versus short-term debt {fmt_eur(st, 'en')} in {year} (current ratio {cr}).",
            },
            year,
        ))

    # 5. late or missing annual filing
    late = latest.get("is_late_filing")
    filing_date = latest.get("filing_date")
    latest_year = year or 0
    overdue_unfiled = filing_date is None and latest_year <= today.year - 1 and today >= date(latest_year + 1, 7, 31)
    if late is True or overdue_unfiled:
        if filing_date:
            ev = {
                "nl": f"Jaarrekening {latest_year} werd neergelegd op {filing_date}, na de wettelijke termijn (31 juli {latest_year + 1}).",
                "en": f"Annual accounts {latest_year} were filed on {filing_date}, after the legal deadline (31 July {latest_year + 1}).",
            }
        else:
            ev = {
                "nl": f"Geen neerlegging gevonden voor boekjaar {latest_year}; de wettelijke termijn (31 juli {latest_year + 1}) is verstreken.",
                "en": f"No filing found for financial year {latest_year}; the legal deadline (31 July {latest_year + 1}) has passed.",
            }
        flags.append(_flag(
            "late_filing", "medium",
            {"nl": "Jaarrekening laattijdig of niet neergelegd", "en": "Annual accounts filed late or not filed"},
            ev,
            latest_year,
        ))

    # 6. rapid governance turnover: 2+ director changes in the last 18 months
    gov_dates: List[date] = []
    for ev in company.get("recent_gazette_events") or []:
        text = f"{ev.get('type', '')} {ev.get('summary', '')}".lower()
        if any(k in text for k in ("director change", "bestuurderswijziging", "governance change", "benoeming", "ontslag")):
            d = _parse_date(ev.get("date"))
            if d and _months_ago(ev.get("date"), today, 18):
                gov_dates.append(d)
    for role in company.get("management_roles") or []:
        d = _parse_date(role.get("start_date"))
        if d and _months_ago(role.get("start_date"), today, 18):
            gov_dates.append(d)
    gov_dates = sorted(set(gov_dates))
    if len(gov_dates) >= 2:
        dates_txt = ", ".join(d.isoformat() for d in gov_dates)
        flags.append(_flag(
            "governance_turnover", "medium",
            {"nl": "Snelle bestuurderswissels", "en": "Rapid governance turnover"},
            {
                "nl": f"{len(gov_dates)} bestuurs- of vertegenwoordigingswijzigingen in de laatste 18 maanden ({dates_txt}).",
                "en": f"{len(gov_dates)} director or representation changes in the last 18 months ({dates_txt}).",
            },
            gov_dates[-1].year,
        ))

    # 7. capital reduction event
    for ev in company.get("recent_gazette_events") or []:
        text = f"{ev.get('type', '')} {ev.get('summary', '')}".lower()
        if any(k in text for k in ("capital reduction", "kapitaalvermindering", "réduction de capital")):
            d = _parse_date(ev.get("date"))
            flags.append(_flag(
                "capital_reduction", "medium",
                {"nl": "Kapitaalvermindering", "en": "Capital reduction"},
                {
                    "nl": f"Kapitaalvermindering op {ev.get('date')}: {ev.get('summary') or 'kapitaal teruggebracht'}.",
                    "en": f"Capital reduction on {ev.get('date')}: {ev.get('summary') or 'share capital reduced'}.",
                },
                d.year if d else None,
            ))
            break

    # 8. abbreviated / micro schema opacity (turnover not disclosed)
    if latest.get("turnover_eur") is None:
        flags.append(_flag(
            "abbreviated_schema", "low",
            {"nl": "Omzet niet bekendgemaakt (verkort schema)", "en": "Turnover not disclosed (abbreviated schema)"},
            {
                "nl": f"Geen omzetcijfer neergelegd voor boekjaar {year} (micro- of verkort schema — gangbaar bij Belgische kleine ondernemingen). Omzet- en margescores blijven N/A.",
                "en": f"No turnover disclosed for financial year {year} (micro or abbreviated schema — common for Belgian small companies). Turnover and margin scores stay N/A.",
            },
            year,
        ))

    # 9. equity erosion (equity down > 20% YoY)
    if len(yearly) >= 2:
        eq_cur, eq_prev = yearly[0].get("equity_eur"), yearly[1].get("equity_eur")
        g = yearly[0].get("equity_growth_yoy_pct")
        if eq_cur is not None and eq_prev is not None and g is not None and g <= -20:
            flags.append(_flag(
                "equity_erosion", "medium",
                {"nl": "Sterke daling eigen vermogen", "en": "Significant equity erosion"},
                {
                    "nl": f"Het eigen vermogen daalde met {fmt_pct(abs(g), 'nl')} van {fmt_eur(eq_prev, 'nl')} ({yearly[1].get('year')}) naar {fmt_eur(eq_cur, 'nl')} ({yearly[0].get('year')}).",
                    "en": f"Equity fell {fmt_pct(abs(g), 'en')} from {fmt_eur(eq_prev, 'en')} ({yearly[1].get('year')}) to {fmt_eur(eq_cur, 'en')} ({yearly[0].get('year')}).",
                },
                yearly[0].get("year"),
            ))

    rank = {"high": 0, "medium": 1, "low": 2}
    flags.sort(key=lambda f: (rank.get(f["severity"], 3), f["code"]))
    return flags


def localize_red_flags(flags: List[Dict[str, Any]], lang: str = "nl") -> List[Dict[str, Any]]:
    key = "nl" if lang == "nl" else "en"
    return [
        {
            "code": f["code"],
            "severity": f["severity"],
            "title": f.get(f"title_{key}"),
            "evidence": f.get(f"evidence_{key}"),
            "year": f.get("year"),
        }
        for f in flags
    ]


# --------------------------------------------------------------------------- #
# Acquisition Fit Score (0-100, transparent sub-scores)
# --------------------------------------------------------------------------- #
def _points_rows(rows: List[Dict[str, Any]]) -> Tuple[int, List[Dict[str, Any]]]:
    total = 0
    out = []
    for r in rows:
        pts = int(r["points"])
        total += pts
        out.append({
            "key": r["key"],
            "label": r["label"],
            "max": r["max"],
            "points": pts,
            "note": r["note"],
        })
    return total, out


def _lab(nl: str, en: str) -> Dict[str, str]:
    return {"nl": nl, "en": en}


def acquisition_score(company: Dict[str, Any], metrics: Dict[str, Any], red_flags: List[Dict[str, Any]], today: Optional[date] = None) -> Dict[str, Any]:
    today = today or date.today()
    yearly = metrics.get("yearly") or []
    latest = metrics.get("latest") or {}
    years_active = company.get("years_active")
    flags_codes = {f["code"] for f in red_flags}

    # ---- Financial Quality (max 30) ----
    nm = latest.get("net_margin_pct")
    if nm is None:
        nm_pts, nm_note = 0, _lab("N/A (omzet niet bekendgemaakt)", "N/A (turnover not disclosed)")
    elif nm >= 12:
        nm_pts, nm_note = 10, _lab(f"Nettomarge {fmt_pct(nm, 'nl')} (sterk)", f"Net margin {fmt_pct(nm, 'en')} (strong)")
    elif nm >= 8:
        nm_pts, nm_note = 8, _lab(f"Nettomarge {fmt_pct(nm, 'nl')}", f"Net margin {fmt_pct(nm, 'en')}")
    elif nm >= 5:
        nm_pts, nm_note = 6, _lab(f"Nettomarge {fmt_pct(nm, 'nl')}", f"Net margin {fmt_pct(nm, 'en')}")
    elif nm >= 2:
        nm_pts, nm_note = 3, _lab(f"Nettomarge {fmt_pct(nm, 'nl')} (dun)", f"Net margin {fmt_pct(nm, 'en')} (thin)")
    elif nm >= 0:
        nm_pts, nm_note = 1, _lab(f"Nettomarge {fmt_pct(nm, 'nl')} (zeer dun)", f"Net margin {fmt_pct(nm, 'en')} (very thin)")
    else:
        nm_pts, nm_note = 0, _lab(f"Nettomarge {fmt_pct(nm, 'nl')} (verlies)", f"Net margin {fmt_pct(nm, 'en')} (loss)")

    ni = latest.get("net_income_eur")
    if ni is None:
        ni_pts, ni_note = 0, _lab("N/A", "N/A")
    elif ni > 0:
        ni_pts, ni_note = 5, _lab(f"Winstgevend: {fmt_eur(ni, 'nl')}", f"Profitable: {fmt_eur(ni, 'en')}")
    else:
        ni_pts, ni_note = 0, _lab(f"Nettoresultaat {fmt_eur(ni, 'nl')}", f"Net result {fmt_eur(ni, 'en')}")

    g_ni = latest.get("net_income_growth_yoy_pct")
    if g_ni is None:
        g_pts, g_note = 0, _lab("N/A (geen vergelijkbaar vorig jaar)", "N/A (no comparable prior year)")
    elif g_ni >= 10:
        g_pts, g_note = 8, _lab(f"Winstgroei {fmt_pct(g_ni, 'nl')} j-o-j", f"Profit growth {fmt_pct(g_ni, 'en')} YoY")
    elif g_ni >= 3:
        g_pts, g_note = 6, _lab(f"Winstgroei {fmt_pct(g_ni, 'nl')} j-o-j", f"Profit growth {fmt_pct(g_ni, 'en')} YoY")
    elif g_ni >= 0:
        g_pts, g_note = 4, _lab(f"Winstgroei {fmt_pct(g_ni, 'nl')} j-o-j", f"Profit growth {fmt_pct(g_ni, 'en')} YoY")
    elif g_ni >= -15:
        g_pts, g_note = 2, _lab(f"Winstgroei {fmt_pct(g_ni, 'nl')} j-o-j", f"Profit growth {fmt_pct(g_ni, 'en')} YoY")
    else:
        g_pts, g_note = 0, _lab(f"Winstgroei {fmt_pct(g_ni, 'nl')} j-o-j", f"Profit growth {fmt_pct(g_ni, 'en')} YoY")

    g_to = latest.get("turnover_growth_yoy_pct")
    if g_to is None:
        to_pts, to_note = 0, _lab("N/A (omzet niet bekendgemaakt)", "N/A (turnover not disclosed)")
    elif g_to >= 5:
        to_pts, to_note = 4, _lab(f"Omzetgroei {fmt_pct(g_to, 'nl')} j-o-j", f"Turnover growth {fmt_pct(g_to, 'en')} YoY")
    elif g_to >= 0:
        to_pts, to_note = 3, _lab(f"Omzetgroei {fmt_pct(g_to, 'nl')} j-o-j", f"Turnover growth {fmt_pct(g_to, 'en')} YoY")
    elif g_to >= -5:
        to_pts, to_note = 1, _lab(f"Omzetgroei {fmt_pct(g_to, 'nl')} j-o-j", f"Turnover growth {fmt_pct(g_to, 'en')} YoY")
    else:
        to_pts, to_note = 0, _lab(f"Omzetgroei {fmt_pct(g_to, 'nl')} j-o-j", f"Turnover growth {fmt_pct(g_to, 'en')} YoY")

    ebitda = latest.get("ebitda_proxy_eur")
    if ebitda is None:
        eb_pts, eb_note = 0, _lab("N/A (EBITDA niet berekenbaar)", "N/A (EBITDA not computable)")
    elif ebitda > 0:
        eb_pts, eb_note = 3, _lab(f"EBITDA-proxy {fmt_eur(ebitda, 'nl')}", f"EBITDA proxy {fmt_eur(ebitda, 'en')}")
    else:
        eb_pts, eb_note = 0, _lab(f"EBITDA-proxy {fmt_eur(ebitda, 'nl')}", f"EBITDA proxy {fmt_eur(ebitda, 'en')}")

    fq_total, fq_rows = _points_rows([
        {"key": "net_margin", "label": _lab("Nettomarge", "Net margin"), "max": 10, "points": nm_pts, "note": nm_note},
        {"key": "profitability", "label": _lab("Winstgevendheid", "Profitability"), "max": 5, "points": ni_pts, "note": ni_note},
        {"key": "profit_growth", "label": _lab("Winstgroei", "Profit growth"), "max": 8, "points": g_pts, "note": g_note},
        {"key": "turnover_growth", "label": _lab("Omzetgroei", "Turnover growth"), "max": 4, "points": to_pts, "note": to_note},
        {"key": "ebitda", "label": _lab("EBITDA-proxy", "EBITDA proxy"), "max": 3, "points": eb_pts, "note": eb_note},
    ])

    # ---- Stability & Age (max 20) ----
    if years_active is None:
        age_pts, age_note = 0, _lab("N/A (oprichtingsdatum onbekend)", "N/A (start date unknown)")
    elif years_active >= 20:
        age_pts, age_note = 12, _lab(f"{years_active} jaar actief", f"{years_active} years active")
    elif years_active >= 10:
        age_pts, age_note = 9, _lab(f"{years_active} jaar actief", f"{years_active} years active")
    elif years_active >= 5:
        age_pts, age_note = 6, _lab(f"{years_active} jaar actief", f"{years_active} years active")
    elif years_active >= 2:
        age_pts, age_note = 3, _lab(f"{years_active} jaar actief", f"{years_active} years active")
    else:
        age_pts, age_note = 1, _lab(f"{years_active} jaar actief", f"{years_active} years active")

    ni_values = [r.get("net_income_eur") for r in yearly if r.get("net_income_eur") is not None]
    if not ni_values:
        cons_pts, cons_note = 0, _lab("N/A", "N/A")
    elif all(v > 0 for v in ni_values):
        cons_pts, cons_note = 8, _lab(f"Winstgevend in alle {len(ni_values)} beschikbare jaren", f"Profitable in all {len(ni_values)} available years")
    elif sum(1 for v in ni_values if v > 0) * 2 >= len(ni_values):
        cons_pts, cons_note = 4, _lab("Wisselend resultaat over de jaren", "Mixed results across years")
    else:
        cons_pts, cons_note = 0, _lab("Overwegend verlieslatend", "Mostly loss-making")

    sa_total, sa_rows = _points_rows([
        {"key": "age", "label": _lab("Leeftijd onderneming", "Company age"), "max": 12, "points": age_pts, "note": age_note},
        {"key": "profit_consistency", "label": _lab("Winstconsistentie", "Profit consistency"), "max": 8, "points": cons_pts, "note": cons_note},
    ])

    # ---- Balance Sheet Health (max 25) ----
    solv = latest.get("solvency_pct")
    if solv is None:
        so_pts, so_note = 0, _lab("N/A", "N/A")
    elif solv >= 40:
        so_pts, so_note = 10, _lab(f"Solvabiliteit {fmt_pct(solv, 'nl')}", f"Solvency {fmt_pct(solv, 'en')}")
    elif solv >= 25:
        so_pts, so_note = 8, _lab(f"Solvabiliteit {fmt_pct(solv, 'nl')}", f"Solvency {fmt_pct(solv, 'en')}")
    elif solv >= 15:
        so_pts, so_note = 5, _lab(f"Solvabiliteit {fmt_pct(solv, 'nl')}", f"Solvency {fmt_pct(solv, 'en')}")
    elif solv >= 5:
        so_pts, so_note = 2, _lab(f"Solvabiliteit {fmt_pct(solv, 'nl')}", f"Solvency {fmt_pct(solv, 'en')}")
    else:
        so_pts, so_note = 0, _lab(f"Solvabiliteit {fmt_pct(solv, 'nl')} (zwak)", f"Solvency {fmt_pct(solv, 'en')} (weak)")

    cr = latest.get("current_ratio")
    if cr is None:
        cr_pts, cr_note = 0, _lab("N/A", "N/A")
    elif cr >= 1.5:
        cr_pts, cr_note = 8, _lab(f"Current ratio {str(cr).replace('.', ',')}", f"Current ratio {cr}")
    elif cr >= 1.2:
        cr_pts, cr_note = 6, _lab(f"Current ratio {str(cr).replace('.', ',')}", f"Current ratio {cr}")
    elif cr >= 1.0:
        cr_pts, cr_note = 4, _lab(f"Current ratio {str(cr).replace('.', ',')}", f"Current ratio {cr}")
    elif cr >= 0.8:
        cr_pts, cr_note = 1, _lab(f"Current ratio {str(cr).replace('.', ',')}", f"Current ratio {cr}")
    else:
        cr_pts, cr_note = 0, _lab(f"Current ratio {str(cr).replace('.', ',')} (krap)", f"Current ratio {cr} (tight)")

    nd = latest.get("net_debt_proxy_eur")
    if nd is None:
        nd_pts, nd_note = 0, _lab("N/A (schuld of cash niet bekend)", "N/A (debt or cash not disclosed)")
    elif nd <= 0:
        nd_pts, nd_note = 7, _lab(f"Netto cash {fmt_eur(abs(nd), 'nl')}", f"Net cash {fmt_eur(abs(nd), 'en')}")
    elif ebitda is not None and ebitda > 0:
        leverage = nd / ebitda
        if leverage <= 1:
            nd_pts, nd_note = 6, _lab(f"Netto schuld {fmt_eur(nd, 'nl')} ({leverage:.1f}x EBITDA-proxy)".replace(".", ","), f"Net debt {fmt_eur(nd, 'en')} ({leverage:.1f}x EBITDA proxy)")
        elif leverage <= 2.5:
            nd_pts, nd_note = 4, _lab(f"Netto schuld {fmt_eur(nd, 'nl')} ({leverage:.1f}x EBITDA-proxy)".replace(".", ","), f"Net debt {fmt_eur(nd, 'en')} ({leverage:.1f}x EBITDA proxy)")
        elif leverage <= 4:
            nd_pts, nd_note = 2, _lab(f"Netto schuld {fmt_eur(nd, 'nl')} ({leverage:.1f}x EBITDA-proxy)".replace(".", ","), f"Net debt {fmt_eur(nd, 'en')} ({leverage:.1f}x EBITDA proxy)")
        else:
            nd_pts, nd_note = 0, _lab(f"Netto schuld {fmt_eur(nd, 'nl')} (>4x EBITDA-proxy)".replace(".", ","), f"Net debt {fmt_eur(nd, 'en')} (>4x EBITDA proxy)")
    else:
        eq = latest.get("equity_eur")
        if eq is not None and eq > 0 and nd <= eq * 0.5:
            nd_pts, nd_note = 5, _lab(f"Netto schuld {fmt_eur(nd, 'nl')} (EBITDA-proxy N/A)", f"Net debt {fmt_eur(nd, 'en')} (EBITDA proxy N/A)")
        elif eq is not None and eq > 0 and nd <= eq:
            nd_pts, nd_note = 3, _lab(f"Netto schuld {fmt_eur(nd, 'nl')} (EBITDA-proxy N/A)", f"Net debt {fmt_eur(nd, 'en')} (EBITDA proxy N/A)")
        else:
            nd_pts, nd_note = 1, _lab(f"Netto schuld {fmt_eur(nd, 'nl')} (EBITDA-proxy N/A)", f"Net debt {fmt_eur(nd, 'en')} (EBITDA proxy N/A)")

    bs_total, bs_rows = _points_rows([
        {"key": "solvency", "label": _lab("Solvabiliteit", "Solvency"), "max": 10, "points": so_pts, "note": so_note},
        {"key": "current_ratio", "label": _lab("Liquiditeit", "Liquidity"), "max": 8, "points": cr_pts, "note": cr_note},
        {"key": "net_debt", "label": _lab("Netto schuld", "Net debt"), "max": 7, "points": nd_pts, "note": nd_note},
    ])

    # ---- Filing Discipline (max 15) ----
    late_values = [r.get("is_late_filing") for r in yearly]
    if latest.get("is_late_filing") is False:
        f1_pts, f1_note = 8, _lab("Laatste jaarrekening tijdig neergelegd", "Latest accounts filed on time")
    elif latest.get("is_late_filing") is True:
        f1_pts, f1_note = 0, _lab("Laatste jaarrekening laattijdig of niet neergelegd", "Latest accounts late or not filed")
    else:
        f1_pts, f1_note = 4, _lab("Neerleggingstermijn onbekend", "Filing timing unknown")

    if not yearly:
        f2_pts, f2_note = 0, _lab("Geen jaarrekeningen beschikbaar", "No annual accounts available")
    elif all(v is False for v in late_values) and late_values:
        f2_pts, f2_note = 4, _lab("Alle beschikbare jaren tijdig", "All available years on time")
    elif any(v is True for v in late_values):
        f2_pts, f2_note = 0, _lab("Minstens één jaar laattijdig", "At least one year late")
    else:
        f2_pts, f2_note = 2, _lab("Neerleggingsdiscipline deels onbekend", "Filing discipline partly unknown")

    latest_year = latest.get("year")
    if latest_year is None:
        f3_pts, f3_note = 0, _lab("N/A", "N/A")
    elif latest_year >= today.year - 1:
        f3_pts, f3_note = 3, _lab(f"Recente cijfers (boekjaar {latest_year})", f"Recent figures (FY {latest_year})")
    elif latest_year == today.year - 2:
        f3_pts, f3_note = 1, _lab(f"Boekjaar {latest_year} (één jaar achter)", f"FY {latest_year} (one year behind)")
    else:
        f3_pts, f3_note = 0, _lab(f"Verouderde cijfers (boekjaar {latest_year})", f"Stale figures (FY {latest_year})")

    fd_total, fd_rows = _points_rows([
        {"key": "latest_on_time", "label": _lab("Laatste neerlegging", "Latest filing"), "max": 8, "points": f1_pts, "note": f1_note},
        {"key": "track_record", "label": _lab("Neerleggingshistoriek", "Filing track record"), "max": 4, "points": f2_pts, "note": f2_note},
        {"key": "recency", "label": _lab("Actualiteit cijfers", "Recency of figures"), "max": 3, "points": f3_pts, "note": f3_note},
    ])

    # ---- Succession / Transition Signals (max 10) ----
    if years_active is None:
        s1_pts, s1_note = 0, _lab("N/A", "N/A")
    elif years_active >= 15:
        s1_pts, s1_note = 4, _lab(f"{years_active} jaar: oudere onderneming, opvolging vaker aan de orde", f"{years_active} years: older company, succession more often relevant")
    else:
        s1_pts, s1_note = 0, _lab(f"{years_active} jaar", f"{years_active} years")

    gov_count = 0
    for ev in company.get("recent_gazette_events") or []:
        text = f"{ev.get('type', '')} {ev.get('summary', '')}".lower()
        if any(k in text for k in ("director change", "bestuurderswijziging", "governance change", "benoeming", "ontslag")):
            if _months_ago(ev.get("date"), today, 18):
                gov_count += 1
    if gov_count >= 2:
        s2_pts, s2_note = 6, _lab(f"{gov_count} bestuurderswijzigingen in 18 maanden", f"{gov_count} director changes in 18 months")
    elif gov_count == 1:
        s2_pts, s2_note = 3, _lab("1 bestuurderswijziging in 18 maanden", "1 director change in 18 months")
    else:
        s2_pts, s2_note = 0, _lab("Geen recente bestuurderswijzigingen", "No recent director changes")

    st_total, st_rows = _points_rows([
        {"key": "mature_company", "label": _lab("Volwassen onderneming", "Mature company"), "max": 4, "points": s1_pts, "note": s1_note},
        {"key": "governance_transition", "label": _lab("Bestuurlijke transitie", "Governance transition"), "max": 6, "points": s2_pts, "note": s2_note},
    ])

    total = fq_total + sa_total + bs_total + fd_total + st_total
    band = "strong" if total >= 65 else ("moderate" if total >= 45 else "weak")
    return {
        "total": int(total),
        "band": band,
        "breakdown": [
            {"key": "financial_quality", "label": _lab("Financiële kwaliteit", "Financial quality"), "max": 30, "points": fq_total, "items": fq_rows},
            {"key": "stability_age", "label": _lab("Stabiliteit & leeftijd", "Stability & age"), "max": 20, "points": sa_total, "items": sa_rows},
            {"key": "balance_sheet", "label": _lab("Balansgezondheid", "Balance sheet health"), "max": 25, "points": bs_total, "items": bs_rows},
            {"key": "filing_discipline", "label": _lab("Neerleggingsdiscipline", "Filing discipline"), "max": 15, "points": fd_total, "items": fd_rows},
            {"key": "transition", "label": _lab("Opvolgingssignalen", "Succession signals"), "max": 10, "points": st_total, "items": st_rows},
        ],
        "notes": [
            "Score is een deterministische berekening op gepubliceerde jaarrekeningen; geen advies.",
            "Score is a deterministic calculation on published annual accounts; not advice.",
        ],
    }


# --------------------------------------------------------------------------- #
# Data-backed diligence questions
# --------------------------------------------------------------------------- #
_QUESTION_TEMPLATES: Dict[str, Dict[str, str]] = {
    "negative_equity": {
        "nl": "Hoe plant het bestuur het eigen vermogen te herstellen (kapitaalinjectie, achtergestelde lening of winstinhouding), en welke afspraken met schuldeisers bestaan er?",
        "en": "How does management plan to restore equity (capital injection, subordinated loan or retained earnings), and what agreements with creditors exist?",
    },
    "negative_net_income_streak": {
        "nl": "Welke omzet- en kostenbesparingen moeten de terugkeer naar winstgevendheid onderbouwen, en hoe groot is de liquiditeitsbuffer?",
        "en": "Which revenue and cost measures underpin the return to profitability, and how large is the liquidity buffer?",
    },
    "profit_drop": {
        "nl": "Wat verklaart de daling van het nettoresultaat in het laatste boekjaar (prijsdruk, volume, eenmalige kost), en is die recurrent?",
        "en": "What explains the fall in net profit in the latest financial year (price pressure, volume, one-off cost), and is it recurring?",
    },
    "liquidity_crunch": {
        "nl": "Hoe worden de korte schulden gedekt met de lopende middelen, en welke kredietlijnen of uitstelafspraken bestaan er?",
        "en": "How are short-term liabilities covered by current assets, and which credit lines or deferral agreements exist?",
    },
    "late_filing": {
        "nl": "Waarom werd de jaarrekening te laat of nog niet neergelegd, en zijn er tussentijdse cijfers beschikbaar?",
        "en": "Why were the annual accounts filed late or not yet filed, and are interim figures available?",
    },
    "governance_turnover": {
        "nl": "Wat is de aanleiding van de recente bestuurderswijzigingen, en blijven sleutelfiguren operationeel betrokken?",
        "en": "What is behind the recent director changes, and do key people remain operationally involved?",
    },
    "capital_reduction": {
        "nl": "Wat was het doel van de kapitaalvermindering, en welke aandeelhoudersbesluiten of verbintenissen hangen daarmee samen?",
        "en": "What was the purpose of the capital reduction, and which shareholder resolutions or commitments are linked to it?",
    },
    "abbreviated_schema": {
        "nl": "Vraag de volledige (niet-verkorte) jaarrekening en de omzet per klant of segment op, omdat de neergelegde cijfers geen omzet tonen.",
        "en": "Request the full (non-abbreviated) annual accounts and revenue by customer or segment, since the filed figures do not show turnover.",
    },
    "equity_erosion": {
        "nl": "Welke evolutie zit achter de daling van het eigen vermogen, en is er een aandeelhouders- of herkapitalisatieplan?",
        "en": "What drives the decline in equity, and is there a shareholder or recapitalisation plan?",
    },
}
_GENERIC_QUESTIONS: List[Dict[str, str]] = [
    {
        "nl": "Hoe geconcentreerd is de omzet bij de top-5 klanten, en wanneer verlopen de grootste contracten?",
        "en": "How concentrated is revenue among the top-5 customers, and when do the largest contracts expire?",
    },
    {
        "nl": "Welk deel van de omzet is recurrent (onderhoud, abonnementen) en welk deel is projectgebonden?",
        "en": "What share of revenue is recurring (maintenance, subscriptions) and what share is project-based?",
    },
    {
        "nl": "Hoe afhankelijk is de zaakvoerder van de dagelijkse werking, en wie neemt over bij uitval of overdracht?",
        "en": "How dependent is the business on the owner-manager day to day, and who takes over on absence or transfer?",
    },
]


def generate_diligence_questions(flags: List[Dict[str, Any]], lang: str = "nl") -> List[str]:
    key = "nl" if lang == "nl" else "en"
    questions: List[str] = []
    for f in flags:
        template = _QUESTION_TEMPLATES.get(f.get("code", ""))
        if template and template[key] not in questions:
            questions.append(template[key])
    for g in _GENERIC_QUESTIONS:
        if len(questions) >= 3:
            break
        if g[key] not in questions:
            questions.append(g[key])
    if not questions:
        questions.append(_GENERIC_QUESTIONS[0][key])
    return questions[:5]


# --------------------------------------------------------------------------- #
# Grounding validation for the LLM-written public report
# --------------------------------------------------------------------------- #
def _parse_number_token(token: str) -> Optional[float]:
    t = token.strip().replace(" ", "").replace("\u00a0", "")
    if not t:
        return None
    # If both separators exist, the last one is the decimal separator.
    if "," in t and "." in t:
        if t.rfind(",") > t.rfind("."):
            t = t.replace(".", "").replace(",", ".")
        else:
            t = t.replace(",", "")
    elif "," in t:
        parts = t.split(",")
        if len(parts) > 2:
            t = t.replace(",", "")  # repeated thousands separators
        elif len(parts) == 2 and len(parts[1]) == 3 and len(parts[0]) <= 3:
            t = t.replace(",", "")  # thousands separator (e.g. 10,400)
        else:
            t = t.replace(",", ".")
    elif "." in t:
        parts = t.split(".")
        if len(parts) > 2:
            t = t.replace(".", "")  # repeated thousands separators (e.g. 10.400.000)
        elif len(parts) == 2 and len(parts[1]) == 3 and 1 <= len(parts[0]) <= 3:
            # ambiguous (nl thousands "10.400" or decimal "10.400"); treat 3-digit tail as thousands
            t = t.replace(".", "")
    try:
        return float(t)
    except ValueError:
        return None


_EUR_RE = re.compile(
    r"(?:€|EUR)\s?(-?\d[\d\.,]*(?:\s?(?:mln|miljoen|m|k|duizend|bn|miljard))?)",
    re.IGNORECASE,
)
_PCT_RE = re.compile(r"(-?\d+(?:[.,]\d+)?)\s?%")
_YEAR_RE = re.compile(r"\b(19\d{2}|20\d{2})\b")
_MULT = {"mln": 1_000_000, "miljoen": 1_000_000, "m": 1_000_000, "k": 1_000, "duizend": 1_000, "bn": 1_000_000_000, "miljard": 1_000_000_000}


def _collect_facts_numbers(company: Dict[str, Any], metrics: Dict[str, Any], red_flags: List[Dict[str, Any]]) -> Dict[str, Any]:
    euros: List[float] = []
    pcts: List[float] = []
    years: set = set()
    start = _parse_date(company.get("start_date"))
    if start:
        years.add(start.year)
    years.add(date.today().year)
    for y in metrics.get("yearly") or []:
        years.add(int(y["year"]))
        for k in ("turnover_eur", "gross_margin_eur", "ebitda_eur", "operating_profit_eur", "depreciation_eur",
                  "net_income_eur", "equity_eur", "total_assets_eur", "current_assets_eur", "short_term_debt_eur",
                  "long_term_debt_eur", "cash_eur", "ebitda_proxy_eur", "net_debt_proxy_eur"):
            v = y.get(k)
            if v is not None:
                euros.append(abs(float(v)))
        for k in ("net_margin_pct", "gross_margin_pct", "roe_pct", "solvency_pct", "equity_growth_yoy_pct",
                  "net_income_growth_yoy_pct", "turnover_growth_yoy_pct"):
            v = y.get(k)
            if v is not None:
                pcts.append(float(v))
        if y.get("current_ratio") is not None:
            pcts.append(float(y["current_ratio"]))
        if y.get("filing_date"):
            d = _parse_date(y["filing_date"])
            if d:
                years.add(d.year)
    for ev in company.get("recent_gazette_events") or []:
        d = _parse_date(ev.get("date"))
        if d:
            years.add(d.year)
    for role in company.get("management_roles") or []:
        for k in ("start_date", "end_date"):
            d = _parse_date(role.get(k))
            if d:
                years.add(d.year)
    # Numbers that appear in deterministic flag evidence are facts too.
    for f in red_flags:
        for k in ("evidence_nl", "evidence_en"):
            text = f.get(k) or ""
            for m in _EUR_RE.finditer(text):
                n = _parse_number_token(m.group(1).split()[0])
                if n is not None:
                    euros.append(abs(n))
            for m in _PCT_RE.finditer(text):
                n = _parse_number_token(m.group(1))
                if n is not None:
                    pcts.append(abs(n))
    return {"euros": euros, "pcts": pcts, "years": years}


def _euro_grounded(value: float, allowed: List[float]) -> bool:
    av = abs(value)
    for a in allowed:
        if a == 0:
            if av <= 1:
                return True
            continue
        if abs(av - a) <= max(1.0, abs(a) * 0.005):  # 0.5% tolerance for rounding
            return True
    return False


def _pct_grounded(value: float, allowed: List[float]) -> bool:
    av = abs(value)
    for a in allowed:
        if abs(av - abs(a)) <= 0.05:
            return True
        if av == float(round(a)):
            return True
        if av == abs(round(a, 1)):
            return True
    return False


def validate_report_grounding(
    report: Dict[str, Any],
    company: Dict[str, Any],
    metrics: Dict[str, Any],
    red_flags: List[Dict[str, Any]],
    lang: str,
) -> List[str]:
    """Return a list of grounding violations (empty = valid).

    Checks required schema, verdict label and that every euro amount, percentage
    and year mentioned in prose exists in the deterministic facts.
    """
    issues: List[str] = []
    if not isinstance(report, dict):
        return ["Report is not a JSON object"]

    texts: List[str] = []

    def _check_text_field(key: str, min_len: int = 20) -> None:
        v = report.get(key)
        if not isinstance(v, str) or len(v.strip()) < min_len:
            issues.append(f"Section '{key}' is missing, empty or too short")
        else:
            texts.append(v)

    _check_text_field("executive_summary")
    _check_text_field("financial_commentary")
    _check_text_field("red_team_critique")

    for key, lo, hi in (("investment_thesis", 3, 5), ("diligence_checklist", 5, 8), ("valuation_discussion_points", 2, 6)):
        v = report.get(key)
        if not isinstance(v, list) or not all(isinstance(x, str) and x.strip() for x in v):
            issues.append(f"Section '{key}' must be a list of non-empty strings")
            continue
        if not (lo <= len(v) <= hi):
            issues.append(f"Section '{key}' must contain {lo}–{hi} items (got {len(v)})")
        texts.extend(x.strip() for x in v)

    allowed_labels = config.VERDICT_LABELS.get(lang, config.VERDICT_LABELS["nl"])
    if report.get("verdict_label") not in allowed_labels:
        issues.append("verdict_label is not one of the allowed labels for this language")

    if issues:
        return issues

    facts = _collect_facts_numbers(company, metrics, red_flags)
    combined = "\n".join(texts)

    for m in _EUR_RE.finditer(combined):
        raw = m.group(1)
        parts = raw.split()
        num = _parse_number_token(parts[0])
        if num is None:
            continue
        mult = 1
        if len(parts) > 1:
            mult = _MULT.get(parts[1].lower(), 1)
        value = num * mult
        if not _euro_grounded(value, facts["euros"]):
            issues.append(f"Ungrounded euro amount: {m.group(0).strip()}")
    for m in _PCT_RE.finditer(combined):
        num = _parse_number_token(m.group(1))
        if num is None:
            continue
        if not _pct_grounded(num, facts["pcts"]):
            issues.append(f"Ungrounded percentage: {m.group(0).strip()}")
    for m in _YEAR_RE.finditer(combined):
        yr = int(m.group(1))
        if yr not in facts["years"]:
            issues.append(f"Ungrounded year: {yr}")
    return issues


def localize_score(score: Dict[str, Any], lang: str = "nl") -> Dict[str, Any]:
    key = "nl" if lang == "nl" else "en"
    out = {"total": score["total"], "band": score["band"], "breakdown": []}
    for block in score.get("breakdown") or []:
        out["breakdown"].append({
            "key": block["key"],
            "label": block["label"][key],
            "max": block["max"],
            "points": block["points"],
            "items": [
                {"key": it["key"], "label": it["label"][key], "max": it["max"], "points": it["points"], "note": it["note"][key]}
                for it in block.get("items") or []
            ],
        })
    return out
