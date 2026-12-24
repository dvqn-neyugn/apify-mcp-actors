# Domain Intelligence, DNS/TLS Security, Tech Stack & AI-Visibility (GEO) Auditor

All-in-one **zero-proxy** domain enrichment, security posture, and AI-search readiness (GEO) Actor. Audit any list of domains or URLs in a single fast concurrent pass — ideal for B2B lead enrichment, agency prospect audits, and pre-launch compliance checks.

- **1-Click Sample Run (`$0.017`):** Press **Start** in the Apify Console to audit the 2 prefilled sample domains (`example.com`, `cloudflare.com`) immediately (`$0.008`/domain + `$0.001` run start).
- **Zero Residential Proxy Fees:** Uses Cloudflare DNS-over-HTTPS (with `dnspython` fallback), direct TLS certificate handshakes, and lightweight HTTP probes at `256 MB` RAM.
- **Deterministic Structured Output & Fair Billing:** Repeatable JSON schema with 0–100 security & AI-GEO scores and soft-404 HTML filtering. Unreachable or errored domains incur **`$0` audit fee**.

---

## 1-Click Quick Start

Click **Start** in the Apify Console to audit the prefilled sample domains (`example.com` and `cloudflare.com`) immediately and inspect full DNS, TLS, HTTP security header, tech stack, and AI-GEO visibility telemetry.

### Example Input
```json
{
  "domains": [
    "example.com",
    "cloudflare.com"
  ],
  "concurrency": 5,
  "timeoutSeconds": 10
}
```

## What Each Audit Extracts
- **DNS & Email Authentication (Cloudflare DoH + `dnspython` fallback):** `A`, `AAAA`, `MX`, `NS`, `SPF`, and `DMARC` policy (`reject` / `quarantine` / `none`).
- **Live TLS Certificate Telemetry:** Issuer, subject common name, negotiated TLS protocol (`TLSv1.3`), expiry timestamp, and `daysUntilExpiry`.
- **HTTP Security Headers (`0–100` Score):** Checks 6 core headers — `Strict-Transport-Security`, `Content-Security-Policy`, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, and `Permissions-Policy`.
- **Tech Stack Fingerprinting:** Detects Cloudflare, Vercel, Netlify, AWS CloudFront, Fastly, Nginx, GitHub Pages, Next.js, Nuxt, WordPress, Shopify, Webflow, Astro, Stripe, Supabase, Google Analytics / GTM, Plausible Analytics, and PostHog.
- **AI-Visibility / GEO Signals (`aiReadinessScore` `0–100`):** Evaluates `robots.txt` (+15) with per-AI-bot policy (`GPTBot`, `OAI-SearchBot`, `ClaudeBot`, `PerplexityBot`, `Google-Extended`), `sitemap.xml` (+20), `/llms.txt` (+25, with byte size), meta description (+15), OpenGraph tags (+10), and JSON-LD `@type` schemas (+15) — filtering out soft-404 HTML pages masquerading as `robots.txt`, `sitemap.xml`, or `llms.txt`.

## Sample JSON Output
```json
{
  "domain": "cloudflare.com",
  "status": "ok",
  "httpError": null,
  "finalUrl": "https://www.cloudflare.com/",
  "httpStatus": 200,
  "responseTimeMs": 420,
  "dns": {
    "resolver": "cloudflare-doh",
    "a": ["104.16.132.229", "104.16.133.229"],
    "aaaa": ["2606:4700::6810:85e5", "2606:4700::6810:84e5"],
    "mx": ["5 mxa-canary.global.inbound.cf-emailsecurity.net."],
    "ns": ["ns3.cloudflare.com.", "ns4.cloudflare.com."],
    "hasSpf": true,
    "spfRecord": "v=spf1 ip4:199.15.212.0/22 include:_spf.google.com -all",
    "hasDmarc": true,
    "dmarcPolicy": "reject",
    "dmarcRecord": "v=DMARC1; p=reject; sp=reject; pct=100"
  },
  "tls": {
    "valid": true,
    "protocol": "TLSv1.3",
    "issuer": "Google Trust Services",
    "subjectCommonName": "cloudflare.com",
    "notAfter": "Feb  1 23:47:08 2027 GMT",
    "daysUntilExpiry": 46
  },
  "securityHeaders": {
    "score": 100,
    "present": {
      "strict-transport-security": "max-age=31536000; includeSubDomains",
      "content-security-policy": "default-src 'self'; upgrade-insecure-requests",
      "x-content-type-options": "nosniff",
      "x-frame-options": "SAMEORIGIN",
      "referrer-policy": "strict-origin-when-cross-origin",
      "permissions-policy": "geolocation=(), camera=(), microphone=()"
    },
    "missing": []
  },
  "techStack": ["Cloudflare", "Astro", "Google Analytics / GTM"],
  "geoAiVisibility": {
    "aiReadinessScore": 100,
    "hasRobotsTxt": true,
    "hasSitemapXml": true,
    "hasLlmsTxt": true,
    "llmsTxtBytes": 17173,
    "aiBotPolicy": {
      "GPTBot": "allowed",
      "OAI-SearchBot": "allowed",
      "ClaudeBot": "allowed",
      "PerplexityBot": "allowed",
      "Google-Extended": "allowed"
    },
    "title": "Cloudflare: Build for the agent era",
    "hasMetaDescription": true,
    "canonicalUrl": "https://www.cloudflare.com/",
    "hasOpenGraph": true,
    "jsonLdSchemaTypes": ["Organization", "WebSite", "WebPage"]
  }
}
```

## Pay-Per-Event Pricing
| Event | Price (USD) | Description |
|---|---:|---|
| `actor-start` | `$0.001` | Flat start fee per Actor run |
| `domain-audited` | `$0.008` | Per domain successfully enriched (`status: "ok"`; unreachable/error domains are NOT billed) |

## Claude Desktop, Cursor & n8n Setup

### 1. Claude Desktop & Cursor (via Apify Official MCP Server)
Connect this Actor as an MCP tool in **Claude Desktop** (**Settings → Connectors → Add custom connector** with `https://mcp.apify.com?tools=neyugn/domain-intel-geo-auditor`) or add to `claude_desktop_config.json` / `.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "apify-domain-auditor": {
      "url": "https://mcp.apify.com?tools=neyugn/domain-intel-geo-auditor",
      "headers": {
        "Authorization": "Bearer <YOUR_APIFY_TOKEN>"
      }
    }
  }
}
```

### 2. n8n / CRM Enrichment Webhook (HTTP Request Node — Synchronous Batch API)
In n8n, add an **HTTP Request** node (`POST`, Header Auth `Authorization: Bearer <APIFY_TOKEN>`, Body: JSON) to enrich incoming prospect domains synchronously, or test directly with `curl`:

```bash
curl -X POST "https://api.apify.com/v2/acts/neyugn~domain-intel-geo-auditor/run-sync-get-dataset-items" \
  -H "Authorization: Bearer $APIFY_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "domains": ["cloudflare.com"],
    "concurrency": 5,
    "timeoutSeconds": 10
  }'
```

## Security & Permissions
Built for Apify's least-privilege **Limited permissions** model using Cloudflare DNS-over-HTTPS and standard TLS/HTTP probes. Input validation strictly blocks non-HTTP(S) schemes, raw IP addresses, `localhost`, and `.localhost`/`.local`/`.internal`/`.arpa` hostnames. Zero residential proxies required. Source code is open-source under the MIT License at [github.com/dvqn-neyugn/apify-mcp-actors](https://github.com/dvqn-neyugn/apify-mcp-actors).
