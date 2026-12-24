# Structured PDF & HTML Invoice Extractor with Arithmetic Reconciliation

Deterministically extract structured vendor details, invoice metadata, line items, taxes, discounts, and grand totals from **PDF and HTML invoices** — then automatically verify accounting arithmetic (`sum(line items) == subtotal` and `subtotal + tax - discount == grandTotal`) with **zero LLM hallucinations** and **zero residential proxy fees**.

- **1-Click Sample Run (`$0.011`):** Press **Start** in the Apify Console to immediately parse and reconcile the prefilled sample invoice (`acme-cloud-invoice-sample.html` — `$0.010`/invoice + `$0.001` run start).
- **Zero Residential Proxy Fees & Deterministic Output:** Pure-Python `pypdf` + BeautifulSoup parsing runs in milliseconds at `256 MB` RAM with repeatable JSON output.
- **Zero Charge on Blank Scans & Errors:** Image-only scanned PDFs with no embedded text layer return `"status": "needs_ocr", "needsOcr": true` and incur **`$0` extraction fee**.

---

## 1-Click Quick Start

1. **Instant Sample Test (Zero Setup):** Click **Start** in the Apify Console right away. The Console UI prefills `acme-cloud-invoice-sample.html` (Invoice `INV-2026-8842`, `$1,104.00` balanced across 2 line items + 10.4% tax) for an immediate `$0.011` live test.
2. **Programmatic API Safety:** All three document arrays (`documentUrls`, `inlineBase64Pdfs`, `inlineHtmlDocuments`) default to `[]` in the schema, so API runs sending only `documentUrls` or `inlineBase64Pdfs` never process the Console sample.

### Example Input (Prefilled 1-Click Console Sample)
```json
{
  "documentUrls": [],
  "inlineBase64Pdfs": [],
  "inlineHtmlDocuments": [
    {
      "filename": "acme-cloud-invoice-sample.html",
      "html": "<!doctype html><html><body><h1>Acme Cloud Services Inc.</h1><p>Invoice Number: INV-2026-8842</p><p>Issue Date: 2026-12-10</p><p>Due Date: 2026-12-24</p><p>Bill To: Northwind Labs LLC</p><table><thead><tr><th>Description</th><th>Qty</th><th>Unit Price</th><th>Line Total</th></tr></thead><tbody><tr><td>Managed Cloud API Infrastructure</td><td>1</td><td>$650.00</td><td>$650.00</td></tr><tr><td>Automated Data Pipeline Support</td><td>2</td><td>$175.00</td><td>$350.00</td></tr></tbody></table><p>Subtotal: $1,000.00</p><p>Tax (10.4%): $104.00</p><p>Grand Total: $1,104.00</p></body></html>"
    }
  ],
  "tolerance": 0.02
}
```

### Example Input (Public PDF URLs or Private Base64 PDFs)
```json
{
  "documentUrls": [
    "https://example.com/invoices/inv-2026-8842.pdf"
  ],
  "inlineBase64Pdfs": [
    {
      "filename": "private-vendor-bill.pdf",
      "contentBase64": "<BASE64_ENCODED_PDF>"
    }
  ],
  "tolerance": 0.02
}
```

## Sample JSON Output
Exact output produced by the 1-click sample invoice above (PDF records also include `pageCount` and `needsOcr`):

```json
{
  "source": "acme-cloud-invoice-sample.html",
  "documentType": "html",
  "status": "ok",
  "invoiceNumber": "INV-2026-8842",
  "issueDate": "2026-12-10",
  "dueDate": "2026-12-24",
  "vendorName": "Acme Cloud Services Inc.",
  "billTo": "Northwind Labs LLC",
  "currency": "USD",
  "lineItems": [
    {
      "description": "Managed Cloud API Infrastructure",
      "quantity": 1.0,
      "unitPrice": 650.0,
      "lineTotal": 650.0
    },
    {
      "description": "Automated Data Pipeline Support",
      "quantity": 2.0,
      "unitPrice": 175.0,
      "lineTotal": 350.0
    }
  ],
  "subtotal": 1000.0,
  "taxAmount": 104.0,
  "discountAmount": null,
  "grandTotal": 1104.0,
  "reconciliation": {
    "isBalanced": true,
    "computedLineItemsSum": 1000.0,
    "expectedGrandTotal": 1104.0,
    "discrepancyAmount": 0.0,
    "lineItemsMatchSubtotal": true,
    "totalsMatch": true,
    "tolerance": 0.02,
    "warnings": []
  }
}
```

