"""Zero-proxy Domain Intelligence, DNS/TLS Security, Tech Stack & AI-Visibility (GEO) Auditor."""

from __future__ import annotations

import asyncio
import ipaddress
import json
import re
import socket
import ssl
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

import dns.resolver
import httpx
from bs4 import BeautifulSoup


SECURITY_HEADERS = [
    "strict-transport-security",
    "content-security-policy",
    "x-content-type-options",
    "x-frame-options",
    "referrer-policy",
    "permissions-policy",
]

AI_BOTS = ["GPTBot", "OAI-SearchBot", "ClaudeBot", "PerplexityBot", "Google-Extended"]
HOSTNAME_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$")


def normalize_domain(raw: str) -> str:
    candidate = raw.strip()
    if "://" not in candidate:
        candidate = f"https://{candidate}"
    parsed = urlparse(candidate)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError(f"Unsupported URL scheme: {parsed.scheme}")
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host or "." not in host:
        raise ValueError(f"Invalid domain: {raw}")
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal", ".arpa")):
        raise ValueError(f"Blocked internal domain: {host}")
    try:
        ipaddress.ip_address(host)
        raise ValueError(f"IP addresses are not permitted (public domain required): {host}")
    except ValueError as exc:
        if "not permitted" in str(exc):
            raise
    if not HOSTNAME_RE.match(host):
        raise ValueError(f"Invalid public domain hostname: {host}")
    return host


DOH_ENDPOINT = "https://cloudflare-dns.com/dns-query"


async def inspect_dns_async(domain: str, timeout: float = 5.0) -> dict[str, Any]:
    """Query DNS via Cloudflare DoH (firewall-resilient, concurrent) with dnspython fallback."""

    async def _doh_query(client: httpx.AsyncClient, name: str, rtype: str) -> list[str]:
        try:
            r = await client.get(
                DOH_ENDPOINT,
                params={"name": name, "type": rtype},
                headers={"Accept": "application/dns-json"},
            )
            if r.status_code != 200:
                return []
            answers = r.json().get("Answer") or []
            return [str(a.get("data", "")).strip('"') for a in answers if a.get("data")]
        except Exception:  # noqa: BLE001
            return []

    async with httpx.AsyncClient(timeout=timeout) as client:
        a_records, aaaa_records, mx_records, ns_records, txt_records, dmarc_records = await asyncio.gather(
            _doh_query(client, domain, "A"),
            _doh_query(client, domain, "AAAA"),
            _doh_query(client, domain, "MX"),
            _doh_query(client, domain, "NS"),
            _doh_query(client, domain, "TXT"),
            _doh_query(client, f"_dmarc.{domain}", "TXT"),
        )

    # Fallback to dnspython UDP/1.1.1.1 only if DoH yielded nothing for A/NS/TXT
    if not a_records and not ns_records and not txt_records:
        return await asyncio.to_thread(inspect_dns, domain, min(timeout, 3.0))

    spf_record = next((t for t in txt_records if "v=spf1" in t.lower()), None)
    dmarc_record = next((t for t in dmarc_records if "v=dmarc1" in t.lower()), None)

    dmarc_policy = None
    if dmarc_record:
        m = re.search(r"\bp=([a-z]+)", dmarc_record, flags=re.IGNORECASE)
        if m:
            dmarc_policy = m.group(1).lower()

    return {
        "resolver": "cloudflare-doh",
        "a": a_records,
        "aaaa": aaaa_records,
        "mx": mx_records,
        "ns": ns_records,
        "hasSpf": bool(spf_record),
        "spfRecord": spf_record,
        "hasDmarc": bool(dmarc_record),
        "dmarcPolicy": dmarc_policy,
        "dmarcRecord": dmarc_record,
    }


