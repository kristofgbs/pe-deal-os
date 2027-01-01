"""Tests for the public Praes radar (review-hardened, real artefacts)."""

import datetime
import hashlib
import hmac
import json
import time

import pytest
from fastapi.testclient import TestClient

import agents
import billing
import config
import db
import kbo_adapter
import main
import orchestrator
import radar
import reports
import scoring
import seed

client = TestClient(main.app)


def _pin_scoring_date(monkeypatch):
    """Keep score assertions deterministic when the calendar year rolls over."""
    fixed = datetime.date(2026, 12, 31)
    orig_score = scoring.acquisition_score
    orig_flags = scoring.generate_red_flags

    def _score(company, metrics, red_flags, today=None):
        return orig_score(company, metrics, red_flags, today=fixed)

    def _flags(company, metrics, today=None):
        return orig_flags(company, metrics, today=fixed)

    monkeypatch.setattr(scoring, "acquisition_score", _score)
    monkeypatch.setattr(scoring, "generate_red_flags", _flags)

VANDERMEER = "0437123471"
LENAERTS = "0763982193"
ATELIER = "0455667396"
DEMO = kbo_adapter._mock_db() if False else None  # populated lazily via helper


def _mock(ent: str):
    return dict(kbo_adapter._mock_db()[ent])


def _sign(payload: bytes, secret: str, ts: int | None = None) -> str:
    timestamp = int(time.time()) if ts is None else ts
    signed = f"{timestamp}.".encode("utf-8") + payload
    sig = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={sig}"


# --------------------------------------------------------------------------- #
# 1. KBO normalisation & mod-97
# --------------------------------------------------------------------------- #
def test_enterprise_number_normalization_and_mod97():
    assert kbo_adapter.normalize_enterprise_number("0403.170.701") == "0403170701"
    assert kbo_adapter.normalize_enterprise_number("BE0403170701") == "0403170701"
    assert kbo_adapter.normalize_enterprise_number("be 0403 170 701") == "0403170701"
    assert kbo_adapter.normalize_enterprise_number("0403-170-701") == "0403170701"
    assert kbo_adapter.normalize_enterprise_number(" 0437.123.471 ") == "0437123471"
    assert kbo_adapter.format_enterprise_number("0403170701") == "0403.170.701"
    assert kbo_adapter.is_valid_enterprise_number("0403.170.701") is True

    for bad in ("0403.170.702", "0403170701X", "040317070", "04031707011", "", None, "abcdefghij"):
        with pytest.raises(kbo_adapter.KboValidationError):
            kbo_adapter.normalize_enterprise_number(bad)
        assert kbo_adapter.is_valid_enterprise_number(bad) is False
    # must start with 0 or 1
    with pytest.raises(kbo_adapter.KboValidationError):
        kbo_adapter.normalize_enterprise_number("2403170701")
    # every mock fixture number is a real mod-97-valid number
    for ent in kbo_adapter._mock_db():
        assert kbo_adapter.normalize_enterprise_number(ent) == ent


# --------------------------------------------------------------------------- #
# 2. 24h cache hit/miss, bypass, expiry and live error propagation
# --------------------------------------------------------------------------- #
def test_cache_hit_miss_bypass_and_expiry(monkeypatch):
    calls = {"n": 0}
    real = _mock(VANDERMEER)

    def fake_live(provider, ent):
        calls["n"] += 1
        return {**real, "data_source": provider, "fetched_at": "2026-12-26T00:00:00+00:00"}

    monkeypatch.setenv("MOCK_MODE", "false")
    monkeypatch.setenv("PUBLIC_DATA_MODE", "live")
    monkeypatch.setenv("KBO_PROVIDER", "api_bce")
    monkeypatch.setenv("CACHE_TTL_HOURS", "24")
    monkeypatch.setattr(kbo_adapter, "_fetch_live", fake_live)

    c1 = kbo_adapter.fetch_company(VANDERMEER)
    c2 = kbo_adapter.fetch_company(VANDERMEER)
    assert calls["n"] == 1, "second call must be served from the SQLite cache"
    assert c1["name"] == c2["name"] == real["name"]
    cached = db.get_cached_company(VANDERMEER, "api_bce")
    assert cached is not None and cached["normalized"]["name"] == real["name"]

    kbo_adapter.fetch_company(VANDERMEER, bypass_cache=True)
    assert calls["n"] == 2, "bypass_cache must hit the provider again"

    monkeypatch.setenv("CACHE_TTL_HOURS", "0")
    kbo_adapter.fetch_company(VANDERMEER, bypass_cache=True)  # refresh with 0h TTL
    kbo_adapter.fetch_company(VANDERMEER)
    assert calls["n"] == 4, "expired cache entries must be refetched"


