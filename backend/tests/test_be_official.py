"""Tests for the free official Belgian providers (KBO SOAP + NBB JSON-XBRL)."""

import base64
import datetime as dt
import hashlib
import re
import xml.etree.ElementTree as ET
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

import agents
import config
import kbo_adapter
import main
import scoring

client = TestClient(main.app)

KBO_SOAP_RESPONSE = """<?xml version="1.0" encoding="UTF-8"?>
<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">
  <soap:Header>
    <ReplyContext xmlns="http://economie.fgov.be/kbopub/webservices/v1/messages"
                  xmlns:ns2="http://economie.fgov.be/kbopub/webservices/v1/datamodel">
      <RequestId>req-1</RequestId>
      <ReplyId>reply-1</ReplyId>
      <ReplyStatus>
        <Code>00001</Code>
        <Description>OK</Description>
      </ReplyStatus>
    </ReplyContext>
  </soap:Header>
  <soap:Body>
    <ReadEnterpriseReply xmlns="http://economie.fgov.be/kbopub/webservices/v1/messages">
      <Enterprise xmlns:ns2="http://economie.fgov.be/kbopub/webservices/v1/datamodel">
        <ns2:Number>0437123471</ns2:Number>
        <ns2:JuridicalSituation>
          <ns2:Code>000</ns2:Code>
          <ns2:Description><ns2:Value>Normale toestand</ns2:Value><ns2:Language>nl</ns2:Language></ns2:Description>
          <ns2:ValidityPeriod><ns2:Begin>2014-02-19</ns2:Begin></ns2:ValidityPeriod>
          <ns2:Status><ns2:Code>AC</ns2:Code><ns2:Description><ns2:Value>Actief</ns2:Value><ns2:Language>nl</ns2:Language></ns2:Description></ns2:Status>
        </ns2:JuridicalSituation>
        <ns2:JuridicalSituation>
          <ns2:Code>015</ns2:Code>
          <ns2:Description><ns2:Value>Stopzetting</ns2:Value><ns2:Language>nl</ns2:Language></ns2:Description>
          <ns2:ValidityPeriod><ns2:Begin>1981-01-28</ns2:Begin></ns2:ValidityPeriod>
          <ns2:Status><ns2:Code>ST</ns2:Code><ns2:Description><ns2:Value>Stopgezet</ns2:Value><ns2:Language>nl</ns2:Language></ns2:Description></ns2:Status>
        </ns2:JuridicalSituation>
        <ns2:Period><ns2:Begin>2010-05-03+02:00</ns2:Begin></ns2:Period>
        <ns2:TypeOfEnterprise>ELP</ns2:TypeOfEnterprise>
        <ns2:JuridicalForm>
          <ns2:Code>015</ns2:Code>
          <ns2:Description><ns2:Value>Société privée à responsabilité limitée</ns2:Value><ns2:Language>fr</ns2:Language></ns2:Description>
          <ns2:Description><ns2:Value>Besloten vennootschap</ns2:Value><ns2:Language>nl</ns2:Language></ns2:Description>
          <ns2:ValidityPeriod><ns2:Begin>2010-05-03</ns2:Begin></ns2:ValidityPeriod>
        </ns2:JuridicalForm>
        <ns2:Denomination>
          <ns2:Code>001</ns2:Code>
          <ns2:Description><ns2:Value>Vandermeer HVAC &amp; Installaties BV</ns2:Value><ns2:Language>nl</ns2:Language></ns2:Description>
          <ns2:ValidityPeriod><ns2:Begin>2010-05-03</ns2:Begin></ns2:ValidityPeriod>
        </ns2:Denomination>
        <ns2:Denomination>
          <ns2:Code>002</ns2:Code>
          <ns2:Description><ns2:Value>Vandermeer HVAC</ns2:Value><ns2:Language>nl</ns2:Language></ns2:Description>
          <ns2:ValidityPeriod><ns2:Begin>2012-01-01</ns2:Begin></ns2:ValidityPeriod>
        </ns2:Denomination>
        <ns2:Address>
          <ns2:Street><ns2:Code>1074</ns2:Code><ns2:Description><ns2:Value>Tenierslaan</ns2:Value><ns2:Language>nl</ns2:Language></ns2:Description></ns2:Street>
          <ns2:HouseNumber>3</ns2:HouseNumber><ns2:Zipcode>8370</ns2:Zipcode>
          <ns2:Municipality><ns2:Code>31004</ns2:Code><ns2:Description><ns2:Value>Blankenberge</ns2:Value><ns2:Language>nl</ns2:Language></ns2:Description></ns2:Municipality>
          <ns2:Begin>2001-11-01+01:00</ns2:Begin>
          <ns2:TypeOfAddress><ns2:Code>REGO</ns2:Code><ns2:Description><ns2:Value>Adres van de maatschappelijke zetel</ns2:Value><ns2:Language>nl</ns2:Language></ns2:Description></ns2:TypeOfAddress>
          <ns2:StrikingOff>2006-10-04+02:00</ns2:StrikingOff>
        </ns2:Address>
        <ns2:Address>
          <ns2:Street><ns2:Description><ns2:Value>Kerkstraat</ns2:Value><ns2:Language>nl</ns2:Language></ns2:Description></ns2:Street>
          <ns2:HouseNumber>12</ns2:HouseNumber><ns2:Zipcode>2000</ns2:Zipcode>
          <ns2:Municipality><ns2:Description><ns2:Value>Antwerpen</ns2:Value><ns2:Language>nl</ns2:Language></ns2:Description></ns2:Municipality>
          <ns2:TypeOfAddress><ns2:Code>REGO</ns2:Code></ns2:TypeOfAddress>
        </ns2:Address>
        <ns2:ContactInformation>
          <ns2:ContactType>001</ns2:ContactType><ns2:Value>0476/000000</ns2:Value><ns2:Begin>2017-12-24</ns2:Begin>
        </ns2:ContactInformation>
        <ns2:ContactInformation>
          <ns2:ContactType>003</ns2:ContactType><ns2:Value>https://old.example.be</ns2:Value><ns2:Begin>2018-01-01</ns2:Begin>
        </ns2:ContactInformation>
        <ns2:ContactInformation>
          <ns2:ContactType>003</ns2:ContactType><ns2:Value>https://vandermeer.example.be</ns2:Value><ns2:Begin>2024-06-01</ns2:Begin>
        </ns2:ContactInformation>
        <ns2:Activity>
          <ns2:Code>68321</ns2:Code>
          <ns2:ActivityGroupAdministration><ns2:ActivityGroup>006</ns2:ActivityGroup></ns2:ActivityGroupAdministration>
          <ns2:Version>2008</ns2:Version>
          <ns2:Description><ns2:Value>ONSS activity</ns2:Value><ns2:Language>nl</ns2:Language></ns2:Description>
          <ns2:ActivityClassification><ns2:Code>MAIN</ns2:Code></ns2:ActivityClassification>
        </ns2:Activity>
        <ns2:Activity>
          <ns2:Code>43221</ns2:Code>
          <ns2:ActivityGroupAdministration><ns2:ActivityGroup>003</ns2:ActivityGroup></ns2:ActivityGroupAdministration>
          <ns2:Version>2008</ns2:Version>
          <ns2:Description><ns2:Value>Loodgieterswerkzaamheden</ns2:Value><ns2:Language>nl</ns2:Language></ns2:Description>
          <ns2:ActivityClassification><ns2:Code>MAIN</ns2:Code></ns2:ActivityClassification>
        </ns2:Activity>
        <ns2:Activity>
          <ns2:Code>43221</ns2:Code>
          <ns2:ActivityGroupAdministration><ns2:ActivityGroup>003</ns2:ActivityGroup></ns2:ActivityGroupAdministration>
          <ns2:Version>2025</ns2:Version>
          <ns2:Description><ns2:Value>Installatie van verwarming en sanitair</ns2:Value><ns2:Language>nl</ns2:Language></ns2:Description>
          <ns2:ActivityClassification><ns2:Code>SEC</ns2:Code></ns2:ActivityClassification>
        </ns2:Activity>
        <ns2:Activity>
          <ns2:Code>43222</ns2:Code>
          <ns2:ActivityGroupAdministration><ns2:ActivityGroup>003</ns2:ActivityGroup></ns2:ActivityGroupAdministration>
          <ns2:Version>2025</ns2:Version>
          <ns2:Description><ns2:Value>Installatie van verwarming</ns2:Value><ns2:Language>nl</ns2:Language></ns2:Description>
          <ns2:ActivityClassification><ns2:Code>MAIN</ns2:Code></ns2:ActivityClassification>
        </ns2:Activity>
        <ns2:Function>
          <ns2:Code>10002</ns2:Code>
          <ns2:Description><ns2:Value>Bestuurder</ns2:Value><ns2:Language>nl</ns2:Language></ns2:Description>
          <ns2:Period><ns2:Begin>2020-01-01+01:00</ns2:Begin></ns2:Period>
          <ns2:Person><ns2:Surname>Peeters</ns2:Surname><ns2:GivenName>Jan</ns2:GivenName></ns2:Person>
        </ns2:Function>
        <ns2:Function>
          <ns2:Code>10002</ns2:Code>
          <ns2:Description><ns2:Value>Bestuurder</ns2:Value><ns2:Language>nl</ns2:Language></ns2:Description>
          <ns2:Period><ns2:Begin>2010-01-01</ns2:Begin></ns2:Period>
          <ns2:Person><ns2:Surname>Oud</ns2:Surname><ns2:GivenName>Bestuurder</ns2:GivenName></ns2:Person>
          <ns2:StrikingOff>2012-01-01</ns2:StrikingOff>
        </ns2:Function>
        <ns2:Function>
          <ns2:Code>10003</ns2:Code>
          <ns2:Description><ns2:Value>Vaste vertegenwoordiger</ns2:Value><ns2:Language>nl</ns2:Language></ns2:Description>
          <ns2:Period><ns2:Begin>2021-03-01</ns2:Begin></ns2:Period>
          <ns2:EnterpriseNumber>0403170701</ns2:EnterpriseNumber>
        </ns2:Function>
      </Enterprise>
    </ReadEnterpriseReply>
  </soap:Body>
</soap:Envelope>
"""


