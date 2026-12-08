from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import httpx
import pytest

ACTOR_ROOT = Path(__file__).resolve().parents[1]
for _mod in [m for m in list(sys.modules) if m == "src" or m.startswith("src.")]:
    del sys.modules[_mod]
sys.path.insert(0, str(ACTOR_ROOT))

from src.auditor import (
    analyze_html_geo_signals,
    audit_domain,
    detect_tech_stack,
    normalize_domain,
    parse_robots_ai_policy,
)


def test_normalize_domain_and_validation() -> None:
    assert normalize_domain("https://WWW.Example.COM/path?q=1") == "www.example.com"
    assert normalize_domain("cloudflare.com.") == "cloudflare.com"
    for bad in ("localhost", "169.254.169.254", "127.0.0.1", "10.0.0.1", "printer.local", "service.internal", "file:///etc/hosts"):
        with pytest.raises(ValueError):
            normalize_domain(bad)


def test_jsonld_graph_and_soft404_robots() -> None:
    html = """<!doctype html><html><head>
      <meta property="og:title" content="" />
      <meta property="og:description" content="Valid desc" />
      <script type="application/ld+json">
        {"@context":"https://schema.org","@graph":[{"@type":"Organization"},{"@type":"WebSite"}]}
      </script>
    </head><body>ok</body></html>"""
    signals = analyze_html_geo_signals(html)
    assert signals["jsonLdSchemaTypes"] == ["Organization", "WebSite"]
    assert signals["hasOpenGraph"] is False

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="<!doctype html><html><body>SPA soft 404</body></html>")
        if request.url.path in {"", "/"}:
            return httpx.Response(200, text=html)
        return httpx.Response(404)

    res = asyncio.run(audit_domain("spa.test", transport=httpx.MockTransport(handler), skip_network_dns_tls=True))
    assert res["geoAiVisibility"]["hasRobotsTxt"] is False
    assert res["geoAiVisibility"]["jsonLdSchemaTypes"] == ["Organization", "WebSite"]


def test_parse_robots_ai_policy() -> None:
    robots = """
    User-agent: *
    Allow: /

    User-agent: GPTBot
    Disallow: /

    User-agent: ClaudeBot
    Allow: /
    """
    policy = parse_robots_ai_policy(robots)
    assert policy["GPTBot"] == "blocked"
    assert policy["ClaudeBot"] == "allowed"
    assert policy["PerplexityBot"] == "allowed"


def test_mocked_domain_audit_soft404_and_geo_score() -> None:
    html = """<!doctype html><html><head>
      <title>Acme AI</title>
      <meta name="description" content="AI platform" />
      <meta property="og:title" content="Acme AI" />
      <meta property="og:description" content="AI platform" />
      <link rel="canonical" href="https://acme.test/" />
      <script type="application/ld+json">{"@context":"https://schema.org","@type":"SoftwareApplication","name":"Acme"}</script>
      <script src="/_next/static/chunks/main.js"></script>
      <script src="https://js.stripe.com/v3/"></script>
    </head><body>ok</body></html>"""

    def handler(request: httpx.Request) -> httpx.Response:
        p = request.url.path
        if p in {"", "/"}:
            return httpx.Response(
                200,
                text=html,
                headers={
                    "server": "cloudflare",
                    "strict-transport-security": "max-age=31536000",
                    "x-content-type-options": "nosniff",
                    "content-security-policy": "default-src 'self'",
                },
            )
        if p == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        if p == "/sitemap.xml":
            return httpx.Response(200, text="<?xml version='1.0'?><urlset></urlset>")
        if p == "/llms.txt":
            return httpx.Response(200, text="# Acme AI\n> Documentation index for LLMs.")
        return httpx.Response(404)

    res = asyncio.run(
        audit_domain("acme.test", transport=httpx.MockTransport(handler), skip_network_dns_tls=True)
    )
    assert res["status"] == "ok"
    assert res["securityHeaders"]["score"] == 50
    assert set(res["techStack"]) >= {"Cloudflare", "Next.js", "Stripe"}
    assert res["geoAiVisibility"]["hasLlmsTxt"] is True
    assert res["geoAiVisibility"]["hasSitemapXml"] is True
    assert res["geoAiVisibility"]["jsonLdSchemaTypes"] == ["SoftwareApplication"]
    assert res["geoAiVisibility"]["aiReadinessScore"] == 100


def test_live_domain_audit_and_save_sample() -> None:
    res_example = asyncio.run(audit_domain("example.com", timeout=10.0))
    res_cf = asyncio.run(audit_domain("cloudflare.com", timeout=10.0))

    assert res_example["status"] == "ok"
    assert res_example["httpStatus"] == 200
    assert res_example["tls"]["valid"] is True
    assert len(res_example["dns"]["a"]) >= 1

    assert res_cf["status"] == "ok"
    assert "Cloudflare" in res_cf["techStack"]
    assert res_cf["dns"]["hasSpf"] is True
    assert res_cf["dns"]["hasDmarc"] is True

    out_path = ACTOR_ROOT / "sample_output" / "live_domain_audit_sample.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps([res_example, res_cf], indent=2), encoding="utf-8")
