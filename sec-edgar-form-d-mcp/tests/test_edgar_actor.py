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
from src.main import run_batch_actor
from src.mcp_server import create_mcp_app, dispatch_mcp_message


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


def test_mcp_http_resources_prompts_and_tool_annotations() -> None:
    app = create_mcp_app()
    client = TestClient(app)

    r_init = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert r_init.status_code == 200
    caps = r_init.json()["result"]["capabilities"]
    assert "tools" in caps and "resources" in caps and "prompts" in caps

    r_tools = client.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    tools = r_tools.json()["result"]["tools"]
    assert len(tools) == 2
    for tool in tools:
        ann = tool["annotations"]
        assert ann == {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": True,
        }
        for prop_name, prop_def in tool["inputSchema"]["properties"].items():
            assert prop_def.get("description"), f"Missing description on {tool['name']}.{prop_name}"

    r_res = client.post("/mcp", json={"jsonrpc": "2.0", "id": 3, "method": "resources/list"})
    assert r_res.status_code == 200
    assert r_res.json()["result"] == {"resources": []}

    r_res_tpl = client.post("/mcp", json={"jsonrpc": "2.0", "id": 31, "method": "resources/templates/list"})
    assert r_res_tpl.status_code == 200
    assert r_res_tpl.json()["result"] == {"resourceTemplates": []}

    r_prompts = client.post("/mcp", json={"jsonrpc": "2.0", "id": 4, "method": "prompts/list"})
    assert r_prompts.status_code == 200
    assert r_prompts.json()["result"] == {"prompts": []}

    # Protocol version negotiation + generic JSON-RPC notifications without "id"
    r_init_2025 = client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 41, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}},
    )
    assert r_init_2025.json()["result"]["protocolVersion"] == "2025-03-26"

    r_generic_notif = client.post("/mcp", json={"jsonrpc": "2.0", "method": "cancelled"})
    assert r_generic_notif.status_code == 202
    assert r_generic_notif.content == b""

    # Reject NaN/Inf/non-integer/string-bool arguments cleanly with -32602 without hitting SEC EDGAR
    for bad_args in (
        {"minAmountSoldUsd": "nan"},
        {"minAmountSoldUsd": "inf"},
        {"maxFilings": 1.5},
        {"excludePooledFunds": "false"},
    ):
        r_bad = client.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 50,
                "method": "tools/call",
                "params": {"name": "search_form_d_filings", "arguments": bad_args},
            },
        )
        assert r_bad.status_code == 200
        assert r_bad.json()["error"]["code"] == -32602, f"Expected -32602 for {bad_args}, got {r_bad.json()}"