def inspect_dns(domain: str, timeout: float = 4.0) -> dict[str, Any]:
    resolver = dns.resolver.Resolver(configure=False)
    resolver.nameservers = ["1.1.1.1", "8.8.8.8"]
    resolver.lifetime = timeout

    def _query(name: str, rtype: str) -> list[str]:
        try:
            answers = resolver.resolve(name, rtype, lifetime=timeout)
            return [str(r).strip('"') for r in answers]
        except Exception:  # noqa: BLE001
            return []

    a_records = _query(domain, "A")
    aaaa_records = _query(domain, "AAAA")
    mx_records = _query(domain, "MX")
    ns_records = _query(domain, "NS")
    txt_records = _query(domain, "TXT")
    dmarc_records = _query(f"_dmarc.{domain}", "TXT")

    spf_record = next((t for t in txt_records if "v=spf1" in t.lower()), None)
    dmarc_record = next((t for t in dmarc_records if "v=dmarc1" in t.lower()), None)

    dmarc_policy = None
    if dmarc_record:
        m = re.search(r"\bp=([a-z]+)", dmarc_record, flags=re.IGNORECASE)
        if m:
            dmarc_policy = m.group(1).lower()

    return {
        "resolver": "dnspython",
        "a": a_records,
        "aaaa": aaaa_records,
        "mx": mx_records,
        "ns": ns_records,
        "hasSpf": bool(spf_record),
        "spfRecord": spf_record,
        "hasDmarc": bool(dmarc_record),
        "dmarcPolicy": dmarc_policy,
        "dmarcRecord": dmarc_record,
    }