def _status_reply(code: str, description: str = "err") -> str:
    return f"""<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">
  <soap:Header><ReplyContext xmlns="http://economie.fgov.be/kbopub/webservices/v1/messages">
    <ReplyStatus><Code>{code}</Code><Description>{description}</Description></ReplyStatus>
  </ReplyContext></soap:Header>
  <soap:Body><ReadEnterpriseReply xmlns="http://economie.fgov.be/kbopub/webservices/v1/messages"/></soap:Body>
</soap:Envelope>"""


def test_kbo_soap_envelope_is_well_formed_and_digest_matches():
    xml = kbo_adapter._kbo_soap_envelope("0437123471", "user1", "secret1", "nl")
    root = ET.fromstring(xml)
    ns = {
        "soap": "http://schemas.xmlsoap.org/soap/envelope/",
        "wsse": "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd",
        "wsu": "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd",
        "mes": "http://economie.fgov.be/kbopub/webservices/v1/messages",
        "dat": "http://economie.fgov.be/kbopub/webservices/v1/datamodel",
    }
    token = root.find(".//wsse:UsernameToken", ns)
    assert token is not None
    username = token.find("wsse:Username", ns).text
    password_digest = token.find("wsse:Password", ns).text
    nonce_b64 = token.find("wsse:Nonce", ns).text
    created = token.find("wsu:Created", ns).text
    assert username == "user1"
    expected = base64.b64encode(
        hashlib.sha1(base64.b64decode(nonce_b64) + created.encode() + b"secret1").digest()
    ).decode()
    assert password_digest == expected
    assert root.find(".//mes:RequestContext/mes:Id", ns).text
    assert root.find(".//mes:RequestContext/mes:Language", ns).text == "nl"
    assert root.find(".//dat:EnterpriseNumber", ns).text == "0437123471"


