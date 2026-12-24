# SEC EDGAR Form D Startup Funding & Private Placement Intelligence (MCP + Batch)

[![dvqn-neyugn/apify-mcp-actors MCP server](https://glama.ai/mcp/servers/dvqn-neyugn/apify-mcp-actors/badges/score.svg)](https://glama.ai/mcp/servers/dvqn-neyugn/apify-mcp-actors)
[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-dvqn-neyugn-apify-mcp-actors-5839edda/badge.svg)](https://www.tensorblock.co/mcp/servers/github-dvqn-neyugn-apify-mcp-actors-5839edda)

Extract clean, structured **US startup funding rounds and private placement disclosures (SEC Form D & Form D/A)** directly from official SEC EDGAR EFTS and `primary_doc.xml` feeds — with **zero residential proxy fees**, deterministic XML parsing, and built-in **Standby Model Context Protocol (MCP)** support for AI agents.

- **1-Click Sample Run (~5s, `$0.051`):** Press **Start** right away with zero date setup — blank dates automatically query the **last 7 UTC days**, with `maxFilings` prefilled to `10` (`$0.005`/filing + `$0.001` run start).
- **Zero Residential Proxy Fees:** Direct requests to official `efts.sec.gov` and `sec.gov` endpoints with SEC-compliant pacing (`<= 7 req/s`) at `256 MB` RAM.
- **Deterministic Official XML Output:** Parses official `primary_doc.xml` directly (no brittle HTML scraping or LLM guesswork), cleanly handling `"Indefinite"` offerings, `<yetToOccur>` first-sale dates, amendments (`D/A`), and VC/PE fund filtering (`excludePooledFunds`).

---

## 1-Click Quick Start

1. **Instant Sample Test (Zero Setup):** Click **Start** in the Apify Console immediately. Leaving `startDate` and `endDate` blank dynamically queries the last 7 UTC days and parses up to `10` live Form D / D-A filings (`~$0.051` total).
2. **Filter Operating Startups Only (`>= $500k` raised):** Paste this JSON into the Input tab or API call to exclude Venture/Hedge/PE pooled funds:

```json
{
  "startDate": "",
  "endDate": "",
  "query": "",
  "forms": ["D", "D/A"],
  "maxFilings": 10,
  "minAmountSoldUsd": 500000,
  "excludePooledFunds": true
}
```

## Sample JSON Output
```json
{
  "accessionNumber": "0001999999-26-000001",
  "cik": "0001999999",
  "formType": "D",
  "schemaVersion": "X0708",
  "fileDate": "2026-12-16",
  "entityName": "Veloce AI Labs Inc.",
  "entityType": "Corporation",
  "jurisdictionOfInc": "DELAWARE",
  "yearOfInc": 2025,
  "withinFiveYears": true,
  "overFiveYears": null,
  "street1": "100 Market St",
  "city": "SAN FRANCISCO",
  "stateOrCountry": "CA",
  "zipCode": "94105",
  "phone": "415-555-0199",
  "industryGroup": "Other Technology",
  "investmentFundType": null,
  "is40Act": null,
  "revenueRange": "$1 - $1,000,000",
  "federalExemptions": ["06b"],
  "isAmendment": false,
  "dateOfFirstSale": null,
  "firstSaleYetToOccur": true,
  "securitiesOffered": ["Equity"],
  "totalOfferingAmountUsd": null,
  "isIndefiniteOffering": true,
  "totalAmountSoldUsd": 2500000.0,
  "totalRemainingUsd": null,
  "isRemainingIndefinite": true,
  "minimumInvestmentUsd": 25000.0,
  "totalInvestors": 14,
  "hasNonAccreditedInvestors": false,
  "executives": [
    {
      "name": "Linh Tran",
      "relationships": ["Executive Officer", "Director"],
      "city": "San Francisco",
      "stateOrCountry": "CA"
    }
  ],
  "xmlUrl": "https://www.sec.gov/Archives/edgar/data/1999999/000199999926000001/primary_doc.xml"
}
```

## Why Use This Actor?
- **Official SEC XML Fidelity:** Parses official `primary_doc.xml` filings directly from `sec.gov` with SEC-compliant pacing (`<= 7 req/s`) and automatic exponential backoff on `429`/`5xx`.
- **Handles Real-World SEC Edge Cases:** Cleanly separates `"Indefinite"` offerings vs fixed dollar targets, `<yetToOccur>` first-sale dates, VC/PE pooled investment funds vs operating startups (`excludePooledFunds`), and amendments (`D/A`).
- **Dual Mode — Batch Dataset + Standby MCP Server:** Run scheduled batch datasets or connect AI agents directly via **Apify Standby** (`POST /mcp` JSON-RPC 2.0 + `GET /filings` REST), or test the open-source MCP tools online via [Glama](https://glama.ai/mcp/servers/dvqn-neyugn/apify-mcp-actors) and [MCP Inspector](https://glama.ai/mcp/inspector).
- **Predictable Low Cost:** Zero residential proxy fees — runs at `256 MB` RAM with transparent Pay-Per-Event billing (`$0.005`/filing).

## Pay-Per-Event Pricing
| Event | Price (USD) | Description |
|---|---:|---|
| `actor-start` | `$0.001` | Batch Actor run start |
| `filing-parsed` | `$0.005` | Per official Form D / D-A XML filing parsed and returned |
| `mcp-tool-call` | `$0.002` | Per successful Standby MCP JSON-RPC tool invocation (`search_form_d_filings`, `parse_form_d_xml`) |

> **Transparent billing:** Batch runs charge `actor-start` (`$0.001`) + `filing-parsed` (`$0.005` × returned filings). Standby MCP `tools/call` charges `mcp-tool-call` (`$0.002`) + `filing-parsed` (`$0.005` × returned filings); validation errors, unknown tools, and MCP notifications are never billed. Standby `GET /filings` charges only `filing-parsed` (`$0.005` × returned filings).

## Claude Desktop, Cursor & n8n Setup

### 1. Cursor / VS Code — Direct Hosted Standby MCP (`.cursor/mcp.json` or `mcp.json`)
Exposes `search_form_d_filings` and `parse_form_d_xml` with read-only MCP tool annotations (`readOnlyHint: true`):

```json
{
  "mcpServers": {
    "sec-edgar-form-d-apify": {
      "url": "https://neyugn--sec-edgar-form-d-mcp.apify.actor/mcp",
      "headers": {
        "Authorization": "Bearer ${APIFY_TOKEN}"
      }
    }
  }
}
```

### 2. Claude Desktop — Hosted Apify MCP or Local `stdio` (`claude_desktop_config.json`)
**Hosted (Zero Local Setup via Apify MCP Server):** Add `https://mcp.apify.com?tools=neyugn/sec-edgar-form-d-mcp` in **Settings → Connectors → Add custom connector** (OAuth), or configure `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "sec-edgar-form-d": {
      "url": "https://mcp.apify.com?tools=neyugn/sec-edgar-form-d-mcp",
      "headers": {
        "Authorization": "Bearer <YOUR_APIFY_TOKEN>"
      }
    }
  }
}
```

**Local Open-Source `stdio` (MIT Repo):** Clone [dvqn-neyugn/apify-mcp-actors](https://github.com/dvqn-neyugn/apify-mcp-actors), install `requirements.txt`, and configure:

```json
{
  "mcpServers": {
    "sec-edgar-form-d": {
      "command": "python3",
      "args": ["-m", "src", "--stdio"],
      "cwd": "/path/to/apify-mcp-actors/sec-edgar-form-d-mcp",
      "env": {
        "SEC_USER_AGENT": "YourApp/1.0 (your-email@example.com)"
      }
    }
  }
}
```

### 3. n8n / Workflow Automation (HTTP Request Node — Synchronous Batch API)
In n8n, add an **HTTP Request** node (`POST`, Authentication: Header Auth `Authorization: Bearer <APIFY_TOKEN>`, Body Content Type: JSON), or test directly with `curl`:

```bash
curl -X POST "https://api.apify.com/v2/acts/neyugn~sec-edgar-form-d-mcp/run-sync-get-dataset-items" \
  -H "Authorization: Bearer $APIFY_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "forms": ["D", "D/A"],
    "maxFilings": 10,
    "minAmountSoldUsd": 500000,
    "excludePooledFunds": true
  }'
```

## Security & Permissions
Built for Apify's least-privilege **Limited permissions** model (compatible with Apify agentic payments and zero residential proxies). Source code is open-source under the MIT License at [github.com/dvqn-neyugn/apify-mcp-actors](https://github.com/dvqn-neyugn/apify-mcp-actors).
