# SEC EDGAR Form D Startup Funding & Private Placement Intelligence (MCP + Batch)
[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-dvqn-neyugn-apify-mcp-actors-5839edda/badge.svg)](https://www.tensorblock.co/mcp/servers/github-dvqn-neyugn-apify-mcp-actors-5839edda)


Extract clean, structured **US startup funding rounds and private placement disclosures (SEC Form D & Form D/A)** directly from official SEC EDGAR EFTS and `primary_doc.xml` feeds — with **zero proxies**, deterministic XML parsing, and built-in **Standby Model Context Protocol (MCP)** support for AI agents.

## 1-Click Quick Start

Click **Start** in the Apify Console right away — no date setup required! Leaving `startDate` and `endDate` blank automatically queries the **last 7 UTC days dynamically**, with `maxFilings` prefilled to `10` for a fast (~5s) live run.

### Example Input (Operating Startups Only, Dynamic 7-Day Window)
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
- **Dual Mode — Batch Dataset + Standby MCP Server:** Run scheduled batch datasets or connect AI agents directly via **Apify Standby** (`POST /mcp` JSON-RPC 2.0 + `GET /filings` REST).
- **Zero Proxy Costs:** Official SEC EDGAR APIs only — runs at `256 MB` RAM with transparent Pay-Per-Event billing.

## Pay-Per-Event Pricing
| Event | Price (USD) | Description |
|---|---:|---|
| `actor-start` | `$0.001` | Batch Actor run start |
| `filing-parsed` | `$0.005` | Per official Form D / D-A XML filing parsed |
| `mcp-tool-call` | `$0.002` | Per Standby MCP JSON-RPC tool invocation (`search_form_d_filings`, `parse_form_d_xml`) |

## MCP & n8n Integration

### Remote MCP Client (Cursor / VS Code `mcp.json`)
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

### n8n / REST Synchronous Batch Call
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
Built for Apify's least-privilege **Limited permissions** model (compatible with Apify agentic payments and zero residential proxies).
