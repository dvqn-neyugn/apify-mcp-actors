# SEC EDGAR Form D MCP Server & Zero-Proxy Apify Actors

<!-- Glama MCP Server Badge: uncomment after Glama indexing completes
[![SEC EDGAR Form D MCP server](https://glama.ai/mcp/servers/@dvqn-neyugn/apify-mcp-actors/badge)](https://glama.ai/mcp/servers/@dvqn-neyugn/apify-mcp-actors)
-->

Production-ready, zero-proxy **Model Context Protocol (MCP)** server and **Apify Store Actors** for financial filing intelligence, deterministic invoice reconciliation, and domain security / AI-GEO enrichment.

---

## Live Apify Store Actors

| Actor | Live Apify Store Link | Pricing (Pay-Per-Event) | Capabilities |
|---|---|---|---|
| **SEC EDGAR Form D MCP** | [apify.com/neyugn/sec-edgar-form-d-mcp](https://apify.com/neyugn/sec-edgar-form-d-mcp) | `$0.005`/filing · `$0.002`/MCP call | Live official SEC Form D & D/A XML parser + MCP Server (`stdio` & HTTP `/mcp`) |
| **Structured PDF & HTML Invoice Extractor** | [apify.com/neyugn/structured-pdf-invoice-extractor](https://apify.com/neyugn/structured-pdf-invoice-extractor) | `$0.01`/invoice (`$0` on blank scans) | Pure-Python US/EU invoice extraction, line-item parsing, arithmetic reconciliation & `needsOcr` detection |
| **Domain Intelligence & AI GEO Auditor** | [apify.com/neyugn/domain-intel-geo-auditor](https://apify.com/neyugn/domain-intel-geo-auditor) | `$0.008`/domain | Cloudflare DoH DNS/SPF/DMARC, TLS expiry, HTTP security headers, tech stack, `robots.txt` AI bots & `llms.txt` |

All 3 Actors operate with **zero residential proxies** (direct official APIs, DNS-over-HTTPS, and user-provided documents) under Apify's least-privilege **Limited permissions** model.

---

## SEC EDGAR Form D MCP Server (`sec-edgar-form-d-mcp/`)

### Available MCP Tools
All tools are read-only, idempotent, and expose full MCP tool annotations (`readOnlyHint: true`, `destructiveHint: false`, `idempotentHint: true`, `openWorldHint: true`):

1. **`search_form_d_filings`** — Query live official SEC EDGAR EFTS for Form D & Form D/A filings by date window (`startDate`, `endDate`), full-text `query`, `minAmountSoldUsd`, and `excludePooledFunds` (isolates operating startups from VC/PE funds), then fetch and parse official `primary_doc.xml`.
2. **`parse_form_d_xml`** — Parse any raw SEC EDGAR Form D `primary_doc.xml` document into normalized JSON (issuer identity, funding amounts, `"Indefinite"` / `<yetToOccur>` flags, exemptions, investor counts, executives).

Also implements standard MCP JSON-RPC 2.0 endpoints: `initialize`, `notifications/initialized`, `ping`, `tools/list`, `tools/call`, `resources/list`, and `prompts/list`.

---

## Quick Setup — Claude Desktop, Cursor & VS Code

### Option 1: Local `stdio` Mode (Python)
```bash
cd sec-edgar-form-d-mcp
pip install -r requirements.txt
python3 -m src --stdio
```

**Claude Desktop (`claude_desktop_config.json`):**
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

### Option 2: Docker `stdio` Mode (Glama / Containerized MCP)
```bash
docker build -f sec-edgar-form-d-mcp/Dockerfile.glama -t sec-edgar-form-d-mcp sec-edgar-form-d-mcp
docker run -i --rm -e SEC_USER_AGENT="YourApp/1.0 (your-email@example.com)" sec-edgar-form-d-mcp
```

**Cursor / VS Code (`mcp.json`) with Docker:**
```json
{
  "mcpServers": {
    "sec-edgar-form-d": {
      "command": "docker",
      "args": ["run", "-i", "--rm", "sec-edgar-form-d-mcp"]
    }
  }
}
```

### Option 3: Hosted Remote MCP via Apify Standby (Zero Local Setup)
Connect any HTTP/Streamable MCP client directly to the hosted Apify Actor Standby endpoint using your Apify API token:
- **Apify Store Page:** https://apify.com/neyugn/sec-edgar-form-d-mcp
- **Standby MCP Path:** `POST /mcp` (JSON-RPC 2.0) | `GET /filings` (REST)

**Cursor / VS Code Remote MCP (`mcp.json`):**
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

---

## Running Tests & Schema Validation

```bash
# Run all Actor unit, integration, and MCP stdio/HTTP tests
pytest sec-edgar-form-d-mcp/tests structured-pdf-invoice-extractor/tests domain-intel-geo-auditor/tests

# Validate all 3 Apify Actor manifests and input schemas (PowerShell)
./deploy-apify.ps1 -DryRun
```

---

## License

MIT License — see [LICENSE](./LICENSE).
