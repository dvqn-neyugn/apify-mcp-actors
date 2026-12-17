# Domain Intelligence, DNS/TLS Security, Tech Stack & AI-Visibility (GEO) Auditor

All-in-one **zero-proxy** domain enrichment, security posture, and AI-search readiness (GEO) Actor. Audit any list of domains or URLs in a single fast concurrent pass — ideal for B2B lead enrichment, agency prospect audits, and pre-launch checks.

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
- **DNS & Email Authentication (Cloudflare DoH):** `A`, `AAAA`, `MX`, `NS`, `SPF`, and `DMARC` policy (`reject` / `quarantine` / `none`).
- **Live TLS Certificate Telemetry:** Issuer, negotiated TLS protocol (`TLSv1.3`), expiry timestamp, and `daysUntilExpiry`.
- **HTTP Security Headers (`0–100` Score):** HSTS, CSP, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, and `Permissions-Policy`.
- **Tech Stack Fingerprinting:** Cloudflare, Vercel, Netlify, AWS CloudFront, Fastly, Next.js, Nuxt, Shopify, WordPress, Webflow, Stripe, Supabase, PostHog, Plausible, GA/GTM.
- **AI-Visibility / GEO Signals (`aiReadinessScore`):** `robots.txt` per-AI-bot policy (`GPTBot`, `OAI-SearchBot`, `ClaudeBot`, `PerplexityBot`, `Google-Extended`), `sitemap.xml` (filtering HTML soft-404s), `/llms.txt` detection, JSON-LD `@type` schemas, and OpenGraph tags.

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
| `domain-audited` | `$0.008` | Per domain successfully enriched (unreachable/error domains are NOT billed) |

## API & n8n / CRM Enrichment Integration
Call synchronously from n8n (**HTTP Request** node), Zapier, or any CRM webhook to enrich corporate lead domains on arrival:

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
Built for Apify's least-privilege **Limited permissions** model using Cloudflare DNS-over-HTTPS and standard TLS/HTTP probes. Zero residential proxies required.
