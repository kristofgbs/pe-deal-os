"""Transactional email for Praes.

Providers: mock (default — previews are written to audit_logs as "Draft only — not sent"),
resend (HTTPS API) and smtp (TLS). In mock mode nothing is ever claimed to be sent.
"""

from __future__ import annotations

import html as _html
import os
import smtplib
from email.message import EmailMessage
from typing import Any, Dict, List, Optional

import config
import db


class EmailError(RuntimeError):
    """Sending failed at the provider. Never reported as sent."""


class EmailConfigError(EmailError):
    """Provider is selected but not configured (missing key / host)."""


def _esc(value: Any) -> str:
    return _html.escape(str(value if value is not None else ""))


def _legal_footer(lang: str) -> str:
    legal = config.legal_info()
    bits = [b for b in (legal.get("company_legal_name"), legal.get("company_address"), legal.get("company_vat")) if b]
    support = legal.get("support_email")
    line = " · ".join(bits)
    if support:
        line += (" · " if line else "") + f"{'Vragen?' if lang == 'nl' else 'Questions?'} {support}"
    return line


def _layout(lang: str, eyebrow: str, title: str, body_html: str) -> str:
    foot = _legal_footer(lang)
    disc = (
        "Dit bericht is een analytische briefing op basis van openbare Belgische bronnen en geen beleggingsadvies."
        if lang == "nl"
        else "This message is an analytical briefing based on public Belgian sources and is not investment advice."
    )
    sans = "'Helvetica Neue',Helvetica,Arial,sans-serif"
    return f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0;padding:0;background:#f2efe8;font-family:{sans};color:#131517;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f2efe8;padding:32px 12px;"><tr><td align="center">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="max-width:600px;width:100%;background:#f7f5ef;border:1px solid #d9d4c8;">
  <tr><td style="background:#0c0e10;padding:24px 32px;">
    <table role="presentation" cellpadding="0" cellspacing="0" style="border-collapse:collapse;"><tr>
      <td width="34" height="34" bgcolor="#f4efe4" align="center" valign="middle" style="width:34px;height:34px;background:#f4efe4;color:#0c0e10;font-family:{sans};font-size:19px;font-weight:700;line-height:34px;text-align:center;">P</td>
      <td style="padding-left:12px;vertical-align:middle;"><div style="font-family:{sans};font-size:22px;font-weight:700;letter-spacing:-0.035em;line-height:1;color:#f4efe4;">Praes</div></td>
    </tr></table>
    <div style="font-size:9.5px;font-weight:600;letter-spacing:.18em;text-transform:uppercase;color:rgba(244,239,228,.55);margin-top:14px;">{_esc(eyebrow)}</div>
  </td></tr>
  <tr><td style="padding:34px 32px 16px;">
    <h1 style="margin:0 0 18px;font-family:{sans};font-weight:700;font-size:22px;line-height:1.15;letter-spacing:-0.03em;color:#0c0e10;">{_esc(title)}</h1>
    {body_html}
  </td></tr>
  <tr><td style="padding:20px 32px 28px;">
    <div style="border-top:1px solid #d9d4c8;padding-top:16px;font-size:11px;line-height:1.65;color:#5f5b53;">
      <div>{_esc(disc)}</div>
      <div style="margin-top:6px;">{_esc(foot)}</div>
    </div>
  </td></tr>
