# Structured PDF & HTML Invoice Extractor with Arithmetic Reconciliation

Deterministically extract structured vendor details, invoice metadata, line items, taxes, discounts, and grand totals from **PDF and HTML invoices** — then automatically verify accounting arithmetic (`sum(line items) == subtotal` and `subtotal + tax - discount == grandTotal`).

## 1-Click Quick Start

Click **Start** in the Apify Console to immediately run the prefilled realistic HTML invoice sample (`acme-cloud-invoice-sample.html` — Invoice `INV-2026-8842`, `$1,104.00` balanced across 2 line items + tax).

For programmatic API runs, all three document arrays default to `[]` so sending only `documentUrls` or `inlineBase64Pdfs` never processes the Console UI sample.

### Example Input (API / Console)
```json
{
  "documentUrls": [
    "https://example.com/invoices/inv-2026-8842.pdf"
  ],
  "inlineBase64Pdfs": [],
  "inlineHtmlDocuments": [
    {
      "filename": "acme-cloud-invoice-sample.html",
      "html": "<!doctype html><html><body><h1>Acme Cloud Services Inc.</h1><p>Invoice Number: INV-2026-8842</p><p>Subtotal: $1,000.00</p><p>Tax (10.4%): $104.00</p><p>Grand Total: $1,104.00</p></body></html>"
    }
  ],
  "tolerance": 0.02
}
```

## Sample JSON Output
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
- **US & European Number Formats:** Parses both `$1,250.00` and `€1.250,00` formats, multi-line wrapped item rows, and inline tax rates without misreading percentages as currency amounts.
- **Zero LLM Hallucinations & Zero Proxy Costs:** Pure-Python `pypdf` + BeautifulSoup extraction executes in milliseconds at `256 MB` RAM.
- **Scanned PDF Detection (`$0` Extraction Fee):** Image-only PDFs without an embedded text layer return `"status": "needs_ocr", "needsOcr": true` and are **not billed** for `invoice-extracted`.
- **Private & Agent-Friendly Inputs:** Accepts public `documentUrls` (with SSRF protection), private `inlineBase64Pdfs`, or `inlineHtmlDocuments`.

## Pay-Per-Event Pricing
| Event | Price (USD) | Description |
|---|---:|---|
| `actor-start` | `$0.001` | Flat start fee per Actor run |
| `invoice-extracted` | `$0.010` | Per successfully parsed & reconciled invoice (`error` and `needs_ocr` records are NOT billed) |

## API & n8n / Workflow Integration
Call synchronously from n8n (**HTTP Request** node), Make, or any backend and receive normalized JSON dataset items directly:

```bash
curl -X POST "https://api.apify.com/v2/acts/neyugn~structured-pdf-invoice-extractor/run-sync-get-dataset-items" \
  -H "Authorization: Bearer $APIFY_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "inlineHtmlDocuments": [
      {
        "filename": "vendor-receipt.html",
        "html": "<html><body><h1>Acme Cloud Services Inc.</h1><p>Invoice Number: INV-2026-8842</p><p>Subtotal: $1,000.00</p><p>Tax: $104.00</p><p>Grand Total: $1,104.00</p></body></html>"
      }
    ]
  }'
```

## Security & Permissions
Designed for Apify's least-privilege **Limited permissions** model with built-in SSRF validation blocking localhost, loopback, link-local, and private RFC1918 URLs. Zero residential proxies required.
