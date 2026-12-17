from __future__ import annotations

import asyncio
import base64
import io
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright
from pypdf import PdfWriter

ACTOR_ROOT = Path(__file__).resolve().parents[1]
for _mod in [m for m in list(sys.modules) if m == "src" or m.startswith("src.")]:
    del sys.modules[_mod]
sys.path.insert(0, str(ACTOR_ROOT))

from src.extractor import extract_invoice_from_html, extract_invoice_from_pdf_bytes, extract_invoice_from_text
from src.main import process_invoices


SAMPLE_INVOICE_HTML = """<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<style>
  body { font-family: Arial, sans-serif; padding: 32px; color: #111827; font-size: 13px; }
  h1 { margin: 0 0 8px 0; font-size: 22px; }
  table { width: 100%; border-collapse: collapse; margin: 20px 0; }
  th, td { border-bottom: 1px solid #d1d5db; padding: 8px; text-align: left; }
  .totals { margin-top: 16px; width: 320px; margin-left: auto; }
  .totals div { display: flex; justify-content: space-between; padding: 4px 0; }
</style>
</head>
<body>
  <h1>CloudScale Engineering LLC</h1>
  <div>Invoice Number: INV-2026-0842</div>
  <div>Issue Date: 2026-12-01</div>
  <div>Due Date: 2026-12-15</div>
  <div>Bill To: Pacific Retail Corp</div>
  <table>
    <thead>
      <tr><th>Description</th><th>Qty</th><th>Unit Price</th><th>Line Total</th></tr>
    </thead>
    <tbody>
      <tr><td>Resilient Web Scraper Pipeline</td><td>1</td><td>$350.00</td><td>$350.00</td></tr>
      <tr><td>Supabase RLS Hardening Sprint</td><td>2</td><td>$240.00</td><td>$480.00</td></tr>
      <tr><td>n8n Webhook Idempotency Bridge</td><td>1</td><td>$210.00</td><td>$210.00</td></tr>
    </tbody>
  </table>
  <div class="totals">
    <div><span>Subtotal:</span> <span>$1,040.00</span></div>
    <div><span>Tax (10%):</span> <span>$104.00</span></div>
    <div><span>Discount:</span> <span>$40.00</span></div>
    <div><strong>Grand Total:</strong> <strong>$1,104.00</strong></div>
  </div>
</body>
</html>"""


MISMATCHED_INVOICE_HTML = """<!doctype html><html><body>
  <div>From: Broken Billing Co</div>
  <div>Invoice Number: INV-ERR-99</div>
  <div>Issue Date: 2026-12-08</div>
  <table>
    <tr><td>Consulting Hours</td><td>2</td><td>€100.00</td><td>€200.00</td></tr>
  </table>
  <div>Subtotal: €200.00</div>
  <div>VAT (20%): €40.00</div>
  <div>Grand Total: €290.00</div>
</body></html>"""


def test_real_generated_pdf_extraction_and_reconciliation() -> None:
    sample_dir = ACTOR_ROOT / "sample_output"
    sample_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = sample_dir / "sample_invoice.pdf"

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_content(SAMPLE_INVOICE_HTML, wait_until="load")
        pdf_bytes = page.pdf(format="A4", print_background=True)
        browser.close()

    pdf_path.write_bytes(pdf_bytes)
    assert pdf_path.read_bytes()[:4] == b"%PDF"

    extracted = extract_invoice_from_pdf_bytes(pdf_bytes, source="sample_invoice.pdf")
    assert extracted["status"] == "ok"
    assert extracted["pageCount"] == 1
    assert extracted["invoiceNumber"] == "INV-2026-0842"
    assert extracted["vendorName"] == "CloudScale Engineering LLC"
    assert extracted["billTo"] == "Pacific Retail Corp"
    assert extracted["issueDate"] == "2026-12-01"
    assert extracted["dueDate"] == "2026-12-15"
    assert extracted["currency"] == "USD"
    assert len(extracted["lineItems"]) == 3
    assert extracted["subtotal"] == 1040.00
    assert extracted["taxAmount"] == 104.00
    assert extracted["discountAmount"] == 40.00
    assert extracted["grandTotal"] == 1104.00
    assert extracted["reconciliation"]["isBalanced"] is True
    assert extracted["reconciliation"]["discrepancyAmount"] == 0.0

    (sample_dir / "extracted_invoice_sample.json").write_text(
        json.dumps(extracted, indent=2), encoding="utf-8"
    )


