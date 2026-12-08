# Track 2 — Zero-Proxy, Agent-Payable Apify MCP & Utility Actors

## Economics & Design Principles
- **Apify PPE Profit Formula:** `profit = (0.8 * revenue) - platform_costs` (on paid Apify users; `$0` on free-plan users).
- **Zero Residential Proxy Cost:** Residential proxies cost `$8/GB` and crush margins. All 3 actors target official public APIs, user-supplied PDFs/URLs, or direct DNS/TLS/HTTP endpoints (`$0` proxy cost, minimal `256–512 MB` RAM).
- **Agent-Payable (`Limited Permissions`):** Configured for Apify's least-privilege `Limited permissions` model so Apify AGI / MCP AI agents can discover, invoke, and pay per event automatically.
- **Cash Cycle Note:** Apify invoices on Day 11 and pays Days 21–25 of the *following* month (45–75 day cash cycle). Track 2 is our compounding passive-income leg paired with faster Track 1 cashflow.

## The 3 Actors
1. **`sec-edgar-form-d-mcp/`** — Live SEC EDGAR Form D & Form D/A Startup Funding & Private Placement Intelligence Actor + Standby MCP JSON-RPC 2.0 Server (`$0.005/filing-parsed`, `$0.002/mcp-tool-call`).
2. **`structured-pdf-invoice-extractor/`** — Deterministic Pure-Python Structured PDF & HTML Invoice Extractor with Line-Item Extraction & Tax/Subtotal/Total Arithmetic Reconciliation (`$0.01/invoice-extracted`).
3. **`domain-intel-geo-auditor/`** — Zero-Proxy Domain Intelligence, DNS/SPF/DMARC, TLS Expiry, Tech Stack & AI-Visibility / GEO (`robots.txt` AI bots, `llms.txt`, `sitemap.xml`, JSON-LD) Auditor (`$0.008/domain-audited`).

## Deployment (After HITL `APIFY_TOKEN` Setup)
```powershell
$env:APIFY_TOKEN = "apify_api_..."
.\deploy-apify.ps1
```