def inspect_tls(domain: str, timeout: float = 5.0) -> dict[str, Any]:
    ctx = ssl.create_default_context()
    try:
        with socket.create_connection((domain, 443), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=domain) as ssock:
                cert = ssock.getpeercert()
                protocol = ssock.version()
        not_after_raw = cert.get("notAfter") if cert else None
        days_remaining = None
        if not_after_raw:
            exp_dt = datetime.strptime(not_after_raw, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
            days_remaining = (exp_dt - datetime.now(timezone.utc)).days

        issuer_parts = dict(x[0] for x in (cert.get("issuer") or [])) if cert else {}
        subject_parts = dict(x[0] for x in (cert.get("subject") or [])) if cert else {}
        return {
            "valid": True,
            "protocol": protocol,
            "issuer": issuer_parts.get("organizationName") or issuer_parts.get("commonName"),
            "subjectCommonName": subject_parts.get("commonName"),
            "notAfter": not_after_raw,
            "daysUntilExpiry": days_remaining,
        }
    except Exception as exc:  # noqa: BLE001
        return {"valid": False, "error": str(exc)}


def detect_tech_stack(headers: dict[str, str], html: str) -> list[str]:
    lower_headers = {k.lower(): v.lower() for k, v in headers.items()}
    server = lower_headers.get("server", "")
    powered = lower_headers.get("x-powered-by", "")
    html_low = html.lower()

    detected: list[str] = []

    def _add(name: str) -> None:
        if name not in detected:
            detected.append(name)

    if "cloudflare" in server or "cf-ray" in lower_headers:
        _add("Cloudflare")
    if "vercel" in server or "x-vercel-id" in lower_headers:
        _add("Vercel")
    if "netlify" in server or "x-nf-request-id" in lower_headers:
        _add("Netlify")
    if "cloudfront" in lower_headers.get("via", "") or "x-amz-cf-id" in lower_headers:
        _add("AWS CloudFront")
    if "fastly" in lower_headers.get("via", "") or "x-served-by" in lower_headers and "cache-" in lower_headers["x-served-by"]:
        _add("Fastly")
    if "nginx" in server:
        _add("Nginx")
    if "github.com" in server:
        _add("GitHub Pages")

    if "next.js" in powered or "/_next/static" in html_low or "__next_data__" in html_low:
        _add("Next.js")
    if "__nuxt" in html_low or "/_nuxt/" in html_low:
        _add("Nuxt")
    if "wp-content/" in html_low or "wp-includes/" in html_low:
        _add("WordPress")
    if "cdn.shopify.com" in html_low or "shopify.theme" in html_low:
        _add("Shopify")
    if "webflow.com" in html_low or "data-wf-site" in html_low:
        _add("Webflow")
    if "astro-island" in html_low or "generator\" content=\"astro" in html_low:
        _add("Astro")
    if "js.stripe.com" in html_low:
        _add("Stripe")
    if "supabase.co" in html_low or "@supabase" in html_low:
        _add("Supabase")
    if "googletagmanager.com" in html_low or "gtag(" in html_low:
        _add("Google Analytics / GTM")
    if "plausible.io" in html_low:
        _add("Plausible Analytics")
    if "posthog" in html_low:
        _add("PostHog")

    return detected


def parse_robots_ai_policy(robots_txt: str | None) -> dict[str, str]:
    if not robots_txt:
        return {bot: "unspecified" for bot in AI_BOTS}

    rules: dict[str, list[tuple[str, str]]] = {}
    current_agents: list[str] = []
    for raw_line in robots_txt.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, val = [p.strip() for p in line.split(":", 1)]
        kl = key.lower()
        if kl == "user-agent":
            if current_agents and any(a in rules for a in current_agents):
                # Start new group if directives already recorded
                if rules.get(current_agents[-1]):
                    current_agents = []
            current_agents.append(val.lower())
            rules.setdefault(val.lower(), [])
        elif kl in {"allow", "disallow"} and current_agents:
            for agent in current_agents:
                rules.setdefault(agent, []).append((kl, val))

    result: dict[str, str] = {}
    wildcard_rules = rules.get("*", [])
    for bot in AI_BOTS:
        bot_rules = rules.get(bot.lower())
        active = bot_rules if bot_rules is not None else wildcard_rules
        if not active:
            result[bot] = "allowed_default"
            continue
        if any(k == "disallow" and v == "/" for k, v in active) and not any(
            k == "allow" and v == "/" for k, v in active
        ):
            result[bot] = "blocked"
        else:
            result[bot] = "allowed"
    return result


def _collect_schema_types(node: Any, out: list[str]) -> None:
    if isinstance(node, list):
        for item in node:
            _collect_schema_types(item, out)
        return
    if not isinstance(node, dict):
        return
    t = node.get("@type")
    if isinstance(t, str) and t.strip() and t not in out:
        out.append(t.strip())
    elif isinstance(t, list):
        for sub in t:
            if isinstance(sub, str) and sub.strip() and sub not in out:
                out.append(sub.strip())
    graph = node.get("@graph")
    if graph is not None:
        _collect_schema_types(graph, out)


def analyze_html_geo_signals(html: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else None
    meta_desc_tag = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
    meta_desc = meta_desc_tag.get("content") if meta_desc_tag else None
    canonical_tag = soup.find("link", attrs={"rel": lambda v: v and "canonical" in [x.lower() for x in (v if isinstance(v, list) else [v])]})
    canonical = canonical_tag.get("href") if canonical_tag else None
    og_title_tag = soup.find("meta", attrs={"property": re.compile(r"^og:title$", re.I)})
    og_desc_tag = soup.find("meta", attrs={"property": re.compile(r"^og:description$", re.I)})
    og_title_val = str(og_title_tag.get("content") or "").strip() if og_title_tag else ""
    og_desc_val = str(og_desc_tag.get("content") or "").strip() if og_desc_tag else ""

    schema_types: list[str] = []
    for script in soup.find_all("script", attrs={"type": re.compile(r"application/ld\+json", re.I)}):
        try:
            payload = json.loads(script.string or "")
            _collect_schema_types(payload, schema_types)
        except Exception:  # noqa: BLE001
            continue

    return {
        "title": title,
        "hasMetaDescription": bool(meta_desc and str(meta_desc).strip()),
        "canonicalUrl": str(canonical) if canonical else None,
        "hasOpenGraph": bool(og_title_val and og_desc_val),
        "jsonLdSchemaTypes": schema_types,
    }


async def audit_domain(
    raw_domain: str,
    timeout: float = 10.0,
    transport: httpx.AsyncBaseTransport | None = None,
    skip_network_dns_tls: bool = False,
) -> dict[str, Any]:
    domain = normalize_domain(raw_domain)

    if skip_network_dns_tls:
        dns_info = {"skipped": True}
        tls_info = {"skipped": True}
    else:
        dns_info, tls_info = await asyncio.gather(
            inspect_dns_async(domain, min(timeout, 5.0)),
            asyncio.to_thread(inspect_tls, domain, min(timeout, 5.0)),
        )

    base_url = f"https://{domain}"
    headers_map: dict[str, str] = {}
    html = ""
    http_status: int | None = None
    final_url: str | None = None
    response_ms: int | None = None
    http_error: str | None = None
    robots_txt: str | None = None
    has_robots = False
    has_sitemap = False
    has_llms_txt = False
    llms_txt_bytes = 0

    async with httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=True,
        headers={"User-Agent": "DomainIntelGeoAuditor/1.0 (+https://apify.com)"},
        transport=transport,
    ) as client:
        t0 = time.monotonic()
        try:
            resp = await client.get(base_url)
            response_ms = int((time.monotonic() - t0) * 1000)
            http_status = resp.status_code
            final_url = str(resp.url)
            headers_map = dict(resp.headers)
            html = resp.text
        except Exception as exc:  # noqa: BLE001
            http_error = str(exc)

        async def _probe_text(path: str) -> tuple[bool, str]:
            try:
                r = await client.get(f"{base_url}{path}")
                if r.status_code == 200 and r.text.strip():
                    return True, r.text
                return False, ""
            except Exception:  # noqa: BLE001
                return False, ""

        (has_robots, robots_body), (has_sitemap, sitemap_body), (has_llms_txt, llms_body) = await asyncio.gather(
            _probe_text("/robots.txt"),
            _probe_text("/sitemap.xml"),
            _probe_text("/llms.txt"),
        )
        if has_robots:
            head_low = robots_body[:300].lower()
            if "<html" in head_low or "<!doctype html" in head_low:
                has_robots = False
            else:
                robots_txt = robots_body
        if has_sitemap and ("<html" in sitemap_body[:300].lower() or "<!doctype html" in sitemap_body[:300].lower()):
            # Soft-404 HTML page pretending to be XML sitemap
            has_sitemap = False
        if has_llms_txt:
            if "<html" in llms_body[:300].lower() or "<!doctype html" in llms_body[:300].lower():
                has_llms_txt = False
            else:
                llms_txt_bytes = len(llms_body.encode("utf-8"))

    lower_headers = {k.lower(): v for k, v in headers_map.items()}
    present_sec = {h: lower_headers.get(h) for h in SECURITY_HEADERS if h in lower_headers}
    missing_sec = [h for h in SECURITY_HEADERS if h not in lower_headers]
    sec_score = round((len(present_sec) / len(SECURITY_HEADERS)) * 100)

    tech_stack = detect_tech_stack(headers_map, html) if html or headers_map else []
    geo_html = analyze_html_geo_signals(html) if html else {
        "title": None,
        "hasMetaDescription": False,
        "canonicalUrl": None,
        "hasOpenGraph": False,
        "jsonLdSchemaTypes": [],
    }
    ai_bot_policy = parse_robots_ai_policy(robots_txt)

    # Composite AI/GEO readiness score (0..100)
    geo_points = 0
    if has_robots:
        geo_points += 15
    if has_sitemap:
        geo_points += 20
    if has_llms_txt:
        geo_points += 25
    if geo_html["hasMetaDescription"]:
        geo_points += 15
    if geo_html["hasOpenGraph"]:
        geo_points += 10
    if geo_html["jsonLdSchemaTypes"]:
        geo_points += 15

    return {
        "domain": domain,
        "status": "error" if http_error else "ok",
        "httpError": http_error,
        "finalUrl": final_url,
        "httpStatus": http_status,
        "responseTimeMs": response_ms,
        "dns": dns_info,
        "tls": tls_info,
        "securityHeaders": {
            "score": sec_score,
            "present": present_sec,
            "missing": missing_sec,
        },
        "techStack": tech_stack,
        "geoAiVisibility": {
            "aiReadinessScore": geo_points,
            "hasRobotsTxt": has_robots,
            "hasSitemapXml": has_sitemap,
            "hasLlmsTxt": has_llms_txt,
            "llmsTxtBytes": llms_txt_bytes,
            "aiBotPolicy": ai_bot_policy,
            **geo_html,
        },
    }