def test_live_provider_failure_is_an_error_not_mock_data(monkeypatch):
    def boom(provider, ent):
        raise kbo_adapter.ProviderError("upstream provider returned 503")

    monkeypatch.setenv("MOCK_MODE", "false")
    monkeypatch.setenv("PUBLIC_DATA_MODE", "live")
    monkeypatch.setenv("KBO_PROVIDER", "api_bce")
    monkeypatch.setattr(kbo_adapter, "_fetch_live", boom)

    r = client.post("/api/public/preview", json={"enterprise_number": "0699.881.427"})
    assert r.status_code == 502
    detail = r.json()["detail"]
    assert "provider failed" in detail.lower() and "upstream" in detail

    logs = client.get("/api/audit-logs?limit=20").json()
    assert any(row["action"] == "public_data_error" and "public_api" == row["actor"] for row in logs)

    # KBO_PROVIDER=mock is never allowed to serve fixtures when MOCK_MODE=false
    monkeypatch.setenv("KBO_PROVIDER", "mock")
    r2 = client.post("/api/public/preview", json={"enterprise_number": "0699.881.427"})
    assert r2.status_code == 503
    body = r2.json()
    assert "not allowed" in body["detail"].lower()
    assert "Van Dijck" not in json.dumps(body)


# --------------------------------------------------------------------------- #
# 3. Deterministic metrics, score and red flags
# --------------------------------------------------------------------------- #
def test_deterministic_metrics_and_red_flags():
    v = scoring.compute_metrics(_mock(VANDERMEER))
    latest = v["latest"]
    assert [y["year"] for y in v["yearly"]] == [2025, 2024, 2023]
    assert latest["turnover_eur"] == 10_400_000
    assert latest["ebitda_proxy_eur"] == 1_508_000  # operating profit 1,392,000 + depreciation 116,000
    assert latest["ebitda_is_proxy"] is True
    assert latest["net_margin_pct"] == 9.2  # 962,000 / 10,400,000
    assert latest["solvency_pct"] == 58.7  # 3,520,000 / 6,000,000
    assert latest["current_ratio"] == 2.3  # 4,250,000 / 1,850,000
    assert latest["net_debt_proxy_eur"] == 1_340_000  # 1,850,000 + 630,000 - 1,140,000
    assert latest["net_income_growth_yoy_pct"] == 14.3
    assert latest["equity_growth_yoy_pct"] == 15.4

    flags_v = scoring.generate_red_flags(_mock(VANDERMEER), v)
    assert [f["code"] for f in flags_v] == ["governance_turnover"]
    assert "2 bestuurs" in flags_v[0]["evidence_nl"]

    # negative equity + two consecutive loss years + liquidity crunch
    a = _mock(ATELIER)
    m_a = scoring.compute_metrics(a)
    f_a = scoring.generate_red_flags(a, m_a)
    codes = {f["code"]: f for f in f_a}
    assert codes["negative_equity"]["severity"] == "high"
    assert "-€420.000" in codes["negative_equity"]["evidence_nl"]
    assert codes["negative_net_income_streak"]["severity"] == "high"
    assert codes["liquidity_crunch"]["severity"] == "medium"
    assert f_a[0]["code"] in ("negative_equity", "negative_net_income_streak")  # high flags first
    score_a = scoring.acquisition_score(a, m_a, f_a)
    assert score_a["band"] == "weak" and score_a["total"] < 45
    assert sum(b["points"] for b in score_a["breakdown"]) == score_a["total"]
    assert sum(b["max"] for b in score_a["breakdown"]) == 100

    # abbreviated / micro schema: None (not 0) for turnover, margins N/A, explicit low flag
    ln = _mock(LENAERTS)
    m_l = scoring.compute_metrics(ln)
    assert m_l["latest"]["turnover_eur"] is None
    assert m_l["latest"]["net_margin_pct"] is None
    assert m_l["latest"]["gross_margin_pct"] is None
    assert m_l["latest"]["ebitda_proxy_eur"] is None
    assert m_l["latest"]["net_income_eur"] == 171_000
    f_l = scoring.generate_red_flags(ln, m_l)
    by_code = {f["code"]: f for f in f_l}
    assert by_code["abbreviated_schema"]["severity"] == "low"
    assert by_code["late_filing"]["severity"] == "medium"
    assert [f["severity"] for f in f_l] == ["medium", "low"]  # sorted
    q = scoring.generate_diligence_questions(f_l, "nl")
    assert 3 <= len(q) <= 5
    assert any("volledige" in x.lower() for x in q)
    # score notes remain explicitly N/A (never zero-filled facts)
    score_l = scoring.localize_score(scoring.acquisition_score(ln, m_l, f_l), "en")
    notes = json.dumps(score_l)
    assert "N/A" in notes


