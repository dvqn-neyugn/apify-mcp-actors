# Structured PDF & HTML Invoice Extractor with Arithmetic Reconciliation

Deterministically extract structured fields, line items, taxes, discounts, and grand totals from **PDF and HTML invoices** — then automatically verify arithmetic accuracy (`sum(line items) == subtotal` and `subtotal + tax - discount == grandTotal`).

## Why Choose This Over Generic OCR/Text Extractors?
- **Built-In Accounting Reconciliation:** Flags billing discrepancies automatically (`reconciliation.isBalanced`, `discrepancyAmount`, `warnings`) before invoices enter ERP/bookkeeping pipelines.
- **Zero LLM Hallucinations & Zero Proxy Costs:** Pure-Python `pypdf` + HTML table extraction runs in milliseconds at `256 MB` RAM.
- **Agent-Friendly Inputs (`Limited permissions`):** Accepts public `documentUrls`, private `inlineBase64Pdfs`, or `inlineHtmlDocuments` so AI agents and n8n/Make workflows never need to expose private invoices publicly.

## Pay-Per-Event Pricing
| Event | Price (USD) | Description |
|---|---:|---|
| `actor-start` | `$0.001` | Actor run start |
| `invoice-extracted` | `$0.010` | Per successfully parsed & reconciled invoice (errors are NOT billed) |
