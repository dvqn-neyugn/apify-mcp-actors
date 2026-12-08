# SEC EDGAR Form D Startup Funding & Private Placement Intelligence (MCP + Batch)

Extract clean, structured **US startup funding rounds and private placement disclosures (SEC Form D & Form D/A)** directly from official SEC EDGAR EFTS and `primary_doc.xml` feeds — with **zero proxies**, sub-second parsing, and built-in **Standby Model Context Protocol (MCP)** support for AI agents.

## Why Use This Actor?
- **Official SEC XML Fidelity (No fragile HTML scraping):** Parses official `primary_doc.xml` documents directly from `sec.gov` with SEC-compliant pacing (`<= 7 req/s`) and automatic retry handling.
- **Handles Real-World SEC Edge Cases:** Correctly distinguishes `"Indefinite"` offerings vs fixed dollar targets, `<yetToOccur>` first-sale dates, pooled investment funds vs operating startups, and amendment filings (`D/A`).
- **AI Agent & MCP Ready (Limited Permissions):** Runs in **Apify Standby Mode** with `POST /mcp` (JSON-RPC 2.0 `initialize`, `tools/list`, `tools/call`) and `GET /filings` REST endpoints.
- **Zero Proxy Costs:** Direct official SEC API access = ultra-low compute footprint (`256 MB` RAM) and predictable **Pay-Per-Event** pricing.

## Extracted Fields
Each dataset item includes:
- Company identity: `entityName`, `cik`, `entityType`, `jurisdictionOfInc`, `yearOfInc`, `city`, `stateOrCountry`, `phone`
- Deal & funding telemetry: `totalOfferingAmountUsd`, `isIndefiniteOffering`, `totalAmountSoldUsd`, `totalRemainingUsd`, `minimumInvestmentUsd`, `totalInvestors`, `hasNonAccreditedInvestors`, `federalExemptions` (`506(b)`, `506(c)`, `3C.1`, etc.)
- Classification: `industryGroup`, `investmentFundType`, `revenueRange`, `securitiesOffered`, `isAmendment`, `dateOfFirstSale`
- People: `executives` (name, relationships, city, state) + direct `xmlUrl`

## Pay-Per-Event Pricing
| Event | Price (USD) | Description |
|---|---:|---|
| `actor-start` | `$0.001` | Batch run start |
| `filing-parsed` | `$0.005` | Per official Form D / D-A XML parsed |
| `mcp-tool-call` | `$0.002` | Per Standby MCP JSON-RPC tool invocation |

## Security & Permissions
Designed for Apify's **Limited permissions** model (least-privilege, compatible with Apify AGI agentic payments).