def test_html_invoice_detects_arithmetic_discrepancy_and_eur() -> None:
    res = extract_invoice_from_html(MISMATCHED_INVOICE_HTML, source="mismatch.html")
    assert res["currency"] == "EUR"
    assert res["vendorName"] == "Broken Billing Co"
    assert res["subtotal"] == 200.0
    assert res["taxAmount"] == 40.0
    assert res["grandTotal"] == 290.0
    assert res["reconciliation"]["isBalanced"] is False
    assert res["reconciliation"]["expectedGrandTotal"] == 240.0
    assert res["reconciliation"]["discrepancyAmount"] == 50.0
    assert len(res["reconciliation"]["warnings"]) >= 1


def test_actor_batch_billing_skips_corrupted_pdf() -> None:
    charged: list[tuple[str, int]] = []

    async def fake_charge(event_name: str, count: int) -> None:
        charged.append((event_name, count))

    results = asyncio.run(
        process_invoices(
            {
                "inlineHtmlDocuments": [{"filename": "ok.html", "html": SAMPLE_INVOICE_HTML}],
                "inlineBase64Pdfs": [
                    {"filename": "bad.pdf", "contentBase64": base64.b64encode(b"not a real pdf").decode("ascii")}
                ],
            },
            charge_fn=fake_charge,
        )
    )
    assert len(results) == 2
    by_source = {r["source"]: r for r in results}
    assert by_source["ok.html"]["status"] == "ok"
    assert by_source["bad.pdf"]["status"] == "error"
    # Corrupted PDF must NOT be billed for invoice-extracted
    assert charged == [("actor-start", 1), ("invoice-extracted", 1)]


def test_eu_decimal_wrapped_rows_and_tax_rate_without_parens() -> None:
    eu_text = """
    Acme GmbH
    Invoice Number: INV-EU-2026-1
    Issue Date: 2026-12-08
    Cloud Architecture &
    Migration Services
    2  €625,00  €1.250,00
    Subtotal: €1.250,00
    VAT 19%: €237,50
    Grand Total: €1.487,50
    """
    res_eu = extract_invoice_from_text(eu_text, source="eu.txt")
    assert res_eu["currency"] == "EUR"
    assert len(res_eu["lineItems"]) == 1
    assert "Cloud Architecture" in res_eu["lineItems"][0]["description"]
    assert res_eu["lineItems"][0]["lineTotal"] == 1250.00
    assert res_eu["subtotal"] == 1250.00
    assert res_eu["taxAmount"] == 237.50
    assert res_eu["grandTotal"] == 1487.50
    assert res_eu["reconciliation"]["isBalanced"] is True

    us_tax_text = """
    Acme LLC
    Invoice Number: INV-US-2
    Web Engineering  1  $1,000.00  $1,000.00
    Subtotal: $1,000.00
    Tax 8.25%: $82.50
    Total: $1,082.50
    """
    res_tax = extract_invoice_from_text(us_tax_text, source="us.txt")
    assert res_tax["taxAmount"] == 82.50
    assert res_tax["grandTotal"] == 1082.50
    assert res_tax["reconciliation"]["isBalanced"] is True


def test_scanned_empty_pdf_and_ssrf_urls_are_not_billed() -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    buf = io.BytesIO()
    writer.write(buf)
    blank_b64 = base64.b64encode(buf.getvalue()).decode("ascii")

    charged: list[tuple[str, int]] = []

    async def fake_charge(event_name: str, count: int) -> None:
        charged.append((event_name, count))

    results = asyncio.run(
        process_invoices(
            {
                "documentUrls": [
                    "http://169.254.169.254/latest/meta-data/",
                    "http://127.0.0.1:8000/private.pdf",
                    "file:///etc/passwd",
                ],
                "inlineBase64Pdfs": [{"filename": "scanned_only.pdf", "contentBase64": blank_b64}],
            },
            charge_fn=fake_charge,
        )
    )
    by_src = {r["source"]: r for r in results}
    assert by_src["scanned_only.pdf"]["status"] == "needs_ocr"
    assert by_src["scanned_only.pdf"]["needsOcr"] is True
    assert by_src["http://169.254.169.254/latest/meta-data/"]["status"] == "error"
    assert by_src["http://127.0.0.1:8000/private.pdf"]["status"] == "error"
    assert by_src["file:///etc/passwd"]["status"] == "error"
    # None of these should trigger invoice-extracted billing
    assert charged == [("actor-start", 1)]


