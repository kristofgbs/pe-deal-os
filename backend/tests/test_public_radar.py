"""Focused tests for Praes public screening, scoring and report generation."""

import pytest
from fastapi.testclient import TestClient

import config
import db
import kbo_adapter
import main
import report_writer
import scoring

client = TestClient(main.app)
VANDERMEER = "0437123471"


def _mock_company(enterprise_number: str = VANDERMEER):
    return dict(kbo_adapter._mock_db()[enterprise_number])


def test_enterprise_number_normalization_and_mod97():
    assert kbo_adapter.normalize_enterprise_number("BE 0437.123.471") == VANDERMEER
    assert kbo_adapter.normalize_enterprise_number("0437-123-471") == VANDERMEER
    with pytest.raises(kbo_adapter.KboValidationError):
        kbo_adapter.normalize_enterprise_number("0437.123.472")
    with pytest.raises(kbo_adapter.KboValidationError):
        kbo_adapter.normalize_enterprise_number("2437.123.471")


def test_company_cache_roundtrip_and_expiry():
    assert db.get_cached_company("0999999999", "unit-test") is None
    db.set_cached_company("0999999999", "unit-test", {"raw": True}, {"name": "Test Co"}, 24)
    cached = db.get_cached_company("0999999999", "unit-test")
    assert cached["normalized"]["name"] == "Test Co"
    db.set_cached_company("0999999999", "unit-test", {"raw": True}, {"name": "Test Co"}, 0)
    assert db.get_cached_company("0999999999", "unit-test") is None
    assert db.get_cached_company("0999999999", "unit-test", allow_expired=True)["normalized"]["name"] == "Test Co"


def test_live_provider_failure_never_falls_back_to_mock(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("MOCK_MODE", "false")
    monkeypatch.setenv("PUBLIC_DATA_MODE", "live")
    monkeypatch.setenv("KBO_PROVIDER", "be_public")
    monkeypatch.setattr(kbo_adapter, "_http_get_text", lambda *a, **k: (_ for _ in ()).throw(kbo_adapter.ProviderError("offline")))
    with pytest.raises(kbo_adapter.ProviderError):
        kbo_adapter.fetch_company("0403170701", bypass_cache=True)


def test_deterministic_metrics_and_red_flags_are_transparent():
    company = _mock_company()
    metrics = scoring.compute_metrics(company)
    flags = scoring.generate_red_flags(company, metrics)
    result = scoring.acquisition_score(company, metrics, flags)
    assert metrics["latest"]["year"] == 2025
    assert 0 <= result["total"] <= 100
    assert result["breakdown"]
    assert all("evidence_nl" in flag and "code" in flag for flag in flags)


def test_deterministic_report_is_grounded_and_never_uses_a_model():
    company = _mock_company()
    metrics = scoring.compute_metrics(company)
    flags = scoring.generate_red_flags(company, metrics)
    result = report_writer.generate_public_ic_report(company, metrics, flags, "nl")
    assert result["_writer"] == "deterministic"
    assert result["_model_tier"] == "deterministic"
    assert result["_mock_mode"] is False
    assert result["verdict_label"] in config.VERDICT_LABELS["nl"]
    assert scoring.validate_report_grounding(result, company, metrics, flags, "nl") == []


def test_grounding_validator_rejects_invented_financial_figures():
    company = _mock_company()
    metrics = scoring.compute_metrics(company)
    flags = scoring.generate_red_flags(company, metrics)
    valid = report_writer.generate_public_ic_report(company, metrics, flags, "nl")
    invalid = {**valid, "executive_summary": valid["executive_summary"] + " Omzet was €999.999.999."}
    assert scoring.validate_report_grounding(invalid, company, metrics, flags, "nl")


def test_public_config_is_free_and_contains_no_secrets(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("MOCK_MODE", "false")
    monkeypatch.setenv("PUBLIC_DATA_MODE", "live")
    monkeypatch.setenv("KBO_PROVIDER", "be_public")
    monkeypatch.setenv("STRIPE_SECRET_KEY", "must-never-be-returned")
    response = client.get("/api/public/config")
    assert response.status_code == 200
    body = response.json()
    assert body["free_mode"] is True
    assert body["checkout_mode"] == "free"
    assert body["stripe_enabled"] is False
    assert body["pricing"]["report_eur"] == 0
    assert body["pricing"]["radar_weekly_eur"] == 0
    assert body["mock_public_data"] is False
    assert "must-never-be-returned" not in response.text


def test_paid_and_obsolete_routes_are_not_available():
    assert client.post("/api/public/preview", json={}).status_code == 404
    assert client.post("/api/public/checkout/report", json={}).status_code == 404
    assert client.post("/api/public/mock-pay/anything", json={}).status_code == 404
    assert client.post("/api/public/webhooks/stripe", json={}).status_code == 404
    assert client.post("/api/public/billing-portal", json={}).status_code == 404
    assert client.post("/api/public/inquiries/custom-radar", json={}).status_code == 404
    assert client.get("/workspace").status_code == 200


def test_spa_routes_are_served_when_bundle_exists():
    for path in ("/", "/radar", "/werkwijze", "/waarom-gratis", "/toegang", "/legal/privacy", "/report/example-token"):
        response = client.get(path)
        assert response.status_code == 200
        assert "<div id=\"root\">" in response.text
