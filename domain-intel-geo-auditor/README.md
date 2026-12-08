# Domain Intelligence, DNS/TLS Security, Tech Stack & AI-Visibility (GEO) Auditor

All-in-one **zero-proxy** domain enrichment and AI-search readiness (GEO) Actor. In a single fast pass per domain, extract:
- **DNS & Email Auth:** `A`, `AAAA`, `MX`, `NS`, `SPF`, and `DMARC` policy (`reject` / `quarantine` / `none`).
- **Live TLS Certificate Telemetry:** Issuer, protocol version, expiry date, and `daysUntilExpiry`.
- **HTTP Security Headers:** HSTS, CSP, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy` + score (`0–100`).
- **Tech Stack Fingerprinting:** Cloudflare, Vercel, Netlify, AWS CloudFront, Fastly, Next.js, Nuxt, Shopify, WordPress, Webflow, Stripe, Supabase, PostHog, Plausible, GA/GTM.
- **AI-Visibility / GEO Signals:** `robots.txt` per-AI-bot rules (`GPTBot`, `OAI-SearchBot`, `ClaudeBot`, `PerplexityBot`, `Google-Extended`), `sitemap.xml` (with soft-404 HTML filtering), `/llms.txt` detection, JSON-LD `@type` schemas, OpenGraph, and composite `aiReadinessScore`.

## Pay-Per-Event Pricing (`Limited permissions`)
| Event | Price (USD) | Description |
|---|---:|---|
| `actor-start` | `$0.001` | Actor run start |
| `domain-audited` | `$0.008` | Per domain successfully enriched (errors are NOT billed) |