def test_invoice_number_heading_does_not_match_word_invoice() -> None:
    html = (
        "<html><body><h1>Invoice INV-2026-1001</h1>"
        "<p>Vendor: Acme Cloud LLC</p>"
        "<p>Subtotal: $500.00</p><p>Tax: $50.00</p><p>Total: $550.00</p></body></html>"
    )
    res = extract_invoice_from_html(html, source="heading.html")
    assert res["invoiceNumber"] == "INV-2026-1001"
    assert res["reconciliation"]["isBalanced"] is True

    # Heading with only the word "Invoice" and no number must return None, never "oice"
    no_num = extract_invoice_from_html("<html><body><h1>Invoice</h1><p>Total: $10.00</p></body></html>")
    assert no_num["invoiceNumber"] is None


def test_input_schema_prefill_extracts_balanced_sample_invoice_and_keeps_empty_defaults() -> None:
    schema = json.loads((ACTOR_ROOT / ".actor" / "input_schema.json").read_text(encoding="utf-8"))
    props = schema["properties"]

    # Programmatic API callers sending only one input field must never accidentally process a sample invoice
    assert props["documentUrls"]["default"] == []
    assert props["inlineBase64Pdfs"]["default"] == []
    assert props["inlineHtmlDocuments"]["default"] == []

    prefill = props["inlineHtmlDocuments"].get("prefill")
    assert isinstance(prefill, list) and len(prefill) == 1
    assert prefill[0]["filename"] == "acme-cloud-invoice-sample.html"

    charged: list[tuple[str, int]] = []

    async def fake_charge(event_name: str, count: int) -> None:
        charged.append((event_name, count))

    results = asyncio.run(
        process_invoices({"inlineHtmlDocuments": prefill}, charge_fn=fake_charge)
    )
    assert len(results) == 1
    rec = results[0]
    assert rec["status"] == "ok"
    assert rec["source"] == "acme-cloud-invoice-sample.html"
    assert rec["documentType"] == "html"
    assert rec["vendorName"] == "Acme Cloud Services Inc."
    assert rec["billTo"] == "Northwind Labs LLC"
    assert rec["invoiceNumber"] == "INV-2026-8842"
    assert rec["currency"] == "USD"
    assert len(rec["lineItems"]) == 2
    assert rec["subtotal"] == 1000.0
    assert rec["taxAmount"] == 104.0
    assert rec["grandTotal"] == 1104.0
    assert rec["reconciliation"]["isBalanced"] is True
    assert rec["reconciliation"]["lineItemsMatchSubtotal"] is True
    assert rec["reconciliation"]["totalsMatch"] is True
    assert rec["reconciliation"]["discrepancyAmount"] == 0.0
    assert rec["reconciliation"]["warnings"] == []
    assert charged == [("actor-start", 1), ("invoice-extracted", 1)]

    # Calling process_invoices with schema defaults (empty input) processes 0 invoices
    empty_results = asyncio.run(process_invoices({}))
    assert empty_results == []

    # Simulate Apify API schema-default merging when caller sends ONLY documentUrls:
    # prefill must NEVER be injected, and only the supplied documentUrls invoice is processed.
    import httpx

    api_defaults = {k: v["default"] for k, v in props.items() if "default" in v}
    api_call_input = {**api_defaults, "documentUrls": ["https://invoices.example.com/only-this.html"]}
    assert api_call_input["inlineHtmlDocuments"] == []

    def url_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "text/html"},
            text="<html><body><h1>API Vendor LLC</h1><p>Invoice Number: INV-API-0001</p><p>Subtotal: $100.00</p><p>Tax: $0.00</p><p>Grand Total: $100.00</p></body></html>",
        )

    url_results = asyncio.run(process_invoices(api_call_input, transport=httpx.MockTransport(url_handler)))
    assert len(url_results) == 1
    assert url_results[0]["invoiceNumber"] == "INV-API-0001"
    assert url_results[0]["source"] == "https://invoices.example.com/only-this.html"

    # Explicit None or empty-string tolerance must fall back to 0.02 instead of crashing
    for raw_tol in (None, ""):
        tol_res = asyncio.run(process_invoices({"tolerance": raw_tol, "inlineHtmlDocuments": prefill}))
        assert len(tol_res) == 1 and tol_res[0]["reconciliation"]["tolerance"] == 0.02