def test_parse_kbo_enterprise_maps_identity_address_nace_and_functions():
    company = kbo_adapter._parse_kbo_enterprise(KBO_SOAP_RESPONSE, "0437123471", "nl")
    assert company["name"] == "Vandermeer HVAC & Installaties BV"
    assert company["status"] == "active"
    assert company["start_date"] == "2010-05-03"
    assert company["legal_form"] == "Besloten vennootschap"
    # struck-off REGO address is ignored in favour of the current REGO one
    assert company["postal_code"] == "2000"
    assert company["municipality"] == "Antwerpen"
    assert company["region"] == "flanders"
    assert company["website"] == "https://vandermeer.example.be"
    # ONSS group 006 ignored; latest version per code wins; MAIN-first order
    codes = [n["code"] for n in company["nace_codes"]]
    assert codes == ["43222", "43221"]
    label_43221 = next(n["label"] for n in company["nace_codes"] if n["code"] == "43221")
    assert label_43221 == "Installatie van verwarming en sanitair"
    roles = company["management_roles"]
    assert roles == [
        {"role": "Bestuurder", "name": "Jan Peeters", "start_date": "2020-01-01", "end_date": None},
        {"role": "Vaste vertegenwoordiger", "name": "0403.170.701", "start_date": "2021-03-01", "end_date": None},
    ]


