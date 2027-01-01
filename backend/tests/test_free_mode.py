"""Tests for fully free Praes mode: free reports, free radar permalinks, cron, seed."""

import datetime
import json

import pytest
from fastapi.testclient import TestClient

import config
import db
import kbo_adapter
import main
import radar
import scoring
import seed

client = TestClient(main.app)

VANDERMEER = "0437123471"
LENAERTS = "0763982193"


def _mock_env(monkeypatch, **extra):
    monkeypatch.setenv("MOCK_MODE", "true")
    monkeypatch.setenv("PUBLIC_DATA_MODE", "mock")
    monkeypatch.setenv("KBO_PROVIDER", "mock")
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("EMAIL_PROVIDER", "mock")
    monkeypatch.setenv("PRAES_SYNC_FULFILMENT", "1")
    monkeypatch.setenv("PUBLIC_REPORT_WRITER", "deterministic")
    monkeypatch.setenv("REPORT_RATE_LIMIT_PER_IP_PER_DAY", "50")
    monkeypatch.setenv("RADAR_RATE_LIMIT_PER_IP_PER_DAY", "50")
    monkeypatch.delenv("CRON_SECRET", raising=False)
    for k, v in extra.items():
        monkeypatch.setenv(k, v)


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


# --------------------------------------------------------------------------- #
# 1. Free full report: no payment, no email, immediate PDF/XLSX
# --------------------------------------------------------------------------- #
def test_free_report_without_payment_or_email(monkeypatch, tmp_path):
    _mock_env(monkeypatch)
    monkeypatch.setattr(db, "REPORTS_DIR", str(tmp_path / "reports"))

    assert client.post("/api/public/report", json={"enterprise_number": "0403.170.702"}).status_code == 400
    assert client.post("/api/public/report", json={"enterprise_number": "0403170701"}).status_code == 404

    r = client.post("/api/public/report", json={"enterprise_number": "BE 0763.982.193", "lang": "nl"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True and body["status"] == "ready"
    assert body["amount_cents"] == 0 and body["currency"] == "EUR"
    assert body["report_url"].startswith("/report/")
    order = db.get_report_order(body["order_id"])
    assert order["status"] == "ready" and order["email"] == "" and order["amount_cents"] == 0
    assert order["instant_delivery_waiver"] == 0
    assert order["report"]["llm"]["executive_summary"]

    view = client.get(f"/api/public/reports/{body['access_token']}")
    assert view.status_code == 200
    vb = view.json()
    assert vb["status"] == "ready"
    assert vb["downloads"]["pdf"].endswith("/pdf")
    assert vb["downloads"]["xlsx"].endswith("/xlsx")

    pdf = client.get(vb["downloads"]["pdf"])
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    xlsx = client.get(vb["downloads"]["xlsx"])
    assert xlsx.status_code == 200 and xlsx.content[:2] == b"PK"

    logs = client.get("/api/audit-logs?limit=40").json()
    assert any(row["action"] == "free_report_requested" for row in logs)
    assert any(row["action"] == "report_ready" for row in logs)
    # No email was requested for a free report without an address.
    assert not any(row["action"] == "email_draft_only" and "report_ready" in row["details_json"] for row in logs)


def test_free_report_provider_error_is_reported(monkeypatch, tmp_path):
    _mock_env(monkeypatch)
    monkeypatch.setattr(db, "REPORTS_DIR", str(tmp_path / "reports"))

    def boom(*a, **k):
        raise kbo_adapter.ProviderError("upstream down")

    monkeypatch.setattr(kbo_adapter, "fetch_company", boom)
    r = client.post("/api/public/report", json={"enterprise_number": "0763982193"})
    assert r.status_code == 502
    assert "provider failed" in r.json()["detail"].lower()


def test_free_report_rate_limit(monkeypatch, tmp_path):
    _mock_env(monkeypatch, REPORT_RATE_LIMIT_PER_IP_PER_DAY="1")
    monkeypatch.setattr(db, "REPORTS_DIR", str(tmp_path / "reports"))
    first = client.post("/api/public/report", json={"enterprise_number": LENAERTS, "lang": "nl"})
    assert first.status_code == 200
    second = client.post("/api/public/report", json={"enterprise_number": LENAERTS, "lang": "nl"})
    assert second.status_code == 429


# --------------------------------------------------------------------------- #
# 2. Free weekly radar: no payment, no email, results + permalink + export
# --------------------------------------------------------------------------- #
def test_free_radar_without_payment_or_email(monkeypatch, tmp_path):
    from openpyxl import load_workbook

    _mock_env(monkeypatch)
    _pin_scoring_date(monkeypatch)
    monkeypatch.setattr(db, "REPORTS_DIR", str(tmp_path / "reports"))

    # validation
    assert client.post("/api/public/radar", json={"sector_nace_codes": [], "region": "flanders"}).status_code == 400
    assert client.post("/api/public/radar", json={"sector_nace_codes": ["hvac"], "region": "mars"}).status_code == 400
    assert client.post("/api/public/radar", json={"sector_nace_codes": ["hvac"], "region": "flanders", "min_equity_eur": -5}).status_code == 400
    assert client.post("/api/public/radar", json={"sector_nace_codes": ["hvac"], "region": "flanders", "email": "nope"}).status_code == 400

    r = client.post("/api/public/radar", json={
        "sector_nace_codes": ["hvac"], "region": "flanders", "lang": "nl", "company_name": "Free Fund",
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True and body["status"] == "active"
    assert body["amount_cents_monthly"] == 0
    assert body["radar_url"] == f"/radar?t={body['access_token']}"
    assert [m["enterprise_number"] for m in body["matches"]] == [VANDERMEER]
    assert body["matches"][0]["score"] == 94 and body["matches"][0]["band"] == "strong"
    assert body["export_url"] == f"/api/public/radar/exports/{body['access_token']}"

    sub = db.get_radar_subscription(body["subscription_id"])
    assert sub["status"] == "active" and sub["email"] == "" and sub["company_name"] == "Free Fund"
    assert sub["sent_enterprises"] == [VANDERMEER]
    assert [m["enterprise_number"] for m in sub["last_matches"]] == [VANDERMEER]
    assert sub["last_meta"]["new_matches"] == 1

    # permalink payload works without email and never leaks an address
    view = client.get(f"/api/public/radar/{body['access_token']}")
    assert view.status_code == 200
    vb = view.json()
    assert vb["status"] == "active"
    assert vb["sector_labels"] == ["HVAC / Installatietechniek"]
    assert vb["region"] == "flanders"
    assert [m["enterprise_number"] for m in vb["matches"]] == [VANDERMEER]
    assert vb["export_url"].endswith(body["access_token"])
    assert vb["next_run_at"] and vb["last_run_at"]
    assert "email" not in json.dumps(vb)
    assert client.get("/api/public/radar/unknown-token-123456").status_code == 404

    exp = client.get(vb["export_url"])
    assert exp.status_code == 200 and exp.content[:2] == b"PK"
    path = reports_resolve(sub["last_export_path"])
    wb = load_workbook(path)
    assert wb["Summary"].cell(row=4, column=2).value == "Free Fund"

    # second weekly run: no repeats, no rescanning of the already evaluated company
    db.update_radar_subscription(sub["id"], next_run_at="2020-01-01T00:00:00+00:00")
    results = radar.run_due_subscriptions()
    res = next(x for x in results if x["subscription_id"] == sub["id"])
    assert res["new_matches"] == 0 and res["matches"] == []
    assert res["candidates_scanned"] == 0
    assert db.get_radar_subscription(sub["id"])["sent_enterprises"] == [VANDERMEER]

    # emails are optional: none were sent/drafted without an address
    logs = client.get("/api/audit-logs?limit=60").json()
    assert any(row["action"] == "free_radar_created" for row in logs)
    assert any(row["action"] == "radar_run" for row in logs)
    assert not any(row["action"] == "email_draft_only" and json.loads(row["details_json"]).get("kind") == "radar_digest" for row in logs)


def reports_resolve(rel_path):
    import reports

    return reports.resolve_report_file(rel_path)


def test_free_radar_marks_non_matches_seen_and_respects_scan_limit(monkeypatch, tmp_path):
    _mock_env(monkeypatch, RADAR_SCAN_LIMIT="2")
    monkeypatch.setattr(db, "REPORTS_DIR", str(tmp_path / "reports"))

    # three candidates, in order: match, non-match (filtered by min equity), match
    companies = {
        "0763982193": kbo_adapter._mock_db()[LENAERTS],
        "0437123471": kbo_adapter._mock_db()[VANDERMEER],
        "0455667396": kbo_adapter._mock_db()["0455667396"],
    }
    order = ["0763982193", "0437123471", "0455667396"]
    monkeypatch.setattr(kbo_adapter, "search_companies", lambda *a, **k: [{"enterprise_number": e} for e in order])
    fetched = []

    def fake_fetch(ent, bypass_cache=False):
        fetched.append(ent)
        return companies[ent]

    monkeypatch.setattr(kbo_adapter, "fetch_company", fake_fetch)

    sub_id = db.create_radar_subscription({
        "email": "", "company_name": None, "lang": "nl", "status": "active",
        "sector_nace_codes": ["it"], "region": "all", "access_token": "tour-token-123456",
        "next_run_at": "2020-01-01T00:00:00+00:00", "min_equity_eur": 3_000_000,
    })
    res = radar.run_for_subscription(db.get_radar_subscription(sub_id))
    assert res["candidates_scanned"] == 2
    assert fetched == order[:2]
    row = db.get_radar_subscription(sub_id)
    # both evaluated companies are marked seen, including the filtered-out one
    assert row["sent_enterprises"] == sorted(order[:2])
    # Lenaerts equity 1.94M is filtered out; Vandermeer equity 3.52M matches
    assert [m["enterprise_number"] for m in row["last_matches"]] == [order[1]]

    # next run continues with the remaining candidate
    db.update_radar_subscription(sub_id, next_run_at="2020-01-01T00:00:00+00:00")
    radar.run_due_subscriptions()
    row = db.get_radar_subscription(sub_id)
    assert sorted(row["sent_enterprises"]) == sorted(order)
    assert fetched == order


# --------------------------------------------------------------------------- #
# 3. Cron endpoint + guard
# --------------------------------------------------------------------------- #
def test_cron_radar_auth_and_due_subscriptions(monkeypatch, tmp_path):
    _mock_env(monkeypatch)
    monkeypatch.setattr(db, "REPORTS_DIR", str(tmp_path / "reports"))

    # local development without secret is allowed
    r = client.get("/api/cron/radar")
    assert r.status_code == 200 and r.json()["ok"] is True

    # production without CRON_SECRET only accepts Vercel cron requests
    monkeypatch.setenv("APP_ENV", "production")
    assert client.get("/api/cron/radar").status_code == 403
    ok = client.get("/api/cron/radar", headers={"x-vercel-cron": "1"})
    assert ok.status_code == 200 and ok.json()["processed"] == 0
    ok_ua = client.get("/api/cron/radar", headers={"user-agent": "vercel-cron/1.0"})
    assert ok_ua.status_code == 200

    # with CRON_SECRET the bearer token is required
    monkeypatch.setenv("CRON_SECRET", "cron_test_secret")
    assert client.get("/api/cron/radar").status_code == 401
    assert client.get("/api/cron/radar", headers={"Authorization": "Bearer wrong"}).status_code == 401
    authed = client.get("/api/cron/radar", headers={"Authorization": "Bearer cron_test_secret"})
    assert authed.status_code == 200

    # due active subscription with a match gets processed by the cron endpoint
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("CRON_SECRET", raising=False)
    sub = db.create_radar_subscription({
        "email": "", "company_name": None, "lang": "nl", "status": "active",
        "sector_nace_codes": ["hvac"], "region": "flanders", "access_token": "cron-token-123456",
        "next_run_at": "2020-01-01T00:00:00+00:00",
    })
    processed = client.get("/api/cron/radar").json()
    assert processed["processed"] == 1
    assert processed["results"][0]["subscription_id"] == sub
    assert processed["results"][0]["new_matches"] == 1
    assert db.get_radar_subscription(sub)["next_run_at"] > "2020-01-01"


# --------------------------------------------------------------------------- #
# 4. Bundled KBO seed auto-import
# --------------------------------------------------------------------------- #
def test_ensure_kbo_seed_imports_bundled_csv_once(monkeypatch):
    with db._lock, db._connect() as conn:
        before = conn.execute("SELECT COUNT(*) AS c FROM kbo_seed_enterprises").fetchone()["c"]
    assert before == 0
    imported = seed.ensure_kbo_seed()
    assert imported > 1000
    with db._lock, db._connect() as conn:
        count = conn.execute("SELECT COUNT(*) AS c FROM kbo_seed_enterprises").fetchone()["c"]
        bad = conn.execute("SELECT COUNT(*) AS c FROM kbo_seed_enterprises WHERE length(enterprise_number) != 10 OR status != 'active'").fetchone()["c"]
    assert count == imported and bad == 0
    hvac_flanders = db.search_kbo_seed(["4322"], region="flanders", limit=50)
    assert hvac_flanders and all(r["nace_code"].startswith("4322") and r["region"] == "flanders" for r in hvac_flanders)
    assert seed.ensure_kbo_seed() == 0  # idempotent when the table has rows
    monkeypatch.setenv("MOCK_MODE", "false")
    monkeypatch.setenv("PUBLIC_DATA_MODE", "live")
    monkeypatch.setenv("KBO_PROVIDER", "be_public")
    live_candidates = kbo_adapter.search_companies(["4322"], region="flanders", limit=10)
    assert live_candidates and live_candidates[0]["data_source"] == "be_public"