# --------------------------------------------------------------------------- #
# 4. Grounding validation (no fake fallback in live mode)
# --------------------------------------------------------------------------- #
def test_grounding_validation_rejects_malformed_and_invented_numbers(monkeypatch):
    company = _mock(VANDERMEER)
    metrics = scoring.compute_metrics(company)
    flags = scoring.generate_red_flags(company, metrics)
    good = agents._mock_public_report(company, metrics, flags, "nl")

    calls = {"n": 0}

    def fake_route(**kwargs):
        calls["n"] += 1
        return {"answer": "I am sorry, I cannot output JSON", "tier": "cheap", "model": "test", "mock_mode": False, "policy_fallback": False}

    monkeypatch.setattr(agents, "route_llm", fake_route)
    with pytest.raises(RuntimeError) as exc:
        agents.generate_public_ic_report(company, metrics, flags, "nl")
    assert "invalid JSON" in str(exc.value)
    assert calls["n"] == 2, "malformed output is retried once, then surfaced as an error"
    logs = client.get("/api/audit-logs?limit=20").json()
    assert any(row["action"] == "public_report_rejected" for row in logs)

    # invented euro amount is rejected by the grounding check
    invented = dict(good)
    invented["executive_summary"] = good["executive_summary"] + " De omzet bedraagt €99.999.999."
    calls["n"] = 0

    def fake_invented(**kwargs):
        calls["n"] += 1
        return {"answer": json.dumps(invented), "tier": "cheap", "model": "test", "mock_mode": False, "policy_fallback": False}

    monkeypatch.setattr(agents, "route_llm", fake_invented)
    with pytest.raises(RuntimeError) as exc2:
        agents.generate_public_ic_report(company, metrics, flags, "nl")
    assert "Ungrounded euro amount" in str(exc2.value) and "€99.999.999" in str(exc2.value)
    assert calls["n"] == 2

    # first answer invalid, retry grounded → accepted
    attempts = {"n": 0}

    def fake_retry(**kwargs):
        attempts["n"] += 1
        if attempts["n"] == 1:
            return {"answer": json.dumps({**good, "verdict_label": "Geen geldig label"}), "tier": "cheap", "model": "test", "mock_mode": False, "policy_fallback": False}
        return {"answer": json.dumps(good), "tier": "cheap", "model": "test", "mock_mode": False, "policy_fallback": False}

    monkeypatch.setattr(agents, "route_llm", fake_retry)
    rep = agents.generate_public_ic_report(company, metrics, flags, "nl")
    assert attempts["n"] == 2
    assert rep["verdict_label"] in config.VERDICT_LABELS["nl"]
    assert rep["_mock_mode"] is False
    assert len(rep["investment_thesis"]) >= 3 and len(rep["diligence_checklist"]) >= 5

    # deterministic mock prose passes the grounding validator in both languages
    for lang in ("nl", "en"):
        mock_rep = agents._mock_public_report(company, metrics, flags, lang)
        assert scoring.validate_report_grounding(mock_rep, company, metrics, flags, lang) == []
        assert mock_rep["verdict_label"] in config.VERDICT_LABELS[lang]


# --------------------------------------------------------------------------- #
# 5. Free preview: no leaks, validation, rate limit
# --------------------------------------------------------------------------- #
def test_free_preview_never_leaks_and_rate_limit(monkeypatch):
    monkeypatch.setenv("PREVIEW_RATE_LIMIT_PER_IP_PER_DAY", "3")
    monkeypatch.setenv("MOCK_MODE", "true")
    monkeypatch.setenv("PUBLIC_DATA_MODE", "mock")
    monkeypatch.setenv("KBO_PROVIDER", "mock")

    with TestClient(main.app) as c:
        # invalid number: 400; unknown valid number: 404
        bad = c.post("/api/public/preview", json={"enterprise_number": "0403.170.702"})
        assert bad.status_code == 400
        missing = c.post("/api/public/preview", json={"enterprise_number": "0403170701"})
        assert missing.status_code == 404

        r = c.post("/api/public/preview", json={"enterprise_number": "BE 0763.982.193", "lang": "nl"})
        assert r.status_code == 200, r.text
        assert r.headers.get("cache-control") == "no-store"
        body = r.json()
        assert body["company"]["name"] == "Lenaerts IT Partners"
        assert body["company"]["formatted_number"] == "0763.982.193"
        assert body["headline"]["year"] == 2025
        assert body["headline"]["turnover_eur"] is None  # abbreviated schema stays None
        assert body["headline"]["net_income_eur"] == 171_000
        assert body["score"]["band"] in scoring.SCORE_BANDS
        assert body["visible_red_flag"]["code"] == "late_filing"
        assert body["locked_red_flag_count"] == 1
        assert "ic_one_pager" in body["locked_sections"]
        assert body["mock_mode"] is True and body["data_source"] == "mock"

        blob = json.dumps(body)
        # the second flag, the IC memo and the red-team critique are NOT in the payload
        assert "abbreviated_schema" not in blob
        assert "investment_thesis" not in blob and "executive_summary" not in blob
        assert "red_team_critique" not in blob.replace('"red_team_critique"', "", 1) or blob.count("red_team_critique") == 1
        assert "diligence_checklist" not in blob.replace('"diligence_checklist"', "", 1)
        assert blob.count("breakdown") == 1  # only listed in locked_sections, no score items leaked
        assert '"items"' not in blob and '"points"' not in blob
        assert set(body["score"].keys()) == {"total", "band"}
        assert set(body["headline"].keys()) == {
            "year", "turnover_eur", "net_income_eur", "equity_eur", "net_margin_pct",
            "employees_fte", "filing_date", "filing_model",
        }

        # rate limit: 3/day configured; the 404 lookup and the preview above used slots 1-2 of 3
        ok = c.post("/api/public/preview", json={"enterprise_number": VANDERMEER})
        assert ok.status_code == 200, "the third preview of the day should pass"
        blocked = c.post("/api/public/preview", json={"enterprise_number": VANDERMEER})
        assert blocked.status_code == 429
        # invalid format is rejected with 400 even when the daily limit is exhausted
        assert c.post("/api/public/preview", json={"enterprise_number": "0403.170.702"}).status_code == 400

    logs = client.get("/api/audit-logs?limit=30").json()
    assert any(row["action"] == "preview_rate_limited" for row in logs)
    # raw IPs are never stored: only salted hashes + day key
    with db._lock, db._connect() as conn:
        rows = conn.execute("SELECT ip_hash, day_key, count FROM preview_rate_limits").fetchall()
    assert rows and all(len(r["ip_hash"]) == 32 for r in rows)
    assert all("testclient" not in r["ip_hash"] for r in rows)