def test_parse_kbo_enterprise_stopped_entity_and_status_codes():
    stopped_xml = KBO_SOAP_RESPONSE.replace("<ns2:Code>AC</ns2:Code>", "<ns2:Code>ST</ns2:Code>")
    stopped = kbo_adapter._parse_kbo_enterprise(stopped_xml, "0437123471", "nl")
    assert stopped["status"] == "stopped"

    with pytest.raises(kbo_adapter.CompanyNotFoundError):
        kbo_adapter._parse_kbo_enterprise(_status_reply("00014", "Enterprise canceled"), "0206231995")
    with pytest.raises(kbo_adapter.CompanyNotFoundError):
        kbo_adapter._parse_kbo_enterprise(_status_reply("00010", "Not assigned"), "0206231995")
    with pytest.raises(kbo_adapter.CompanyNotFoundError):
        kbo_adapter._parse_kbo_enterprise(_status_reply("00016", "Not yet active"), "0206231995")
    with pytest.raises(kbo_adapter.KboValidationError):
        kbo_adapter._parse_kbo_enterprise(_status_reply("00005", "Validation failed"), "0206231995")


def test_parse_kbo_soap_faults_classified():
    auth = """<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"><soap:Body><soap:Fault>
      <faultstring>The security token could not be authenticated</faultstring></soap:Fault></soap:Body></soap:Envelope>"""
    with pytest.raises(kbo_adapter.ProviderConfigError):
        kbo_adapter._parse_kbo_enterprise(auth, "0437123471")

    quota = """<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"><soap:Body><soap:Fault>
      <faultstring>Quota Exceeded!</faultstring></soap:Fault></soap:Body></soap:Envelope>"""
    with pytest.raises(kbo_adapter.ProviderError):
        kbo_adapter._parse_kbo_enterprise(quota, "0437123471")

    malformed = "not xml at all"
    with pytest.raises(kbo_adapter.ProviderError):
        kbo_adapter._parse_kbo_enterprise(malformed, "0437123471")


