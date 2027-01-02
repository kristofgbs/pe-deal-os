"""Tests for the keyless official provider (KBO public page + NBB public consultation)."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import kbo_adapter
import main

client = TestClient(main.app)
FIXTURES = Path(__file__).parent / "fixtures"


def _fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_kbo_public_page_parses_active_enterprise():
    company = kbo_adapter._parse_kbo_public_html(_fixture("kbo_company_active.html"), "0403170701")
    assert company["name"] == "ELECTRABEL"
    assert company["legal_form"] == "Naamloze vennootschap"
    assert company["status"] == "active"
    assert company["start_date"] == "1905-08-08"
    assert company["municipality"] == "Brussel"
    assert company["postal_code"] == "1000"
    assert company["region"] == "brussels"
    assert company["website"] == "http://www.engie.com"
    assert company["nace_codes"] == [
        {"code": "35110", "label": "Productie van elektriciteit uit niet-hernieuwbare bronnen"}
    ]
    roles = company["management_roles"]
    assert len(roles) == 11
    assert roles[0] == {"role": "Bestuurder", "name": "0470.622.224", "start_date": "2026-04-28", "end_date": None}
    assert {"role": "Bestuurder", "name": "Delphine Deshayes", "start_date": "2026-07-24", "end_date": None} in roles
    assert any(r["role"] == "Vaste vertegenwoordiger" and r["name"] == "Johnny Thijs" for r in roles)
    assert all(r["start_date"] for r in roles)


def test_kbo_public_page_parses_stopped_enterprise_and_old_nace_version():
    company = kbo_adapter._parse_kbo_public_html(_fixture("kbo_company_stopped.html"), "0437123471")
    assert company["name"] == "ROZIMMO"
    assert company["legal_form"] == "Naamloze vennootschap"
    assert company["status"] == "stopped"
    assert company["start_date"] == "1989-03-24"
    assert company["municipality"] == "Lede"
    assert company["postal_code"] == "9340"
    assert company["region"] == "flanders"
    assert company["website"] is None
    assert company["nace_codes"] == [{"code": "71100", "label": "Verhuur van auto's"}]
    assert company["management_roles"] == []


def test_kbo_public_page_not_found_and_garbage():
    with pytest.raises(kbo_adapter.CompanyNotFoundError):
        kbo_adapter._parse_kbo_public_html(_fixture("kbo_company_none.html"), "099123409")
    with pytest.raises(kbo_adapter.ProviderError):
        kbo_adapter._parse_kbo_public_html("<html><body>maintenance</body></html>", "0403170701")


def test_nbb_public_deposit_selection_prefers_latest_downloadable_dutch():
    deposits = kbo_adapter._parse_nbb_public_deposits(json.loads(_fixture("nbb_public_deposits.json")))
    selected = kbo_adapter._select_nbb_public_deposits(deposits)
    assert [(d["year"], d["language"], d["id"], d["model_id"]) for d in selected] == [
        (2025, "NL", "e029a7e6-6317-11f1-8cb1-c9aa608f4158", "m02-f"),
        (2024, "NL", "a2c12c82-3162-11f0-ae7a-abc0b6f7b298", "m02-f"),
        (2023, "NL", "b42073ec-12b9-11ef-a68f-09f7f3fd9f3b", "m02-f"),
    ]

    # consolidated, PDF-only, migrated and non-statutory deposits are never selected
    synthetic = kbo_adapter._parse_nbb_public_deposits({
        "content": [
            {"id": "cons", "modelId": "m120-a", "language": "NL", "status": "PUBLISHED",
             "importFileType": "ZIP", "migration": False, "periodEndDate": "2025-12-31T00:00:00Z",
             "depositDate": "2026-07-01T00:00:00Z"},
            {"id": "pdf", "modelId": "m02-f-p", "language": "NL", "status": "PUBLISHED",
             "importFileType": "PDF", "migration": False, "periodEndDate": "2025-12-31T00:00:00Z",
             "depositDate": "2026-08-01T00:00:00Z"},
            {"id": "mig", "modelId": "m02-f", "language": "NL", "status": "PUBLISHED",
             "importFileType": "XBRL", "migration": True, "periodEndDate": "2024-12-31T00:00:00Z",
             "depositDate": "2025-05-01T00:00:00Z"},
            {"id": "ok", "modelId": "m01-a", "language": "FR", "status": "PUBLISHED",
             "importFileType": "ZIP", "migration": False, "periodEndDate": "2025-12-31T00:00:00Z",
             "depositDate": "2026-05-01T00:00:00Z"},
            {"id": "draft", "modelId": "m01-a", "language": "NL", "status": "DRAFT",
             "importFileType": "ZIP", "migration": False, "periodEndDate": "2025-12-31T00:00:00Z",
             "depositDate": "2026-06-01T00:00:00Z"},
        ]
    })
    assert [(d["year"], d["id"]) for d in kbo_adapter._select_nbb_public_deposits(synthetic)] == [(2025, "ok")]
    assert kbo_adapter._parse_nbb_public_deposits({"content": []}) == []
    assert kbo_adapter._parse_nbb_public_deposits("nonsense") == []


def test_nbb_public_csv_parses_and_maps_figures():
    csv_text = _fixture("nbb_public_deposit_2025.csv")
    parsed = kbo_adapter._parse_nbb_public_csv(csv_text)
    assert parsed["meta"]["reference number"] == "2026-00163354"
    assert parsed["meta"]["entity number"] == "0403170701"
    assert parsed["meta"]["model code"] == "m02-f"
    assert len(parsed["rubrics"]) > 100
    codes = {r["Code"]: r["Value"] for r in parsed["rubrics"]}
    assert codes["70"] == "13083049444.33"

    deposit = {
        "id": "e029a7e6-6317-11f1-8cb1-c9aa608f4158",
        "year": 2025,
        "schema": "full",
        "model_id": "m02-f",
        "end_date": "2025-12-31",
        "deposit_date": "2026-06-08",
    }
    mapped = kbo_adapter._map_nbb_public_csv(csv_text, deposit)
    assert mapped["year"] == 2025
    assert mapped["filing_model"] == "full"
    assert mapped["turnover_eur"] == 13083049444.33
    assert mapped["gross_margin_eur"] == 1872694136.23  # 70 - 60 - 61
    assert mapped["operating_profit_eur"] == 1241821336.29
    assert mapped["depreciation_eur"] == 290815586.77
    assert mapped["net_income_eur"] == 5000029825.66
    assert mapped["equity_eur"] == 10209056283.35
    assert mapped["total_assets_eur"] == 20524145593.63
    assert mapped["current_assets_eur"] == 8450337020.3
    assert mapped["short_term_debt_eur"] == 5709120510.62
    assert mapped["long_term_debt_eur"] == 2284105452.63
    assert mapped["cash_eur"] == 30685719.58
    assert mapped["employees_fte"] == 4261.0
    assert mapped["filing_date"] == "2026-06-08"
    assert mapped["is_late_filing"] is False
    assert mapped["ebitda_eur"] is None

    assert kbo_adapter._parse_nbb_public_csv("").get("rubrics") == []
    assert kbo_adapter._map_nbb_public_csv('"Entity number","0403170701"\n', deposit) is None


def _public_http_router(calls):
    active_html = _fixture("kbo_company_active.html")
    deposits = json.loads(_fixture("nbb_public_deposits.json"))
    csv_text = _fixture("nbb_public_deposit_2025.csv")

    def get_text(url, headers, timeout, what):
        calls.append(("TEXT", url, headers))
        if "kbopub.economie.fgov.be" in url:
            return 200, active_html
        if "consult/csv/e029a7e6-6317-11f1-8cb1-c9aa608f4158" in url:
            return 200, csv_text
        if "/consult/csv/" in url:
            return 404, ""
        raise AssertionError(f"unexpected text URL {url}")

    def get_json(url, headers, timeout, what):
        calls.append(("JSON", url, headers))
        if "published-deposits" in url:
            return 200, deposits
        raise AssertionError(f"unexpected json URL {url}")

    return get_text, get_json


def test_fetch_be_public_end_to_end_with_fixtures(monkeypatch):
    calls = []
    get_text, get_json = _public_http_router(calls)
    monkeypatch.setattr(kbo_adapter, "_http_get_text", get_text)
    monkeypatch.setattr(kbo_adapter, "_http_get_json", get_json)

    company = kbo_adapter._fetch_be_public("0403170701")
    assert company["data_source"] == "be_public"
    assert company["name"] == "ELECTRABEL"
    assert company["status"] == "active"
    assert company["municipality"] == "Brussel"
    assert company["nace_codes"] == [
        {"code": "35110", "label": "Productie van elektriciteit uit niet-hernieuwbare bronnen"}
    ]
    assert [y["year"] for y in company["financial_years"]] == [2025]
    latest = company["financial_years"][0]
    assert latest["turnover_eur"] == 13083049444.33
    assert latest["net_income_eur"] == 5000029825.66
    assert latest["employees_fte"] == 4261.0

    json_calls = [c for c in calls if c[0] == "JSON"]
    assert len(json_calls) == 1
    assert "published-deposits?page=0&size=50&enterpriseNumber=0403170701" in json_calls[0][1]
    assert json_calls[0][2]["Accept"] == "application/json"
    csv_calls = [c for c in calls if c[0] == "TEXT" and "/consult/csv/" in c[1]]
    assert len(csv_calls) == 3  # 2025 ok, 2024/2023 skipped via 404
    assert all("NBB-CBSO-Subscription-Key" not in c[2] for c in calls)


def test_fetch_be_public_propagates_provider_errors(monkeypatch):
    monkeypatch.setattr(kbo_adapter, "_http_get_text", lambda *a, **k: (503, ""))
    monkeypatch.setattr(kbo_adapter, "_http_get_json", lambda *a, **k: (200, {"content": []}))
    with pytest.raises(kbo_adapter.ProviderError):
        kbo_adapter._fetch_be_public("0403170701")

    monkeypatch.setattr(kbo_adapter, "_http_get_text", lambda *a, **k: (200, _fixture("kbo_company_active.html")))
    monkeypatch.setattr(kbo_adapter, "_http_get_json", lambda *a, **k: (403, {"error": "Forbidden"}))
    with pytest.raises(kbo_adapter.ProviderError):
        kbo_adapter._fetch_be_public("0403170701")

    # no filings at all is an empty list, not fabricated data
    monkeypatch.setattr(kbo_adapter, "_http_get_json", lambda *a, **k: (200, {"content": []}))
    company = kbo_adapter._fetch_be_public("0403170701")
    assert company["financial_years"] == []


def test_fetch_be_public_handles_missing_company(monkeypatch):
    monkeypatch.setattr(kbo_adapter, "_http_get_text", lambda *a, **k: (200, _fixture("kbo_company_none.html")))
    monkeypatch.setattr(kbo_adapter, "_http_get_json", lambda *a, **k: (200, {"content": []}))
    with pytest.raises(kbo_adapter.CompanyNotFoundError):
        kbo_adapter._fetch_be_public("099123409")


def test_full_report_uses_real_public_data_without_mock(monkeypatch):
    calls = []
    get_text, get_json = _public_http_router(calls)
    monkeypatch.setattr(kbo_adapter, "_http_get_text", get_text)
    monkeypatch.setattr(kbo_adapter, "_http_get_json", get_json)
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("MOCK_MODE", "false")
    monkeypatch.setenv("PUBLIC_DATA_MODE", "live")
    monkeypatch.setenv("KBO_PROVIDER", "be_public")

    r = client.post("/api/public/report", json={"enterprise_number": "0403.170.701", "lang": "nl"})
    assert r.status_code == 200, r.text
    created = r.json()
    assert created["ok"] is True and created["status"] == "ready"
    body = client.get(f"/api/public/reports/{created['access_token']}").json()
    assert body["mock_mode"] is False
    assert body["data_source"] == "be_public"
    assert body["report"]["company"]["name"] == "ELECTRABEL"
    assert body["report"]["company"]["formatted_number"] == "0403.170.701"
    assert body["report"]["company"]["region"] == "brussels"
    assert body["report"]["metrics"]["latest"]["year"] == 2025
    assert body["report"]["metrics"]["latest"]["turnover_eur"] == 13083049444.33
    assert body["report"]["metrics"]["latest"]["employees_fte"] == 4261.0
    # no mock sample data in real mode
    cfg = client.get("/api/public/config").json()
    assert cfg["mock_public_data"] is False
    assert cfg["sample_companies"] == []
    assert cfg["checkout_mode"] == "free"