## Why Choose This Over Generic OCR/LLM Extractors?
- **Built-In Accounting Reconciliation:** Automatically flags billing discrepancies (`reconciliation.isBalanced`, `discrepancyAmount`, `warnings`) before invoices enter ERP or bookkeeping pipelines.
- **US & European Number Formats:** Parses both `$1,250.00` and `€1.250,00` formats, multi-line wrapped item rows, and inline tax rates (`Tax 8.25%: $82.50`, `VAT 19%: €237,50`) without misreading percentages as currency amounts.
- **Zero LLM Hallucinations & Zero Proxy Costs:** Pure-Python `pypdf` + BeautifulSoup extraction executes deterministically in milliseconds at `256 MB` RAM.
- **Scanned PDF Detection (`$0` Extraction Fee):** Image-only PDFs without an embedded text layer return `"status": "needs_ocr", "needsOcr": true` and are **not billed** for `invoice-extracted`.
- **Private & Agent-Friendly Inputs:** Accepts public `documentUrls` (with SSRF protection), private `inlineBase64Pdfs`, or `inlineHtmlDocuments`.

## Pay-Per-Event Pricing
| Event | Price (USD) | Description |
|---|---:|---|
| `actor-start` | `$0.001` | Flat start fee per Actor run |
| `invoice-extracted` | `$0.010` | Per successfully parsed & reconciled invoice (`error` and `needs_ocr` records are NOT billed) |

## Claude Desktop, Cursor & n8n Setup

### 1. Claude Desktop & Cursor (via Apify Official MCP Server)
Connect this Actor as an MCP tool in **Claude Desktop** (**Settings → Connectors → Add custom connector** with `https://mcp.apify.com?tools=neyugn/structured-pdf-invoice-extractor`) or add to `claude_desktop_config.json` / `.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "apify-invoice-extractor": {
      "url": "https://mcp.apify.com?tools=neyugn/structured-pdf-invoice-extractor",
      "headers": {
        "Authorization": "Bearer <YOUR_APIFY_TOKEN>"
      }
    }
  }
}
```

### 2. n8n / Workflow Automation (HTTP Request Node — Synchronous Batch API)
In n8n, add an **HTTP Request** node (`POST`, Header Auth `Authorization: Bearer <APIFY_TOKEN>`, Body: JSON) to receive normalized JSON dataset items synchronously, or test directly with `curl`:

```bash
curl -X POST "https://api.apify.com/v2/acts/neyugn~structured-pdf-invoice-extractor/run-sync-get-dataset-items" \
  -H "Authorization: Bearer $APIFY_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "inlineHtmlDocuments": [
      {
        "filename": "acme-cloud-invoice-sample.html",
        "html": "<!doctype html><html><body><h1>Acme Cloud Services Inc.</h1><p>Invoice Number: INV-2026-8842</p><p>Issue Date: 2026-12-10</p><p>Due Date: 2026-12-24</p><p>Bill To: Northwind Labs LLC</p><table><tbody><tr><td>Managed Cloud API Infrastructure</td><td>1</td><td>$650.00</td><td>$650.00</td></tr><tr><td>Automated Data Pipeline Support</td><td>2</td><td>$175.00</td><td>$350.00</td></tr></tbody></table><p>Subtotal: $1,000.00</p><p>Tax (10.4%): $104.00</p><p>Grand Total: $1,104.00</p></body></html>"
      }
    ],
    "tolerance": 0.02
  }'
```

## Security & Permissions
Designed for Apify's least-privilege **Limited permissions** model with built-in SSRF validation blocking non-HTTP(S) schemes, localhost, `.local`/`.internal`, loopback, link-local, and private RFC1918 IP URLs. Zero residential proxies required. Source code is open-source under the MIT License at [github.com/dvqn-neyugn/apify-mcp-actors](https://github.com/dvqn-neyugn/apify-mcp-actors).