def test_public_config_has_no_secrets(monkeypatch):
    monkeypatch.setenv("MOCK_MODE", "true")
    monkeypatch.setenv("PUBLIC_DATA_MODE", "mock")
    monkeypatch.setenv("KBO_PROVIDER", "mock")
    monkeypatch.setenv("PRO_KIT_URL", "https://example.be/pro-kit")
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_SHOULD_NOT_LEAK")
    monkeypatch.setenv("STRIPE_PRICE_ID_REPORT", "price_report_dummy")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_SHOULD_NOT_LEAK")
    r = client.get("/api/public/config")
    assert r.status_code == 200
    body = r.json()
    blob = json.dumps(body)
    assert "sk_test_SHOULD_NOT_LEAK" not in blob and "whsec_SHOULD_NOT_LEAK" not in blob
    assert "price_report_dummy" not in blob
    assert body["pricing"]["report_eur"] == 0
    assert body["pricing"]["radar_weekly_eur"] == 0
    assert body["pricing"]["radar_custom_eur"] == 0
    assert len(body["presets"]) == 6
    assert body["checkout_mode"] == "free"
    assert body["stripe_enabled"] is False
    assert body["pro_kit_url"] == "https://example.be/pro-kit"
    assert [s["enterprise_number"] for s in body["sample_companies"]][0] == VANDERMEER
    assert set(body["legal"].keys()) == {"company_legal_name", "company_vat", "company_address", "support_email"}


# --------------------------------------------------------------------------- #
# 6. Checkout rules: waiver, server price, mock-pay hard-blocked in live mode
# --------------------------------------------------------------------------- #
def test_checkout_report_validation_price_and_mock_pay_forbidden_in_live(monkeypatch):
    monkeypatch.setenv("MOCK_MODE", "true")
    monkeypatch.setenv("PUBLIC_DATA_MODE", "mock")
    monkeypatch.setenv("KBO_PROVIDER", "mock")
    monkeypatch.setenv("APP_ENV", "development")

    base_payload = {"enterprise_number": "0763.982.193", "email": "buyer@example.be", "lang": "nl"}

    # waiver missing/false → 400
    assert client.post("/api/public/checkout/report", json=base_payload).status_code == 400
    assert client.post("/api/public/checkout/report", json={**base_payload, "instant_delivery_waiver": False}).status_code == 400
    # invalid email / bad number → 400; unknown number → 404
    assert client.post("/api/public/checkout/report", json={**base_payload, "instant_delivery_waiver": True, "email": "nope"}).status_code == 400
    assert client.post("/api/public/checkout/report", json={**base_payload, "instant_delivery_waiver": True, "enterprise_number": "0403.170.702"}).status_code == 400
    assert client.post("/api/public/checkout/report", json={**base_payload, "instant_delivery_waiver": True, "enterprise_number": "0403170701"}).status_code == 404

    # client-sent price is ignored; everything is free so the server amount is 0
    r = client.post("/api/public/checkout/report", json={**base_payload, "instant_delivery_waiver": True, "amount_cents": 1, "price_eur": 0})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["mode"] == "mock" and body["checkout_url"] is None
    assert body["amount_cents"] == 0 and body["currency"] == "EUR"
    assert body["mock_pay_url"] == f"/api/public/mock-pay/{body['order_id']}"
    assert body["report_url"].startswith("/report/")
    order = db.get_report_order(body["order_id"])
    assert order["status"] == "pending_payment"
    assert order["amount_cents"] == 0
    assert order["instant_delivery_waiver"] == 1
    assert len(order["access_token"]) >= 32

    # MOCK_MODE=true but APP_ENV=production → mock pay is hard-blocked (403)
    monkeypatch.setenv("APP_ENV", "production")
    r_prod = client.post(body["mock_pay_url"])
    assert r_prod.status_code == 403
    monkeypatch.setenv("APP_ENV", "development")

    # MOCK_MODE=false → mock pay is hard-blocked (403) and checkout without Stripe is 503
    monkeypatch.setenv("MOCK_MODE", "false")
    r_live = client.post(body["mock_pay_url"])
    assert r_live.status_code == 403
    r_unconf = client.post("/api/public/checkout/report", json={**base_payload, "instant_delivery_waiver": True})
    assert r_unconf.status_code == 503
    assert db.get_report_order(body["order_id"])["status"] == "pending_payment", "blocked mock pay must not change the order"
    logs = client.get("/api/audit-logs?limit=30").json()
    assert any(row["action"] == "mock_pay_blocked" for row in logs)
    assert any(row["action"] == "checkout_error" for row in logs)