def test_mcp_stdio_end_to_end_and_stdout_purity() -> None:
    import os
    import subprocess

    utf8_xml = SAMPLE_XML.replace("Veloce AI Labs Inc.", "Caf\u00e9 \u2014 Ti\u1ebfng Vi\u1ec7t AI")
    messages = [
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}),
        json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
        json.dumps({"jsonrpc": "2.0", "method": "cancelled"}),  # generic notification (no id -> zero stdout)
        "",  # blank line ignored
        json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping"}),
        json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/list"}),
        json.dumps({"jsonrpc": "2.0", "id": 4, "method": "resources/list"}),
        json.dumps({"jsonrpc": "2.0", "id": 40, "method": "resources/templates/list"}),
        json.dumps({"jsonrpc": "2.0", "id": 5, "method": "prompts/list"}),
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {"name": "parse_form_d_xml", "arguments": {"xml": utf8_xml}},
            },
            ensure_ascii=False,
        ),
        "{not-valid-json",
        json.dumps([]),
        json.dumps({"jsonrpc": "2.0", "id": 7, "method": "unknown/method"}),
    ]
    stdin_bytes = ("\n".join(messages) + "\n").encode("utf-8")
    env = {**os.environ, "PYTHONUTF8": "0"}

    proc = subprocess.run(
        [sys.executable, "-m", "src", "--stdio"],
        cwd=str(ACTOR_ROOT),
        input=stdin_bytes,
        env=env,
        capture_output=True,
        timeout=20,
        check=False,
    )
    assert proc.returncode == 0, f"stdio exited with {proc.returncode}; stderr={proc.stderr!r}"

    # Strict stdout purity: EVERY line emitted to stdout must be a valid JSON-RPC 2.0 frame,
    # and notifications + blank lines must emit ZERO lines.
    raw_lines = proc.stdout.decode("utf-8").splitlines()
    assert len(raw_lines) == 10, f"Expected exactly 10 JSON-RPC response lines, got {len(raw_lines)}: {raw_lines!r}"

    frames = [json.loads(line) for line in raw_lines]
    for frame in frames:
        assert isinstance(frame, dict)
        assert frame.get("jsonrpc") == "2.0"

    assert frames[0]["id"] == 1
    assert frames[0]["result"]["protocolVersion"] == "2025-03-26"
    assert frames[0]["result"]["serverInfo"]["name"] == "sec-edgar-form-d-mcp"

    assert frames[1]["id"] == 2
    assert frames[1]["result"] == {}

    assert frames[2]["id"] == 3
    tools = frames[2]["result"]["tools"]
    assert {t["name"] for t in tools} == {"search_form_d_filings", "parse_form_d_xml"}
    assert all(t["annotations"]["readOnlyHint"] is True for t in tools)

    assert frames[3]["id"] == 4
    assert frames[3]["result"] == {"resources": []}

    assert frames[4]["id"] == 40
    assert frames[4]["result"] == {"resourceTemplates": []}

    assert frames[5]["id"] == 5
    assert frames[5]["result"] == {"prompts": []}

    assert frames[6]["id"] == 6
    parsed_filing = json.loads(frames[6]["result"]["content"][0]["text"])
    assert parsed_filing["entityName"] == "Caf\u00e9 \u2014 Ti\u1ebfng Vi\u1ec7t AI"

    assert frames[7]["id"] is None
    assert frames[7]["error"]["code"] == -32700

    assert frames[8]["id"] is None
    assert frames[8]["error"]["code"] == -32600

    assert frames[9]["id"] == 7
    assert frames[9]["error"]["code"] == -32601


