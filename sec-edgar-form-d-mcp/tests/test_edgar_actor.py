from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

ACTOR_ROOT = Path(__file__).resolve().parents[1]
for _mod in [m for m in list(sys.modules) if m == "src" or m.startswith("src.")]:
    del sys.modules[_mod]
sys.path.insert(0, str(ACTOR_ROOT))

from src.edgar_client import SecEdgarClient, build_primary_xml_url, parse_form_d_xml
from src.mcp_server import create_mcp_app


SAMPLE_XML = """<?xml version="1.0"?>
<edgarSubmission>
  <schemaVersion>X0708</schemaVersion>
  <submissionType>D</submissionType>
  <primaryIssuer>
    <cik>0001999999</cik>
    <entityName>Veloce AI Labs Inc.</entityName>
    <issuerAddress>
      <street1>100 Market St</street1>
      <city>SAN FRANCISCO</city>
      <stateOrCountry>CA</stateOrCountry>
      <zipCode>94105</zipCode>
    </issuerAddress>
    <issuerPhoneNumber>415-555-0199</issuerPhoneNumber>
    <jurisdictionOfInc>DELAWARE</jurisdictionOfInc>
    <entityType>Corporation</entityType>
    <yearOfInc>
      <withinFiveYears>true</withinFiveYears>
      <value>2025</value>
    </yearOfInc>
  </primaryIssuer>
  <relatedPersonsList>
    <relatedPersonInfo>
      <relatedPersonName>
        <firstName>Linh</firstName>
        <lastName>Tran</lastName>
      </relatedPersonName>
      <relatedPersonAddress>
        <city>San Francisco</city>
        <stateOrCountry>CA</stateOrCountry>
      </relatedPersonAddress>
      <relatedPersonRelationshipList>
        <relationship>Executive Officer</relationship>
        <relationship>Director</relationship>
      </relatedPersonRelationshipList>
    </relatedPersonInfo>
  </relatedPersonsList>
  <offeringData>
    <industryGroup>
      <industryGroupType>Other Technology</industryGroupType>
    </industryGroup>
    <issuerSize>
      <revenueRange>$1 - $1,000,000</revenueRange>
    </issuerSize>
    <federalExemptionsExclusions>
      <item>06b</item>
    </federalExemptionsExclusions>
    <typeOfFiling>
      <newOrAmendment><isAmendment>false</isAmendment></newOrAmendment>
      <dateOfFirstSale><yetToOccur>true</yetToOccur></dateOfFirstSale>
    </typeOfFiling>
    <typesOfSecuritiesOffered>
      <isEquityType>true</isEquityType>
    </typesOfSecuritiesOffered>
    <minimumInvestmentAccepted>25000</minimumInvestmentAccepted>
    <offeringSalesAmounts>
      <totalOfferingAmount>Indefinite</totalOfferingAmount>
      <totalAmountSold>2500000</totalAmountSold>
      <totalRemaining>Indefinite</totalRemaining>
    </offeringSalesAmounts>
    <investors>
      <hasNonAccreditedInvestors>false</hasNonAccreditedInvestors>
      <totalNumberAlreadyInvested>14</totalNumberAlreadyInvested>
    </investors>
  </offeringData>
</edgarSubmission>
"""


def test_parse_form_d_xml_indefinite_and_yet_to_occur() -> None:
    parsed = parse_form_d_xml(SAMPLE_XML, accession_number="0001999999-26-000001", file_date="2026-12-07")
    assert parsed["entityName"] == "Veloce AI Labs Inc."
    assert parsed["industryGroup"] == "Other Technology"
    assert parsed["isIndefiniteOffering"] is True
    assert parsed["totalOfferingAmountUsd"] is None
    assert parsed["totalAmountSoldUsd"] == 2500000.0
    assert parsed["totalInvestors"] == 14
    assert parsed["firstSaleYetToOccur"] is True
    assert parsed["securitiesOffered"] == ["Equity"]
    assert parsed["executives"][0]["name"] == "Linh Tran"


def test_build_primary_xml_url_strips_leading_zeros() -> None:
    url = build_primary_xml_url("0002168986", "0002168986-26-000001")
    assert url == "https://www.sec.gov/Archives/edgar/data/2168986/000216898626000001/primary_doc.xml"


def test_mcp_server_readiness_and_jsonrpc_charging() -> None:
    charged: list[tuple[str, int, str | None]] = []

    async def fake_charge(event_name: str, count: int, request_id: str | None = None) -> None:
        charged.append((event_name, count, request_id))

    app = create_mcp_app(charge_fn=fake_charge)
    client = TestClient(app)

    r_probe = client.get("/", headers={"x-apify-container-server-readiness-probe": "1"})
    assert r_probe.status_code == 200
    assert r_probe.json()["readinessProbe"] is True

    r_init = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert r_init.json()["result"]["serverInfo"]["name"] == "sec-edgar-form-d-mcp"

    # Standard MCP notification must return 202 Accepted without error or billing
    r_notif = client.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"})
    assert r_notif.status_code == 202

    r_ping = client.post("/mcp", json={"jsonrpc": "2.0", "id": 10, "method": "ping"})
    assert r_ping.status_code == 200
    assert r_ping.json()["result"] == {}

    # Malformed JSON returns JSON-RPC -32700 parse error without charging
    r_bad_json = client.post("/mcp", content=b"{not-json", headers={"Content-Type": "application/json"})
    assert r_bad_json.status_code == 400
    assert r_bad_json.json()["error"]["code"] == -32700

    # Unknown tool & malformed XML must NOT bill the caller
    r_unknown = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 11, "method": "tools/call", "params": {"name": "no_such_tool", "arguments": {}}},
    )
    assert r_unknown.json()["error"]["code"] == -32601
    r_bad_xml = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 12, "method": "tools/call", "params": {"name": "parse_form_d_xml", "arguments": {"xml": "<broken"}}},
    )
    assert r_bad_xml.json()["error"]["code"] == -32602
    assert charged == []

    r_list = client.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    tool_names = [t["name"] for t in r_list.json()["result"]["tools"]]
    assert "search_form_d_filings" in tool_names
    assert "parse_form_d_xml" in tool_names

    r_call = client.post(
        "/mcp",
        headers={"x-actor-request-id": "req-abc-123"},
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "parse_form_d_xml", "arguments": {"xml": SAMPLE_XML}},
        },
    )
    payload = json.loads(r_call.json()["result"]["content"][0]["text"])
    assert payload["entityName"] == "Veloce AI Labs Inc."
    assert ("mcp-tool-call", 1, "req-abc-123") in charged
    assert ("filing-parsed", 1, "req-abc-123") in charged


def test_live_sec_edgar_fetch_and_save_sample() -> None:
    client = SecEdgarClient(user_agent="MoniVerificationBot/1.0 (neyugn.q@proton.me)")
    result = asyncio.run(
        client.search_and_parse_form_d(
            start_date="2026-12-01",
            end_date="2026-12-08",
            max_filings=3,
        )
    )
    assert result["totalMatchingInEdgar"] > 0
    assert len(result["filings"]) == 3
    for filing in result["filings"]:
        assert filing["entityName"]
        assert filing["cik"]
        assert filing["xmlUrl"].startswith("https://www.sec.gov/Archives/edgar/data/")

    out_path = ACTOR_ROOT / "sample_output" / "live_form_d_sample.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