NBB_REFERENCES = [
    {
        "ReferenceNumber": "2025-001",
        "ModelType": "m02-f",
        "ExerciseDates": {"startDate": "2025-01-01", "endDate": "2025-12-31"},
        "DepositDate": "2026-05-15",
    },
    {
        "ReferenceNumber": "2025-000",
        "ModelType": "m02-f",
        "ExerciseDates": {"startDate": "2025-01-01", "endDate": "2025-12-31"},
        "DepositDate": "2026-03-01",
    },
    {
        "ReferenceNumber": "2025-CONS",
        "ModelType": "m120-a",
        "ExerciseDates": {"startDate": "2025-01-01", "endDate": "2025-12-31"},
        "DepositDate": "2026-06-01",
    },
    {
        "ReferenceNumber": "2025-OTHER",
        "ModelType": "m02-o",
        "ExerciseDates": {"startDate": "2025-01-01", "endDate": "2025-12-31"},
        "DepositDate": "2026-06-02",
    },
    {
        "ReferenceNumber": "2024-001",
        "ModelType": "m01-a",
        "ExerciseDates": {"startDate": "2024-01-01", "endDate": "2024-12-31"},
        "DepositDate": "2025-10-01",
    },
    {
        "ReferenceNumber": "2023-001",
        "ModelType": "m07-o",
        "ExerciseDates": {"startDate": "2023-01-01", "endDate": "2023-12-31"},
        "DepositDate": "2024-05-01",
    },
]


def test_nbb_reference_parsing_and_selection():
    refs = kbo_adapter._parse_nbb_references(NBB_REFERENCES)
    selected = kbo_adapter._nbb_select_references(refs)
    assert [(r["year"], r["reference"], r["schema"]) for r in selected] == [
        (2025, "2025-001", "full"),
        (2024, "2024-001", "abbreviated"),
    ]
    # wrapped payloads are accepted too
    wrapped = kbo_adapter._parse_nbb_references({"references": NBB_REFERENCES[:1]})
    assert len(wrapped) == 1 and wrapped[0]["reference"] == "2025-001"
    single = kbo_adapter._parse_nbb_references({"data": NBB_REFERENCES[0]})
    assert len(single) == 1
    assert kbo_adapter._parse_nbb_references("garbage") == []


def test_nbb_number_parsing_and_mapping_never_invents_values():
    assert kbo_adapter._nbb_number("1.234.567,89") == 1234567.89
    assert kbo_adapter._nbb_number("1,234,567.89") == 1234567.89
    assert kbo_adapter._nbb_number(" 1234 ") == 1234
    assert kbo_adapter._nbb_number("") is None
    assert kbo_adapter._nbb_number(None) is None
    assert kbo_adapter._nbb_number("n/a") is None

    body = {
        "EnterpriseName": "Vandermeer HVAC",
        "ReferenceNumber": "2025-001",
        "Rubrics": [
            {"Code": "70", "Value": "10400000", "Period": "N"},
            {"Code": "70", "Value": "9100000", "Period": "NM1"},
            {"Code": "60", "Value": "5200000", "Period": "N"},
            {"Code": "61", "Value": "1300000", "Period": "N"},
            {"Code": "9901", "Value": "1392000", "Period": "N"},
            {"Code": "630", "Value": "116000", "Period": "N"},
            {"Code": "9904", "Value": "962000", "Period": "N"},
            {"Code": "10/15", "Value": "3520000", "Period": "N"},
            {"Code": "20/58", "Value": "6000000", "Period": "N"},
            {"Code": "29/58", "Value": "4250000", "Period": "N"},
            {"Code": "42/48", "Value": "1850000", "Period": "N"},
            {"Code": "17", "Value": "630000", "Period": "N"},
            {"Code": "54/58", "Value": "1140000", "Period": "N"},
            {"Code": "9087", "Value": "18,5", "Period": "N"},
            {"Code": "9999", "Value": "ignored", "Period": "N"},
        ],
    }
    ref = {
        "year": 2025,
        "schema": "full",
        "end_date": "2025-12-31",
        "deposit_date": "2026-05-15",
    }
    mapped = kbo_adapter._map_nbb_accounting_data(body, ref)
    assert mapped == {
        "year": 2025,
        "filing_model": "full",
        "turnover_eur": 10400000.0,
        "gross_margin_eur": 3900000.0,
        "ebitda_eur": None,
        "operating_profit_eur": 1392000.0,
        "depreciation_eur": 116000.0,
        "net_income_eur": 962000.0,
        "equity_eur": 3520000.0,
        "total_assets_eur": 6000000.0,
        "current_assets_eur": 4250000.0,
        "short_term_debt_eur": 1850000.0,
        "long_term_debt_eur": 630000.0,
        "cash_eur": 1140000.0,
        "employees_fte": 18.5,
        "filing_date": "2026-05-15",
        "is_late_filing": False,
    }

    # Missing rubrics stay None; no derived gross margin when components are absent.
    partial = {"Rubrics": [{"Code": "9904", "Value": "-12500", "Period": "N"}]}
    mapped_partial = kbo_adapter._map_nbb_accounting_data(partial, {**ref, "schema": "micro", "year": 2024})
    assert mapped_partial is not None
    assert mapped_partial["net_income_eur"] == -12500.0
    assert mapped_partial["turnover_eur"] is None
    assert mapped_partial["gross_margin_eur"] is None
    assert mapped_partial["equity_eur"] is None
    assert mapped_partial["ebitda_eur"] is None
    assert kbo_adapter._map_nbb_accounting_data({"Rubrics": []}, ref) is None


