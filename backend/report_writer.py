"""Deterministic, source-grounded copy for public acquisition dossiers."""

from __future__ import annotations

from typing import Any, Dict, List

import config
import scoring
from db import audit_log


def _verdict_label(score_total: int, red_flags: List[Dict[str, Any]], lang: str) -> str:
    labels = config.VERDICT_LABELS.get(lang, config.VERDICT_LABELS["nl"])
    has_high = any(f.get("severity") == "high" for f in red_flags)
    if has_high:
        return labels[2]
    if score_total >= 65:
        return labels[0]
    return labels[1]


def _mock_public_report(
    company: Dict[str, Any],
    metrics: Dict[str, Any],
    red_flags: List[Dict[str, Any]],
    lang: str,
) -> Dict[str, Any]:
    """Deterministic prose built ONLY from numbers computed in scoring.py."""
    nl = lang == "nl"
    latest = metrics.get("latest") or {}
    year = latest.get("year")
    name = company.get("name") or ""
    score = scoring.acquisition_score(company, metrics, red_flags)
    labels = config.VERDICT_LABELS.get(lang, config.VERDICT_LABELS["nl"])

    turnover = latest.get("turnover_eur")
    net = latest.get("net_income_eur")
    equity = latest.get("equity_eur")
    margin = latest.get("net_margin_pct")
    solv = latest.get("solvency_pct")
    ebitda = latest.get("ebitda_proxy_eur")
    age = company.get("years_active")
    flags_local = scoring.localize_red_flags(red_flags, lang)
    flag_titles = [f["title"] for f in flags_local]

    def eur(v):
        return scoring.fmt_eur(v, lang)

    def pct(v):
        return scoring.fmt_pct(v, lang)

    # --- executive summary ---
    if nl:
        if turnover is not None and net is not None:
            s1 = (f"{name} realiseerde in boekjaar {year} een omzet van {eur(turnover)} en een nettoresultaat "
                  f"van {eur(net)}" + (f" (nettomarge {pct(margin)})." if margin is not None else "."))
        elif net is not None:
            s1 = (f"{name} heeft voor boekjaar {year} geen omzet bekendgemaakt (verkort of microschema); "
                  f"het nettoresultaat bedroeg {eur(net)}.")
        else:
            s1 = f"Voor {name} zijn voor boekjaar {year} geen bruikbare resultaatscijfers beschikbaar."
        if equity is not None:
            s2 = ("Het eigen vermogen bedraagt " + eur(equity)
                  + (f" ({pct(solv)} solvabiliteit)." if solv is not None else "."))
        else:
            s2 = "Het eigen vermogen is niet bekendgemaakt."
        if flag_titles:
            s3 = ("De belangrijkste aandachtspunten zijn: " + "; ".join(flag_titles).lower() + ".")
        else:
            s3 = "De jaarrekening vertoont geen materiële rode vlaggen volgens de deterministische checklist."
        summary = " ".join([s1, s2, s3])
    else:
        if turnover is not None and net is not None:
            s1 = (f"{name} reported turnover of {eur(turnover)} for FY {year} and a net result of {eur(net)}"
                  + (f" (net margin {pct(margin)})." if margin is not None else "."))
        elif net is not None:
            s1 = (f"{name} did not disclose turnover for FY {year} (abbreviated/micro schema); "
                  f"the net result was {eur(net)}.")
        else:
            s1 = f"No usable result figures are available for {name} for FY {year}."
        if equity is not None:
            s2 = ("Equity stands at " + eur(equity)
                  + (f" ({pct(solv)} solvency)." if solv is not None else "."))
        else:
            s2 = "Equity was not disclosed."
        if flag_titles:
            s3 = "Key points of attention: " + "; ".join(flag_titles).lower() + "."
        else:
            s3 = "The annual accounts show no material red flags under the deterministic checklist."
        summary = " ".join([s1, s2, s3])

    # --- investment thesis (3-5 grounded bullets) ---
    thesis: List[str] = []
    if net is not None and net > 0:
        thesis.append(
            f"Winstgevend in boekjaar {year} met een nettoresultaat van {eur(net)}."
            if nl else f"Profitable in FY {year} with a net result of {eur(net)}."
        )
    elif net is not None:
        thesis.append(
            f"Het nettoresultaat van {eur(net)} in boekjaar {year} maakt een herstelplan de eerste toets."
            if nl else f"The net result of {eur(net)} in FY {year} makes a recovery plan the first test."
        )
    if equity is not None and equity > 0:
        thesis.append(
            (f"Eigen vermogen van {eur(equity)}" + (f" ({pct(solv)} solvabiliteit)" if solv is not None else "") + " geeft een buffer.")
            if nl else (f"Equity of {eur(equity)}" + (f" ({pct(solv)} solvency)" if solv is not None else "") + " provides a buffer.")
        )
    elif equity is not None:
        thesis.append(
            f"Het eigen vermogen is negatief ({eur(equity)}); herkapitalisatie is een voorwaarde."
            if nl else f"Equity is negative ({eur(equity)}); recapitalisation is a precondition."
        )
    if turnover is not None:
        thesis.append(
            f"Omzetbasis van {eur(turnover)} in boekjaar {year} als vertrekpunt voor verdere analyse."
            if nl else f"Turnover base of {eur(turnover)} in FY {year} as a starting point for further analysis."
        )
    if age is not None:
        thesis.append(
            f"Onderneming is {age} jaar actief."
            if nl else f"Company has been active for {age} years."
        )
    if ebitda is not None and ebitda > 0:
        thesis.append(
            f"EBITDA-proxy (bedrijfsresultaat + afschrijvingen) van {eur(ebitda)} in boekjaar {year}."
            if nl else f"EBITDA proxy (operating profit + depreciation) of {eur(ebitda)} in FY {year}."
        )
    while len(thesis) < 3:
        thesis.append(
            "Vraag de volledige jaarrekening op om de ontbrekende cijfers te beoordelen."
            if nl else "Request the full annual accounts to assess the missing figures."
        )
    thesis = thesis[:4]

    # --- financial commentary ---
    parts: List[str] = []
    growth = latest.get("net_income_growth_yoy_pct")
    to_growth = latest.get("turnover_growth_yoy_pct")
    if nl:
        if turnover is not None:
            base = f"De omzet bedroeg {eur(turnover)} in boekjaar {year}"
            if to_growth is not None:
                base += f", een evolutie van {pct(to_growth)} tegenover het voorgaande jaar"
            parts.append(base + ".")
        if net is not None:
            base = f"Het nettoresultaat kwam op {eur(net)}"
            if growth is not None:
                base += f" ({pct(growth)} jaar-op-jaar)"
            parts.append(base + ".")
        cr = latest.get("current_ratio")
        if cr is not None:
            parts.append(f"De current ratio bedraagt {str(cr).replace('.', ',')}, wat wijst op "
                         + ("voldoende" if cr >= 1.2 else ("nipte" if cr >= 1.0 else "krappe")) + " liquiditeit.")
        if latest.get("net_debt_proxy_eur") is not None:
            nd = latest.get("net_debt_proxy_eur")
            parts.append(f"De netto schuldpositie (proxy) bedraagt {eur(nd)}.")
        if len(parts) < 2:
            parts.append("Niet alle kerncijfers zijn bekendgemaakt; de analyse is beperkt tot de neergelegde rubrieken.")
    else:
        if turnover is not None:
            base = f"Turnover was {eur(turnover)} in FY {year}"
            if to_growth is not None:
                base += f", a change of {pct(to_growth)} versus the prior year"
            parts.append(base + ".")
        if net is not None:
            base = f"Net profit came in at {eur(net)}"
            if growth is not None:
                base += f" ({pct(growth)} year on year)"
            parts.append(base + ".")
        cr = latest.get("current_ratio")
        if cr is not None:
            parts.append(f"The current ratio is {cr}, indicating "
                         + ("adequate" if cr >= 1.2 else ("tight" if cr >= 1.0 else "strained")) + " liquidity.")
        if latest.get("net_debt_proxy_eur") is not None:
            nd = latest.get("net_debt_proxy_eur")
            parts.append(f"The net debt position (proxy) is {eur(nd)}.")
        if len(parts) < 2:
            parts.append("Not all key figures were disclosed; the analysis is limited to the filed rubrics.")
    financial_commentary = " ".join(parts)

    # --- red-team critique ---
    if nl:
        if flags_local:
            evidence = " ".join(f"{f['title']}: {f['evidence']}" for f in flags_local[:2])
            red = ("De optimistische lezing hierboven houdt onvoldoende rekening met de vastgestelde signalen. "
                   + evidence +
                   " Bovendien zijn de cijfers historisch, niet gecontroleerd door de koper en zonder zicht op klantenconcentratie,"
                   " huurverplichtingen of afhankelijkheid van de zaakvoerder. Toets deze punten vóór waardering.")
        else:
            red = ("Er zijn geen materiële rode vlaggen in de neergelegde cijfers, maar dat is geen vrijbrief: "
                   "de jaarrekening geeft geen zicht op klantenconcentratie, terugkerende omzet, huurverplichtingen of "
                   "afhankelijkheid van de zaakvoerder. De cijfers zijn historisch en niet gecontroleerd door de koper.")
    else:
        if flags_local:
            evidence = " ".join(f"{f['title']}: {f['evidence']}" for f in flags_local[:2])
            red = ("The optimistic reading above does not sufficiently weigh the detected signals. "
                   + evidence +
                   " In addition, the figures are historical, not audited for the buyer, and give no view on customer concentration,"
                   " lease obligations or owner-manager dependence. Test these points before valuation.")
        else:
            red = ("There are no material red flags in the filed figures, but that is no free pass: "
                   "the accounts give no view on customer concentration, recurring revenue, lease obligations or "
                   "owner-manager dependence. The figures are historical and not audited for the buyer.")
    red_team_critique = red

    # --- diligence checklist (5-8) ---
    checklist = scoring.generate_diligence_questions(red_flags, lang)
    extra = [
        "Vraag de volledige jaarrekening en de grootste klantencontracten op." if nl else "Request the full annual accounts and the largest customer contracts.",
        "Bevestig de nettoschuldpositie per laatste maand met bankuittreksels." if nl else "Confirm the net debt position as of the latest month with bank statements.",
        "Onderzoek de aandeelhoudersstructuur en lopende geschillen." if nl else "Review the shareholder structure and any pending disputes.",
    ]
    for x in extra:
        if len(checklist) >= 8:
            break
        if x not in checklist:
            checklist.append(x)
    checklist = checklist[:8]
    while len(checklist) < 5:
        checklist.append(extra[-1])
        if len(checklist) >= 5:
            break
    # keep order unique
    checklist = list(dict.fromkeys(checklist))[:8]

    # --- valuation discussion points (qualitative, grounded) ---
    valuation: List[str] = []
    if nl:
        valuation.append("Waardebepaling steunt op de kwaliteit en herhaalbaarheid van de winst; vraag naar het aandeel recurrente omzet.")
        if ebitda is not None:
            valuation.append(f"De beschikbare EBITDA-proxy van {eur(ebitda)} in boekjaar {year} is een startpunt, geen genormaliseerde winst; eenmalige posten moeten blijken uit de volledige stukken.")
        else:
            valuation.append("Een EBITDA-proxy is niet berekenbaar uit de gepubliceerde rubrieken; vertrek van de genormaliseerde winst na due diligence.")
        valuation.append("Werkkapitaal, onderhoudsinvesteringen en klantconcentratie wegen zwaarder door dan de taille alleen; kwantificeer ze vóór een bod.")
        if latest.get("net_debt_proxy_eur") is not None:
            valuation.append(f"Houd bij de ondernemingswaarde rekening met de netto schuldpositie (proxy) van {eur(latest.get('net_debt_proxy_eur'))} per einde boekjaar {year}.")
    else:
        valuation.append("Valuation relies on the quality and repeatability of earnings; ask for the share of recurring revenue.")
        if ebitda is not None:
            valuation.append(f"The available EBITDA proxy of {eur(ebitda)} in FY {year} is a starting point, not normalised earnings; one-off items must be evidenced in the full filings.")
        else:
            valuation.append("An EBITDA proxy cannot be computed from the published rubrics; start from normalised earnings after due diligence.")
        valuation.append("Working capital, maintenance capex and customer concentration matter more than size alone; quantify them before an offer.")
        if latest.get("net_debt_proxy_eur") is not None:
            valuation.append(f"When deriving enterprise value, account for the net debt position (proxy) of {eur(latest.get('net_debt_proxy_eur'))} at FY {year} year-end.")
    valuation = valuation[:5]

    verdict = _verdict_label(score["total"], red_flags, lang)
    if verdict not in labels:
        verdict = labels[1]

    return {
        "executive_summary": summary,
        "investment_thesis": thesis,
        "financial_commentary": financial_commentary,
        "red_team_critique": red_team_critique,
        "diligence_checklist": checklist,
        "valuation_discussion_points": valuation,
        "verdict_label": verdict,
    }


def generate_public_ic_report(
    company: Dict[str, Any],
    metrics: Dict[str, Any],
    red_flags: List[Dict[str, Any]],
    lang: str = "nl",
) -> Dict[str, Any]:
    """Write dossier text from computed facts only; never call a paid model."""
    lang = "en" if lang == "en" else "nl"
    report = _mock_public_report(company, metrics, red_flags, lang)
    issues = scoring.validate_report_grounding(report, company, metrics, red_flags, lang)
    if issues:
        audit_log(
            actor="public-report",
            action="public_report_rejected",
            sensitivity="public",
            details={"enterprise_number": company.get("enterprise_number"), "issues": issues[:10], "lang": lang},
        )
        raise RuntimeError("Dossier text failed grounding validation: " + "; ".join(issues[:5]))
    report.update({
        "_model_tier": "deterministic",
        "_model": "rules-only",
        "_mock_mode": False,
        "_policy_fallback": None,
        "_writer": "deterministic",
    })
    audit_log(
        actor="public-report",
        action="public_report_written",
        sensitivity="public",
        details={"enterprise_number": company.get("enterprise_number"), "writer": "deterministic", "lang": lang},
    )
    return report
