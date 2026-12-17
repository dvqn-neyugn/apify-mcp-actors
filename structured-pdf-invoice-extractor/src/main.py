"""Apify Actor entrypoint for Structured PDF & HTML Invoice Extractor."""

from __future__ import annotations

import asyncio
import ipaddress
import json
import os
from typing import Any
from urllib.parse import urlparse

import httpx

from .extractor import (
    extract_invoice_from_base64_pdf,
    extract_invoice_from_html,
    extract_invoice_from_pdf_bytes,
)

try:
    from apify import Actor  # type: ignore[import-not-found]
except ImportError:
    Actor = None


def validate_public_document_url(url: str) -> str:
    """Reject non-HTTP(S) schemes and private/loopback/link-local SSRF targets."""
    parsed = urlparse(str(url).strip())
    if parsed.scheme not in {"http", "https"}:
        raise ValueError(f"Unsupported URL scheme: {parsed.scheme or 'none'}")
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host or host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        raise ValueError(f"Blocked internal/local hostname: {host or url}")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            raise ValueError(f"Blocked non-public IP address: {host}")
    except ValueError as exc:
        if str(exc).startswith("Blocked"):
            raise
    return parsed.geturl()


async def process_invoices(
    actor_input: dict[str, Any],
    charge_fn: Any = None,
    push_fn: Any = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> list[dict[str, Any]]:
    raw_tol = actor_input.get("tolerance")
    tolerance = 0.02 if (raw_tol is None or (isinstance(raw_tol, str) and not raw_tol.strip())) else float(raw_tol)
    results: list[dict[str, Any]] = []
    limit_reached = False

    if charge_fn:
        start_res = await charge_fn("actor-start", 1)
        if getattr(start_res, "event_charge_limit_reached", False):
            return results

    async def _emit(record: dict[str, Any], billable: bool) -> None:
        nonlocal limit_reached
        results.append(record)
        if push_fn:
            await push_fn(record)
        if billable and charge_fn:
            charge_res = await charge_fn("invoice-extracted", 1)
            if getattr(charge_res, "event_charge_limit_reached", False):
                limit_reached = True

    # 1. URLs
    urls = actor_input.get("documentUrls") or []
    if urls and not limit_reached:
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True, transport=transport) as client:
            for url in urls:
                if limit_reached:
                    break
                try:
                    if transport is None:
                        safe_url = validate_public_document_url(url)
                    else:
                        safe_url = str(url)
                    resp = await client.get(safe_url)
                    resp.raise_for_status()
                    ctype = resp.headers.get("content-type", "").lower()
                    if "pdf" in ctype or safe_url.lower().endswith(".pdf") or resp.content[:4] == b"%PDF":
                        rec = extract_invoice_from_pdf_bytes(resp.content, source=url, tolerance=tolerance)
                    else:
                        rec = extract_invoice_from_html(resp.text, source=url, tolerance=tolerance)
                    await _emit(rec, billable=(rec.get("status") == "ok"))
                except Exception as exc:  # noqa: BLE001
                    await _emit({"source": url, "status": "error", "error": str(exc)}, billable=False)

    # 2. Inline base64 PDFs (accept either {"filename", "contentBase64"} dict or bare base64 string)
    for idx, entry in enumerate(actor_input.get("inlineBase64Pdfs") or [], start=1):
        if limit_reached:
            break
        if isinstance(entry, str):
            fname, b64_content = f"inline-{idx}.pdf", entry
        elif isinstance(entry, dict):
            fname = str(entry.get("filename") or f"inline-{idx}.pdf")
            b64_content = str(entry.get("contentBase64") or "")
        else:
            await _emit({"source": f"inline-{idx}.pdf", "status": "error", "error": "Invalid inlineBase64Pdfs item type"}, billable=False)
            continue
        try:
            rec = extract_invoice_from_base64_pdf(b64_content, source=fname, tolerance=tolerance)
            await _emit(rec, billable=(rec.get("status") == "ok"))
        except Exception as exc:  # noqa: BLE001
            await _emit({"source": fname, "status": "error", "error": str(exc)}, billable=False)

    # 3. Inline HTML invoices (accept either {"filename", "html"} dict or bare HTML string)
    for idx, entry in enumerate(actor_input.get("inlineHtmlDocuments") or [], start=1):
        if limit_reached:
            break
        if isinstance(entry, str):
            fname, html_content = f"inline-{idx}.html", entry
        elif isinstance(entry, dict):
            fname = str(entry.get("filename") or f"inline-{idx}.html")
            html_content = str(entry.get("html") or "")
        else:
            await _emit({"source": f"inline-{idx}.html", "status": "error", "error": "Invalid inlineHtmlDocuments item type"}, billable=False)
            continue
        try:
            rec = extract_invoice_from_html(html_content, source=fname, tolerance=tolerance)
            await _emit(rec, billable=(rec.get("status") == "ok"))
        except Exception as exc:  # noqa: BLE001
            await _emit({"source": fname, "status": "error", "error": str(exc)}, billable=False)

    return results


async def main() -> None:
    if Actor is not None:
        async with Actor:
            async def apify_charge(event_name: str, count: int = 1) -> Any:
                return await Actor.charge(event_name=event_name, count=count)

            actor_input = await Actor.get_input() or {}
            await process_invoices(actor_input, charge_fn=apify_charge, push_fn=Actor.push_data)
            return

    actor_input = json.loads(os.getenv("LOCAL_ACTOR_INPUT", "{}"))
    results = await process_invoices(actor_input)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