def test_nbb_late_filing_threshold():
    assert kbo_adapter._nbb_is_late("2024-12-31", "2025-07-31") is False
    assert kbo_adapter._nbb_is_late("2024-12-31", "2025-08-30") is False  # within 30-day margin
    assert kbo_adapter._nbb_is_late("2024-12-31", "2025-08-31") is True
    assert kbo_adapter._nbb_is_late("2024-12-31", "2025-10-01") is True
    assert kbo_adapter._nbb_is_late(None, "2025-10-01") is None


def test_fetch_be_official_calls_kbo_then_nbb_and_finalizes(monkeypatch):
    monkeypatch.setenv("KBO_WS_USERNAME", "u")
    monkeypatch.setenv("KBO_WS_PASSWORD", "p")
    monkeypatch.setenv("NBB_API_KEY", "k")
    monkeypatch.setenv("NBB_API_BASE_URL", "https://ws.example.test")
    calls = []

    def fake_post(url, body, headers, timeout, what):
        calls.append(("POST", url, headers, body[:80]))
        return 200, KBO_SOAP_RESPONSE

    def fake_get(url, headers, timeout, what):
        calls.append(("GET", url, headers, None))
        if url.endswith("/references"):
            assert headers["NBB-CBSO-Subscription-Key"] == "k"
            assert headers["Accept"] == "application/json"
            assert re.match(r"^[0-9a-f-]{36}$", headers["X-Request-Id"])
            return 200, NBB_REFERENCES
        if url == "https://ws.example.test/authentic/deposit/2025-001/accountingData":
            assert headers["Accept"] == "application/x.jsonxbrl"
            return 200, {
                "Rubrics": [
                    {"Code": "70", "Value": "10400000", "Period": "N"},
                    {"Code": "9904", "Value": "962000", "Period": "N"},
                ]
            }
        if url == "https://ws.example.test/authentic/deposit/2024-001/accountingData":
            return 404, None  # old PDF-only filing: skipped
        raise AssertionError(f"unexpected URL {url}")

    monkeypatch.setattr(kbo_adapter, "_http_post_soap", fake_post)
    monkeypatch.setattr(kbo_adapter, "_http_get_json", fake_get)

    company = kbo_adapter._fetch_be_official("0437123471")
    assert company["data_source"] == "be_official"
    assert company["name"] == "Vandermeer HVAC & Installaties BV"
    assert [y["year"] for y in company["financial_years"]] == [2025]
    latest = company["financial_years"][0]
    assert latest["turnover_eur"] == 10400000.0
    assert latest["net_income_eur"] == 962000.0
    assert latest["equity_eur"] is None
    # request ids differ per call
    get_headers = [c[2] for c in calls if c[0] == "GET"]
    assert len({h["X-Request-Id"] for h in get_headers}) == len(get_headers)
    assert any(c[1] == "https://ws.example.test/authentic/legalEntity/0437123471/references" for c in calls if c[0] == "GET")
    assert any(quote("2025-001", safe="") in c[1] for c in calls if c[0] == "GET")