# --------------------------------------------------------------------------- #
# 7. Stripe webhook: signature, idempotency, full report lifecycle + files
# --------------------------------------------------------------------------- #
def _wait_ready(order_id: str, timeout: float = 25.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        order = db.get_report_order(order_id)
        if order and order["status"] in ("ready", "failed"):
            return order
        time.sleep(0.15)
    return db.get_report_order(order_id)


def test_stripe_webhook_and_full_report_lifecycle(monkeypatch, tmp_path):
    from openpyxl import load_workbook

    monkeypatch.setenv("MOCK_MODE", "true")
    monkeypatch.setenv("PUBLIC_DATA_MODE", "mock")
    monkeypatch.setenv("KBO_PROVIDER", "mock")
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_test_secret")
    monkeypatch.setenv("EMAIL_PROVIDER", "mock")
    monkeypatch.setattr(db, "REPORTS_DIR", str(tmp_path / "reports"))

    r = client.post("/api/public/checkout/report", json={
        "enterprise_number": "BE0763982193", "email": "buyer@example.be", "lang": "nl", "instant_delivery_waiver": True,
    })
    assert r.status_code == 200, r.text
    order_id = r.json()["order_id"]
    token = db.get_report_order(order_id)["access_token"]

    # before payment: report status pending, downloads refused, unknown token 404
    pre = client.get(f"/api/public/reports/{token}")
    assert pre.status_code == 200 and pre.json()["status"] == "pending_payment"
    assert "report" not in pre.json()
    assert client.get(f"/api/public/reports/{token}/pdf").status_code == 409
    assert client.get("/api/public/reports/not-a-real-token-1234567890").status_code == 404

    event = {
        "id": "evt_test_checkout_1",
        "type": "checkout.session.completed",
        "data": {"object": {
            "id": "cs_test_123", "object": "checkout.session",
            "payment_intent": "pi_test_123", "amount_total": 2900, "currency": "eur",
            "metadata": {"order_id": order_id, "kind": "single_report"},
        }},
    }
    payload = json.dumps(event).encode("utf-8")

    # invalid / missing signatures → 400 and nothing is processed
    assert client.post("/api/public/webhooks/stripe", content=payload).status_code == 400
    assert client.post("/api/public/webhooks/stripe", content=payload, headers={"Stripe-Signature": "t=1,v1=deadbeef"}).status_code == 400
    wrong_secret = _sign(payload, "whsec_wrong")
    assert client.post("/api/public/webhooks/stripe", content=payload, headers={"Stripe-Signature": wrong_secret}).status_code == 400
    stale = _sign(payload, "whsec_test_secret", ts=int(time.time()) - 4000)
    assert client.post("/api/public/webhooks/stripe", content=payload, headers={"Stripe-Signature": stale}).status_code == 400
    assert db.get_report_order(order_id)["status"] == "pending_payment"

    # valid signature → processed once, fulfilment runs in the background
    good_sig = _sign(payload, "whsec_test_secret")
    ok = client.post("/api/public/webhooks/stripe", content=payload, headers={"Stripe-Signature": good_sig})
    assert ok.status_code == 200, ok.text
    assert ok.json()["received"] is True and ok.json()["duplicate"] is False

    order = _wait_ready(order_id)
    assert order["status"] == "ready", order.get("error_message")
    report = order["report"]
    llm = report["llm"]
    assert set(["executive_summary", "investment_thesis", "financial_commentary", "red_team_critique", "diligence_checklist", "valuation_discussion_points", "verdict_label"]).issubset(llm.keys())
    assert llm["_mock_mode"] is True
    assert report["lang"] == "nl"
    assert report["mock_mode"] is True
    assert len(report["red_flags"]) == 2  # full list only after payment
    assert report["score"]["total"] == scoring.acquisition_score(_mock(LENAERTS), scoring.compute_metrics(_mock(LENAERTS)), scoring.generate_red_flags(_mock(LENAERTS), scoring.compute_metrics(_mock(LENAERTS))))["total"]
    assert len(report["score"]["breakdown"]) == 5
    assert len(report["company"]["financial_years"] if report["company"].get("financial_years") else report["metrics"]["yearly"]) == 3
    # deliverables exist and are real files
    pdf_path = reports.resolve_report_file(order["pdf_path"])
    xlsx_path = reports.resolve_report_file(order["xlsx_path"])
    assert pdf_path and xlsx_path
    with open(pdf_path, "rb") as fh:
        pdf_bytes = fh.read()
    assert pdf_bytes.startswith(b"%PDF") and len(pdf_bytes) > 4000
    wb = load_workbook(xlsx_path)
    assert wb.sheetnames == ["Overview & Score", "Financials", "Red Flags & DD", "Governance & Gazette", "Red-Team Critique"]
    assert wb["Financials"].max_row >= 4

    # inbox: in mock mode nothing is claimed as sent — drafts only
    logs = client.get("/api/audit-logs?limit=60").json()
    assert any(row["action"] == "email_draft_only" and row["actor"] == "mailer" for row in logs)
    assert order["email_sent_at"] is None
    assert any(row["action"] == "report_ready" for row in logs)
    assert any(row["action"] == "report_payment_received" for row in logs)

    # unlocked report payload + downloads
    got = client.get(f"/api/public/reports/{token}")
    assert got.status_code == 200 and got.headers.get("cache-control") == "no-store"
    gb = got.json()
    assert gb["status"] == "ready" and gb["report"]["llm"]["executive_summary"]
    assert gb["downloads"]["pdf"].endswith("/pdf") and gb["downloads"]["xlsx"].endswith("/xlsx")
    assert "buyer@example.be" not in json.dumps(gb)  # buyer email stays private

    pdf_resp = client.get(f"/api/public/reports/{token}/pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"].startswith("application/pdf")
    assert pdf_resp.content.startswith(b"%PDF")
    xlsx_resp = client.get(f"/api/public/reports/{token}/xlsx")
    assert xlsx_resp.status_code == 200
    assert xlsx_resp.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert xlsx_resp.content[:2] == b"PK"

    # duplicate delivery of the same event: acknowledged, no second report, no second email
    ready_events_before = sum(1 for row in logs if row["action"] == "report_ready")
    dup = client.post("/api/public/webhooks/stripe", content=payload, headers={"Stripe-Signature": good_sig})
    assert dup.status_code == 200 and dup.json()["duplicate"] is True
    time.sleep(0.4)
    logs_after = client.get("/api/audit-logs?limit=60").json()
    assert sum(1 for row in logs_after if row["action"] == "report_ready") == ready_events_before
    with db._lock, db._connect() as conn:
        ev = conn.execute("SELECT status FROM webhook_events WHERE event_id = ?", ("evt_test_checkout_1",)).fetchone()
    assert ev and ev["status"] == "processed"


def test_webhook_subscription_lifecycle_and_failed_generation(monkeypatch, tmp_path):
    monkeypatch.setenv("MOCK_MODE", "true")
    monkeypatch.setenv("PUBLIC_DATA_MODE", "mock")
    monkeypatch.setenv("KBO_PROVIDER", "mock")
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_test_secret")
    monkeypatch.setattr(db, "REPORTS_DIR", str(tmp_path / "reports"))

    sub = db.create_radar_subscription({
        "email": "radar@example.be", "company_name": "Test Fund", "lang": "nl", "status": "pending",
        "sector_nace_codes": ["hvac"], "region": "flanders", "access_token": "tok_" + "x" * 24,
    })

    def send(event):
        payload = json.dumps(event).encode("utf-8")
        return client.post("/api/public/webhooks/stripe", content=payload, headers={"Stripe-Signature": _sign(payload, "whsec_test_secret")})

    activated = send({"id": "evt_sub_1", "type": "checkout.session.completed", "data": {"object": {
        "id": "cs_sub_1", "customer": "cus_123", "subscription": "sub_123",
        "metadata": {"subscription_id": str(sub), "kind": "weekly_radar"},
    }}})
    assert activated.status_code == 200 and activated.json()["result"] == "radar_activated"
    row = db.get_radar_subscription(sub)
    assert row["status"] == "active" and row["stripe_subscription_id"] == "sub_123" and row["stripe_customer_id"] == "cus_123"
    assert row["next_run_at"] is not None

    updated = send({"id": "evt_sub_2", "type": "customer.subscription.updated", "data": {"object": {"id": "sub_123", "customer": "cus_123", "status": "past_due"}}})
    assert updated.status_code == 200 and updated.json()["result"] == "subscription_past_due"
    assert db.get_radar_subscription(sub)["status"] == "past_due"

    failed = send({"id": "evt_inv_1", "type": "invoice.payment_failed", "data": {"object": {"id": "in_1", "subscription": "sub_123"}}})
    assert failed.status_code == 200 and failed.json()["result"] == "subscription_past_due"

    back = send({"id": "evt_sub_3", "type": "customer.subscription.updated", "data": {"object": {"id": "sub_123", "status": "active"}}})
    assert back.json()["result"] == "subscription_active"
    deleted = send({"id": "evt_sub_4", "type": "customer.subscription.deleted", "data": {"object": {"id": "sub_123", "status": "canceled"}}})
    assert deleted.json()["result"] == "subscription_canceled"
    assert db.get_radar_subscription(sub)["status"] == "canceled"

    # duplicate event id ignored
    dup = send({"id": "evt_sub_4", "type": "customer.subscription.deleted", "data": {"object": {"id": "sub_123", "status": "canceled"}}})
    assert dup.json()["duplicate"] is True

    # failed report generation is reported as failed (never a fake report)
    r = client.post("/api/public/checkout/report", json={"enterprise_number": VANDERMEER, "email": "buyer@example.be", "lang": "nl", "instant_delivery_waiver": True})
    order_id = r.json()["order_id"]
    token = db.get_report_order(order_id)["access_token"]
    monkeypatch.setattr(kbo_adapter, "fetch_company", lambda *a, **k: (_ for _ in ()).throw(kbo_adapter.ProviderError("provider down during fulfilment")))
    billing.fulfill_report_order(order_id)
    failed_order = db.get_report_order(order_id)
    assert failed_order["status"] == "failed"
    assert "provider down" in failed_order["error_message"]
    assert failed_order["report"] == {}
    failed_view = client.get(f"/api/public/reports/{token}").json()
    assert failed_view["status"] == "failed" and "report" not in failed_view
    assert client.get(f"/api/public/reports/{token}/pdf").status_code == 409
    logs = client.get("/api/audit-logs?limit=30").json()
    assert any(row["action"] == "report_failed" for row in logs)


# --------------------------------------------------------------------------- #
# 8. Weekly radar: filters, dedupe across runs, workbook, export route, scheduler
# --------------------------------------------------------------------------- #
def _radar_signup(monkeypatch, **overrides):
    payload = {
        "email": "radar@example.be", "company_name": "Test Fund", "lang": "nl",
        "sector_nace_codes": ["hvac"], "region": "flanders",
        "min_equity_eur": None, "min_net_income_eur": None, "min_years_active": None,
    }
    payload.update(overrides)
    return client.post("/api/public/checkout/radar", json=payload)


def test_weekly_radar_filters_dedupe_workbook_and_scheduler(monkeypatch, tmp_path):
    from openpyxl import load_workbook

    monkeypatch.setenv("MOCK_MODE", "true")
    monkeypatch.setenv("PUBLIC_DATA_MODE", "mock")
    monkeypatch.setenv("KBO_PROVIDER", "mock")
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("EMAIL_PROVIDER", "mock")
    _pin_scoring_date(monkeypatch)
    monkeypatch.setattr(db, "REPORTS_DIR", str(tmp_path / "reports"))

    # validation
    assert client.post("/api/public/checkout/radar", json={"email": "x@example.be", "sector_nace_codes": [], "region": "flanders"}).status_code == 400
    assert client.post("/api/public/checkout/radar", json={"email": "bad", "sector_nace_codes": ["hvac"], "region": "flanders"}).status_code == 400
    assert client.post("/api/public/checkout/radar", json={"email": "x@example.be", "sector_nace_codes": ["hvac"], "region": "mars"}).status_code == 400
    assert client.post("/api/public/checkout/radar", json={"email": "x@example.be", "sector_nace_codes": ["hvac"], "region": "flanders", "min_equity_eur": -5}).status_code == 400

    # 1) HVAC in Flanders: only Vandermeer matches
    r1 = _radar_signup(monkeypatch)
    assert r1.status_code == 200, r1.text
    assert r1.json()["mode"] == "mock" and r1.json()["amount_cents_monthly"] == 0
    sub1 = r1.json()["subscription_id"]
    pay = client.post(r1.json()["mock_pay_url"])
    assert pay.status_code == 200 and pay.json()["status"] == "active"
    sub_row = db.get_radar_subscription(sub1)
    assert sub_row["status"] == "active" and sub_row["stripe_subscription_id"].startswith("mock_sub_")
    logs = client.get("/api/audit-logs?limit=40").json()
    assert any(row["action"] == "mock_subscription_activated" for row in logs)
    assert any(row["action"] == "email_draft_only" for row in logs)

    # first run; reset next_run_at after mock activation only if the scheduler already processed it
    due = db.list_due_radar_subscriptions()
    if not due:
        db.update_radar_subscription(sub1, next_run_at="2020-01-01T00:00:00+00:00")
    results = radar.run_due_subscriptions()
    res1 = next(r for r in results if r["subscription_id"] == sub1)
    assert res1["new_matches"] == 1 and res1["matches"][0]["enterprise_number"] == VANDERMEER
    assert res1["matches"][0]["score"] == 94 and res1["matches"][0]["band"] == "strong"
    assert res1["email_status"] == "draft_only"
    assert res1["matches"][0]["red_flag_count"] == 1

    sub_after = db.get_radar_subscription(sub1)
    assert sub_after["sent_enterprises"] == [VANDERMEER]
    assert sub_after["last_run_at"] and sub_after["next_run_at"] > sub_after["last_run_at"]
    export_file = reports.resolve_report_file(sub_after["last_export_path"])
    assert export_file and export_file.endswith(".xlsx")
    wb = load_workbook(export_file)
    assert wb.sheetnames == ["Summary", "Top matches"]
    ws = wb["Top matches"]
    assert ws.max_row >= 5 and ws.cell(row=5, column=2).value == "Vandermeer HVAC & Installaties"
    assert wb["Summary"].cell(row=4, column=2).value == "Test Fund"

    # tokenized export download
    exp = client.get(f"/api/public/radar/exports/{sub_after['access_token']}")
    assert exp.status_code == 200 and exp.content[:2] == b"PK"
    assert client.get("/api/public/radar/exports/unknown-token-123456").status_code == 404

    # second consecutive run (forced due): the already-sent enterprise is deduplicated
    db.update_radar_subscription(sub1, next_run_at="2020-01-01T00:00:00+00:00")
    res2 = radar.run_due_subscriptions()
    r_second = next(r for r in res2 if r["subscription_id"] == sub1)
    assert r_second["new_matches"] == 0 and r_second["matches"] == []
    assert db.get_radar_subscription(sub1)["sent_enterprises"] == [VANDERMEER]
    # not due anymore → no third run
    assert radar.run_due_subscriptions() == []

    # 2) IT sector, Brussels, min equity 500k → only Lenaerts (abbreviated schema still qualifies)
    r2 = _radar_signup(monkeypatch, email="it@example.be", company_name="IT Fund", sector_nace_codes=["it"], region="brussels", min_equity_eur=500000)
    sub2 = r2.json()["subscription_id"]
    client.post(r2.json()["mock_pay_url"])
    db.update_radar_subscription(sub2, next_run_at="2020-01-01T00:00:00+00:00")
    results2 = radar.run_due_subscriptions()
    res_it = next(r for r in results2 if r["subscription_id"] == sub2)
    assert [m["enterprise_number"] for m in res_it["matches"]] == [LENAERTS]

    # 3) impossible filter → zero matches
    r3 = _radar_signup(monkeypatch, email="none@example.be", sector_nace_codes=["logistics"], region="all", min_equity_eur=9_999_999)
    sub3 = r3.json()["subscription_id"]
    client.post(r3.json()["mock_pay_url"])
    db.update_radar_subscription(sub3, next_run_at="2020-01-01T00:00:00+00:00")
    results3 = radar.run_due_subscriptions()
    res_none = next(r for r in results3 if r["subscription_id"] == sub3)
    assert res_none["new_matches"] == 0 and res_none["matches"] == []

    # agent registry + orchestrator registration
    assert "weekly_sector_radar" in orchestrator.AGENT_REGISTRY
    run = orchestrator.run_agent("weekly_sector_radar", trigger_type="manual")
    assert run["status"] == "success"
    assert run["result"]["agent"] == "weekly_sector_radar"


# --------------------------------------------------------------------------- #
# 9. Custom radar inquiry + audit logs remain GET-only
# --------------------------------------------------------------------------- #
def test_custom_radar_inquiry_stores_lead_and_drafts_emails(monkeypatch):
    monkeypatch.setenv("MOCK_MODE", "true")
    monkeypatch.setenv("EMAIL_PROVIDER", "mock")
    monkeypatch.setenv("OWNER_NOTIFY_EMAIL", "owner@example.be")
    monkeypatch.setenv("PREVIEW_RATE_LIMIT_PER_IP_PER_DAY", "50")

    bad = client.post("/api/public/inquiries/custom-radar", json={"name": "A", "email": "x@example.be", "criteria_text": "short"})
    assert bad.status_code == 400
    bad_email = client.post("/api/public/inquiries/custom-radar", json={"name": "Jan Test", "email": "nope", "criteria_text": "PE fund zoekt HVAC-bedrijven in Vlaanderen"})
    assert bad_email.status_code == 400

    r = client.post("/api/public/inquiries/custom-radar", json={
        "name": "Jan Test", "firm": "Zoeken & Co", "email": "jan@example.be", "lang": "nl",
        "criteria_text": "Wij zoeken HVAC- en onderhoudsbedrijven in Vlaanderen met omzet boven 5 miljoen euro.",
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True and body["inquiry_id"] >= 1
    rows = db.list_custom_inquiries()
    assert len(rows) == 1 and rows[0]["status"] == "new" and rows[0]["firm"] == "Zoeken & Co"
    logs = client.get("/api/audit-logs?limit=30").json()
    drafts = [row for row in logs if row["action"] == "email_draft_only"]
    assert len(drafts) >= 2
    recipients = {json.loads(row["details_json"])["to"] for row in drafts}
    assert {"owner@example.be", "jan@example.be"}.issubset(recipients)
    assert any(row["action"] == "custom_radar_inquiry" for row in logs)


def test_audit_logs_still_get_only_with_public_routes(monkeypatch):
    for method in ("put", "patch", "delete"):
        assert getattr(client, method)("/api/audit-logs").status_code in (404, 405)
        assert getattr(client, method)("/api/audit-logs/1").status_code in (404, 405)
    assert client.get("/api/audit-logs").status_code == 200
    paths = {getattr(r, "path", "") for r in main.app.routes}
    assert "/api/audit-logs" in paths
    assert not any(p.startswith("/api/audit-logs") and p != "/api/audit-logs" for p in paths)


def test_spa_routes_are_served_when_bundle_exists(monkeypatch):
    # The bundled UI (frontend/dist) is served for /, /workspace, /report/* and /legal/*.
    if not (main._FRONTEND_DIST and __import__("os").path.isfile(__import__("os").path.join(main._FRONTEND_DIST, "index.html"))):
        pytest.skip("frontend/dist not built in this checkout")
    for path in ("/", "/workspace", "/report/some-token", "/legal/privacy", "/legal/terms", "/radar"):
        r = client.get(path)
        assert r.status_code == 200, path
        assert "<div id=\"root\">" in r.text
    # API routes and unknown API paths still behave like an API
    assert client.get("/api/public/config").status_code == 200
    r = client.get("/api/does-not-exist")
    assert r.status_code == 404 and r.json()["detail"] == "not found"


def test_public_report_payload_builder_english(monkeypatch, tmp_path):
    monkeypatch.setenv("MOCK_MODE", "true")
    monkeypatch.setenv("PUBLIC_DATA_MODE", "mock")
    monkeypatch.setattr(db, "REPORTS_DIR", str(tmp_path / "reports"))
    payload = reports.build_report_payload("order-en", _mock(VANDERMEER), "en", mock_mode=True)
    assert payload["lang"] == "en"
    assert payload["verdict_label"] in config.VERDICT_LABELS["en"]
    assert payload["red_flags"][0]["title"] == "Rapid governance turnover"
    assert len(payload["diligence_questions"]) >= 3
    assert scoring.validate_report_grounding(payload["llm"], _mock(VANDERMEER), payload["metrics"], scoring.generate_red_flags(_mock(VANDERMEER), payload["metrics"]), "en") == []