def test_glama_repo_files_and_schema() -> None:
    repo_root = ACTOR_ROOT.parent
    glama_json = json.loads((repo_root / "glama.json").read_text(encoding="utf-8"))
    assert set(glama_json.keys()) == {"$schema", "maintainers"}
    assert glama_json["$schema"] == "https://glama.ai/mcp/schemas/server.json"
    assert glama_json["maintainers"] == ["dvqn-neyugn"]
    assert "MIT License" in (repo_root / "LICENSE").read_text(encoding="utf-8")
    dockerfile_glama = (ACTOR_ROOT / "Dockerfile.glama").read_text(encoding="utf-8")
    assert "python:3.12-slim" in dockerfile_glama
    assert '"--stdio"' in dockerfile_glama
    assert "USER appuser" in dockerfile_glama
    # Ensure Apify Dockerfile remains intact
    dockerfile_apify = (ACTOR_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "apify/actor-python:3.12" in dockerfile_apify


def test_empty_dates_dynamically_resolve_last_7_utc_days_and_schema_has_no_stale_prefill() -> None:
    from datetime import datetime, timedelta, timezone

    schema = json.loads((ACTOR_ROOT / ".actor" / "input_schema.json").read_text(encoding="utf-8"))
    props = schema["properties"]
    assert "prefill" not in props["startDate"], "startDate must not contain stale hardcoded prefill"
    assert "prefill" not in props["endDate"], "endDate must not contain stale hardcoded prefill"
    assert props["maxFilings"]["prefill"] == 10

    captured_params: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if "search-index" in str(request.url):
            captured_params.append(dict(request.url.params))
            return httpx.Response(
                200,
                json={
                    "hits": {
                        "total": {"value": 1},
                        "hits": [
                            {
                                "_id": "0001999999-26-000001:primary_doc.xml",
                                "_source": {
                                    "ciks": ["0001999999"],
                                    "adsh": "0001999999-26-000001",
                                    "file_date": "2026-12-17",
                                },
                            }
                        ],
                    }
                },
            )
        return httpx.Response(200, text=SAMPLE_XML)

    mock_client = SecEdgarClient(
        user_agent="TestBot/1.0 (test@example.com)",
        min_request_interval=0.0,
        transport=httpx.MockTransport(handler),
    )

    today_utc = datetime.now(timezone.utc).date()
    expected_start = (today_utc - timedelta(days=7)).isoformat()
    expected_end = today_utc.isoformat()

    # Empty string startDate / endDate via run_batch_actor must dynamically resolve to [today - 7d, today] UTC
    res_empty = asyncio.run(
        run_batch_actor(
            {"startDate": "", "endDate": "", "maxFilings": 10},
            client=mock_client,
        )
    )
    assert res_empty["startDate"] == expected_start
    assert res_empty["endDate"] == expected_end
    assert captured_params[-1]["startdt"] == expected_start
    assert captured_params[-1]["enddt"] == expected_end
    assert res_empty["returnedCount"] == 1

    # Whitespace-only strings and None must also resolve identically
    res_ws = asyncio.run(
        mock_client.search_and_parse_form_d(start_date="   ", end_date=None, max_filings=1)
    )
    assert res_ws["startDate"] == expected_start
    assert res_ws["endDate"] == expected_end
    assert captured_params[-1]["startdt"] == expected_start
    assert captured_params[-1]["enddt"] == expected_end

    # Explicit historical endDate with blank startDate must anchor 7 days before endDate (never inverted!)
    res_hist = asyncio.run(
        mock_client.search_and_parse_form_d(start_date="", end_date="2026-01-15", max_filings=1)
    )
    assert res_hist["startDate"] == "2026-01-08"
    assert res_hist["endDate"] == "2026-01-15"
    assert captured_params[-1]["startdt"] == "2026-01-08"
    assert captured_params[-1]["enddt"] == "2026-01-15"

    # Empty/null numeric batch fields must fall back cleanly instead of crashing
    for edge_payload in (
        {"startDate": "", "endDate": "", "maxFilings": None, "maxResults": None},
        {"startDate": "", "endDate": "", "maxFilings": "", "minAmountSoldUsd": ""},
    ):
        edge_res = asyncio.run(run_batch_actor(edge_payload, client=mock_client))
        assert edge_res["startDate"] == expected_start
        assert edge_res["endDate"] == expected_end
        assert edge_res["returnedCount"] == 1

    # MCP tools/call with explicit JSON nulls on optional params must not leak literal "None" or error out
    mcp_resp, mcp_status = asyncio.run(
        dispatch_mcp_message(
            {
                "jsonrpc": "2.0",
                "id": 99,
                "method": "tools/call",
                "params": {
                    "name": "search_form_d_filings",
                    "arguments": {
                        "startDate": "",
                        "endDate": "",
                        "query": None,
                        "maxFilings": None,
                        "minAmountSoldUsd": None,
                        "excludePooledFunds": None,
                    },
                },
            },
            edgar=mock_client,
        )
    )
    assert mcp_status == 200
    assert mcp_resp is not None and "error" not in mcp_resp
    assert "q" not in captured_params[-1], f"query=None must not send q='None': {captured_params[-1]}"

    xml_resp, xml_status = asyncio.run(
        dispatch_mcp_message(
            {
                "jsonrpc": "2.0",
                "id": 100,
                "method": "tools/call",
                "params": {
                    "name": "parse_form_d_xml",
                    "arguments": {"xml": SAMPLE_XML, "accessionNumber": None, "fileDate": None},
                },
            },
            edgar=mock_client,
        )
    )
    assert xml_status == 200
    parsed_xml = json.loads(xml_resp["result"]["content"][0]["text"])
    assert parsed_xml["accessionNumber"] == ""
    assert parsed_xml["fileDate"] == ""