</table>
</td></tr></table></body></html>"""


def _p(text: str) -> str:
    return f'<p style="margin:0 0 15px;font-size:14px;line-height:1.66;color:#3d3d3a;">{text}</p>'


def _btn(url: str, label: str) -> str:
    return (
        f'<p style="margin:24px 0 22px;"><a href="{_esc(url)}" '
        f'style="display:inline-block;background:#0c0e10;color:#f4efe4;text-decoration:none;font-family:\'Helvetica Neue\',Helvetica,Arial,sans-serif;font-size:12px;font-weight:600;'
        f'letter-spacing:.08em;text-transform:uppercase;padding:14px 24px;">{_esc(label)}</a></p>'
    )


def _ul(items: List[str]) -> str:
    rows = "".join(f'<li style="margin:0 0 7px;padding-left:2px;">{_esc(x)}</li>' for x in items)
    return f'<ul style="margin:0 0 15px;padding-left:20px;font-size:14px;line-height:1.6;color:#3d3d3a;">{rows}</ul>'


# --------------------------------------------------------------------------- #
# sending
# --------------------------------------------------------------------------- #
def send_email(to: str, subject: str, html: str, text: str, kind: str = "general") -> Dict[str, Any]:
    """Send or draft an email. Returns {"status": "sent"|"draft_only", "mock": bool}."""
    to = (to or "").strip()
    if not to:
        raise EmailError("No recipient address.")

    provider = config.email_provider()
    # Mock mode: never send, log a clearly labelled draft.
    if provider == "mock" or config.mock_mode():
        db.audit_log(
            actor="mailer",
            action="email_draft_only",
            sensitivity="public",
            details={
                "to": to,
                "subject": subject[:200],
                "kind": kind,
                "provider": "mock",
                "mock_mode": config.mock_mode(),
                "note": "Draft only — not sent (mock mode).",
                "text_preview": text[:600],
            },
        )
        return {"status": "draft_only", "mock": True}

    if provider == "resend":
        key = config.env("RESEND_API_KEY", "").strip()
        if not key:
            raise EmailConfigError("EMAIL_PROVIDER=resend requires RESEND_API_KEY.")
        try:
            import httpx
        except ImportError as exc:  # pragma: no cover
            raise EmailConfigError("The 'httpx' package is required for EMAIL_PROVIDER=resend.") from exc
        try:
            resp = httpx.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json={"from": config.email_from(), "to": [to], "subject": subject, "html": html, "text": text},
                timeout=20,
            )
        except Exception as exc:
            raise EmailError(f"Resend request failed: {exc}") from exc
        if resp.status_code not in (200, 201):
            raise EmailError(f"Resend returned HTTP {resp.status_code}: {resp.text[:200]}")
        db.audit_log(actor="mailer", action="email_sent", sensitivity="public", details={"to": to, "subject": subject[:200], "kind": kind, "provider": "resend"})
        return {"status": "sent", "mock": False}

    if provider == "smtp":
        host = config.env("SMTP_HOST", "").strip()
        if not host:
            raise EmailConfigError("EMAIL_PROVIDER=smtp requires SMTP_HOST (and SMTP_PORT/SMTP_USER/SMTP_PASS).")
        port = config.int_env("SMTP_PORT", 587)
        user = config.env("SMTP_USER", "").strip()
        password = config.env("SMTP_PASS", "")
        msg = EmailMessage()
        msg["From"] = config.email_from()
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(text)
        msg.add_alternative(html, subtype="html")
        try:
            with smtplib.SMTP(host, port, timeout=25) as server:
                server.starttls()
                if user:
                    server.login(user, password)
                server.send_message(msg)
        except Exception as exc:
            raise EmailError(f"SMTP send failed: {exc}") from exc
        db.audit_log(actor="mailer", action="email_sent", sensitivity="public", details={"to": to, "subject": subject[:200], "kind": kind, "provider": "smtp"})
        return {"status": "sent", "mock": False}

    raise EmailConfigError(f"Unknown EMAIL_PROVIDER '{provider}'.")


# --------------------------------------------------------------------------- #
# templates
# --------------------------------------------------------------------------- #
def report_ready_email(order: Dict[str, Any], report_url: str) -> Dict[str, str]:
    lang = "en" if order.get("lang") == "en" else "nl"
    company = order.get("company_name") or order.get("enterprise_number")
    if lang == "nl":
        subject = f"Je IC-rapport over {company} staat klaar"
        html = _layout(lang, "Eenmalig IC-rapport · €29", f"Je rapport over {company} staat klaar",
            _p(f"De betaling is ontvangen. Het volledige IC-rapport over <b>{_esc(company)}</b> (KBO {_esc(order.get('formatted_number') or '')}) is gegenereerd en staat klaar.")
            + _p("Wat je krijgt: de gegronde IC one-pager, het weerwoord van de red team, de deterministische financiële scorekaart, de diligence-checklist en de downloads (PDF + Excel).")
            + _btn(report_url, "Open het rapport")
            + _p(f'<span style="color:#5f5b53;font-size:13px;">Deze privélink is alleen voor jou: <br/>{_esc(report_url)}</span>'))
        text = f"Je IC-rapport over {company} staat klaar: {report_url}\nGeen beleggingsadvies. {_legal_footer(lang)}"
    else:
        subject = f"Your IC report on {company} is ready"
        html = _layout(lang, "One-off IC report · €29", f"Your report on {company} is ready",
            _p(f"Payment received. The full IC report on <b>{_esc(company)}</b> (KBO {_esc(order.get('formatted_number') or '')}) has been generated and is ready.")
            + _p("Included: the grounded IC one-pager, the red-team critique, the deterministic financial scorecard, the diligence checklist and downloads (PDF + Excel).")
            + _btn(report_url, "Open the report")
            + _p(f'<span style="color:#5f5b53;font-size:13px;">This private link is for you only:<br/>{_esc(report_url)}</span>'))
        text = f"Your IC report on {company} is ready: {report_url}\nNot investment advice. {_legal_footer(lang)}"
    return {"subject": subject, "html": html, "text": text}


def radar_digest_email(sub: Dict[str, Any], matches: List[Dict[str, Any]], export_url: str, meta: Dict[str, Any]) -> Dict[str, str]:
    lang = "en" if sub.get("lang") == "en" else "nl"
    company = sub.get("company_name") or ""
    n = len(matches)
    if lang == "nl":
        subject = f"Wekelijkse Sector Screening: {n} nieuwe match{'es' if n == 1 else ''}" + (f" — {company}" if company else "")
        lines = [
            f"{m.get('name')} — score {m.get('score')}/100 ({m.get('latest_year') or 'N/A'}), {m.get('red_flag_count', 0)} rode vlag{'gen' if m.get('red_flag_count', 0) != 1 else ''}"
            for m in matches[:8]
        ]
        body = (
            _p(f"Deze week vonden we <b>{n}</b> nieuw{'e' if n != 1 else ''} bedr{'ijven' if n != 1 else 'ijf'} die aan je criteria voldoen en die je eerder nog niet ontving.")
            + (_ul(lines) if lines else _p("Geen nieuwe matches deze week. Zodra er een bedrijf bijkomt dat aan je filters voldoet, staat het in de volgende editie."))
            + _p("De volledige rangschikking (tot 25 bedrijven, met cijfers en vlaggen) staat in het Excel-bestand.")
            + _btn(export_url, "Download de Excel")
            + _p('<span style="color:#5f5b53;font-size:13px;">Je kan je abonnement maandelijks opzeggen via de facturatieportaal-link in je Stripe-receipt of door op deze mail te antwoorden.</span>')
        )
        text = f"Wekelijkse Sector Screening: {n} nieuwe matches.\nExcel: {export_url}\n{_legal_footer(lang)}"
    else:
        subject = f"Weekly Sector Screening: {n} new match{'es' if n != 1 else ''}" + (f" — {company}" if company else "")
        lines = [
            f"{m.get('name')} — score {m.get('score')}/100 ({m.get('latest_year') or 'N/A'}), {m.get('red_flag_count', 0)} red flag{'s' if m.get('red_flag_count', 0) != 1 else ''}"
            for m in matches[:8]
        ]
        body = (
            _p(f"This week we found <b>{n}</b> new compan{'ies' if n != 1 else 'y'} matching your criteria that you have not received before.")
            + (_ul(lines) if lines else _p("No new matches this week. As soon as a company matches your filters, it will be in the next edition."))
            + _p("The full ranking (up to 25 companies, with figures and flags) is in the Excel file.")
            + _btn(export_url, "Download the Excel")
            + _p('<span style="color:#5f5b53;font-size:13px;">Cancel monthly via the billing portal link in your Stripe receipt or by replying to this email.</span>')
        )
        text = f"Weekly Sector Screening: {n} new matches.\nExcel: {export_url}\n{_legal_footer(lang)}"
    html = _layout(lang, "Wekelijkse Sector Screening · €49/mnd" if lang == "nl" else "Weekly Sector Screening · €49/mo", subject, body)
    return {"subject": subject, "html": html, "text": text}


def radar_welcome_email(sub: Dict[str, Any]) -> Dict[str, str]:
    lang = "en" if sub.get("lang") == "en" else "nl"
    if lang == "nl":
        subject = "Je Wekelijkse Sector Screening is actief"
        body = (
            _p("Je abonnement is actief. Vanaf nu screenen we elke week de Belgische KBO/NBB-data op jouw criteria en ontvang je een overzicht met nieuwe matches en een Excel-bestand.")
            + _p("Je eerste editie volgt binnen enkele minuten. Je ontvangt elk bedrijf maximaal één keer.")
        )
    else:
        subject = "Your Weekly Sector Screening is active"
        body = (
            _p("Your subscription is active. Every week we screen Belgian KBO/NBB data against your criteria and send you a digest with new matches and an Excel file.")
            + _p("Your first edition follows within minutes. Each company is sent to you at most once.")
        )
    html = _layout(lang, "Wekelijkse Sector Screening · €49/mnd" if lang == "nl" else "Weekly Sector Screening · €49/mo", subject, body)
    text = f"{subject}\n{_legal_footer(lang)}"
    return {"subject": subject, "html": html, "text": text}


def custom_inquiry_emails(inq: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Return [{to, subject, html, text, kind}] for owner + inquirer confirmation."""
    lang = "en" if inq.get("lang") == "en" else "nl"
    owner = config.owner_notify_email()
    out: List[Dict[str, Any]] = []
    if owner:
        if lang == "nl":
            subject = f"Nieuwe maatwerk-aanvraag ({inq.get('firm') or inq.get('name')})"
            body = (
                _p("Er is een nieuwe aanvraag voor Maatwerk Screening (€299/mnd) binnengekomen.")
                + _ul([
                    f"Naam: {inq.get('name')}",
                    f"Firma: {inq.get('firm') or '—'}",
                    f"E-mail: {inq.get('email')}",
                    f"Criteria: {inq.get('criteria_text')}",
                ])
                + _p("Neem binnen 24 uur contact op voor een kennismaking.")
            )
        else:
            subject = f"New custom screening inquiry ({inq.get('firm') or inq.get('name')})"
            body = (
                _p("A new Custom Screening inquiry (€299/mo) has arrived.")
                + _ul([
                    f"Name: {inq.get('name')}",
                    f"Firm: {inq.get('firm') or '—'}",
                    f"Email: {inq.get('email')}",
                    f"Criteria: {inq.get('criteria_text')}",
                ])
                + _p("Follow up within 24 hours to schedule an intake.")
            )
        out.append({"to": owner, "subject": subject, "html": _layout(lang, "Maatwerk Screening · €299/mnd", subject, body), "text": subject + "\n" + str(inq.get("criteria_text")), "kind": "owner_custom_inquiry"})
    if lang == "nl":
        subject = "We hebben je aanvraag voor Maatwerk Screening ontvangen"
        body = _p(f"Beste {_esc(inq.get('name'))}, bedankt voor je aanvraag. We nemen binnen één werkdag contact op om je criteria, outreach-draft en wekelijkse review af te stemmen.")
    else:
        subject = "We received your Custom Screening inquiry"
        body = _p(f"Dear {_esc(inq.get('name'))}, thank you for your inquiry. We will contact you within one business day to align on your criteria, outreach drafts and weekly review.")
    out.append({"to": inq.get("email"), "subject": subject, "html": _layout(lang, "Maatwerk Screening · €299/mnd" if lang == "nl" else "Custom Screening · €299/mo", subject, body), "text": subject, "kind": "custom_inquiry_confirmation"})
    return out