def test_fetch_be_official_requires_credentials(monkeypatch):
    monkeypatch.delenv("KBO_WS_USERNAME", raising=False)
    monkeypatch.setenv("KBO_WS_PASSWORD", "p")
    with pytest.raises(kbo_adapter.ProviderConfigError):
        kbo_adapter._fetch_be_official("0437123471")
    monkeypatch.setenv("KBO_WS_USERNAME", "u")
    monkeypatch.delenv("NBB_API_KEY", raising=False)
    with pytest.raises(kbo_adapter.ProviderConfigError):
        kbo_adapter._fetch_be_official("0437123471")


def test_nbb_401_is_a_config_error_and_empty_references_is_not_fatal(monkeypatch):
    monkeypatch.setenv("KBO_WS_USERNAME", "u")
    monkeypatch.setenv("KBO_WS_PASSWORD", "p")
    monkeypatch.setenv("NBB_API_KEY", "bad")
    monkeypatch.setenv("NBB_API_BASE_URL", "https://ws.example.test")
    monkeypatch.setattr(kbo_adapter, "_http_post_soap", lambda *a, **k: (200, KBO_SOAP_RESPONSE))

    monkeypatch.setattr(kbo_adapter, "_http_get_json", lambda *a, **k: (401, {"error": "unauthorized"}))
    with pytest.raises(kbo_adapter.ProviderConfigError):
        kbo_adapter._fetch_be_official("0437123471")

    monkeypatch.setattr(kbo_adapter, "_http_get_json", lambda *a, **k: (404, None))
    company = kbo_adapter._fetch_be_official("0437123471")
    assert company["financial_years"] == []


def test_deterministic_writer_is_explicit_and_needs_no_llm(monkeypatch):
    company = dict(kbo_adapter._mock_db()["0437123471"])
    metrics = scoring.compute_metrics(company)
    flags = scoring.generate_red_flags(company, metrics)

    monkeypatch.setenv("PUBLIC_REPORT_WRITER", "deterministic")
    monkeypatch.setattr(agents, "route_llm", lambda **kwargs: pytest.fail("LLM must not be called"))
    report = agents.generate_public_ic_report(company, metrics, flags, "nl")
    assert report["_writer"] == "deterministic"
    assert report["_model_tier"] == "deterministic"
    assert report["_mock_mode"] is False
    assert report["verdict_label"] in config.VERDICT_LABELS["nl"]
    assert scoring.validate_report_grounding(report, company, metrics, flags, "nl") == []

    monkeypatch.setenv("PUBLIC_REPORT_WRITER", "llm")
    assert config.public_report_writer() == "llm"


def test_public_config_reports_free_mode_honestly(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("MOCK_MODE", "false")
    monkeypatch.setenv("PUBLIC_DATA_MODE", "live")
    monkeypatch.delenv("STRIPE_SECRET_KEY", raising=False)
    monkeypatch.delenv("STRIPE_SECRET_KEY_FALLBACK", raising=False)
    monkeypatch.setenv("PUBLIC_REPORT_WRITER", "deterministic")
    r = client.get("/api/public/config")
    assert r.status_code == 200
    body = r.json()
    assert body["checkout_mode"] == "free"
    assert body["free_mode"] is True
    assert body["stripe_enabled"] is False
    assert body["mock_mode"] is False
    assert body["mock_public_data"] is False
    assert body["pricing"]["report_eur"] == 0
    assert body["pricing"]["radar_weekly_eur"] == 0
    assert body["pricing"]["radar_custom_eur"] == 0