def owner_alert_email(subject: str, lines: List[str], lang: str = "nl") -> Optional[Dict[str, str]]:
    owner = config.owner_notify_email()
    if not owner:
        return None
    body = _ul(lines)
    return {"to": owner, "subject": subject, "html": _layout(lang, "Interne melding", subject, body), "text": subject + "\n" + "\n".join(lines), "kind": "owner_alert"}


def billing_portal_email(to: str, url: str, lang: str = "nl") -> Dict[str, str]:
    if lang == "nl":
        subject = "Je facturatieportaal voor de Wekelijkse Sector Screening"
        body = _p("Via onderstaande beveiligde link kan je je abonnement beheren, facturen downloaden of opzeggen.") + _btn(url, "Open facturatieportaal")
    else:
        subject = "Your billing portal for the Weekly Sector Screening"
        body = _p("Use the secure link below to manage your subscription, download invoices or cancel.") + _btn(url, "Open billing portal")
    return {"to": to, "subject": subject, "html": _layout(lang, "Facturatie" if lang == "nl" else "Billing", subject, body), "text": f"{subject}: {url}", "kind": "billing_portal"}


def billing_portal_request_email(to: str, lang: str = "nl") -> Dict[str, str]:
    """Generic response when no subscription matches — no enumeration of customers."""
    if lang == "nl":
        subject = "Aanvraag facturatieportaal ontvangen"
        body = _p("Als dit e-mailadres aan een actief abonnement gekoppeld is, ontvang je binnen enkele minuten een beveiligde link om je abonnement te beheren.")
    else:
        subject = "Billing portal request received"
        body = _p("If this email address is linked to an active subscription, you will receive a secure link to manage it within a few minutes.")
    return {"to": to, "subject": subject, "html": _layout(lang, "Facturatie" if lang == "nl" else "Billing", subject, body), "text": subject, "kind": "billing_portal_generic"}
