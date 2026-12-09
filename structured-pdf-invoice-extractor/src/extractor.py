"""Deterministic pure-Python PDF & HTML invoice extraction + arithmetic reconciliation."""

from __future__ import annotations

import base64
import io
import re
from typing import Any

from bs4 import BeautifulSoup
from pypdf import PdfReader


CURRENCY_SYMBOLS = {
    "$": "USD",
    "€": "EUR",
    "£": "GBP",
    "¥": "JPY",
    "₫": "VND",
}

# Matches US (1,250.00 / 1000.00), European (1.250,00 / 237,50), or currency-prefixed integers ($500)
# Excludes percentages like "8.25%" or "19%" via negative lookahead.
MONEY_TOKEN_RE = re.compile(
    r"(?:(?:USD|EUR|GBP|VND|CAD|AUD|SGD|[$€£¥₫])\s*)?"
    r"("
    r"\d{1,3}(?:\.\d{3})+,\d{2}"          # EU thousands + comma decimal: 1.250,00
    r"|\d{1,3}(?:,\d{3})+\.\d{2}"         # US thousands + dot decimal:   1,250.00
    r"|\d+,\d{2}"                         # EU simple comma decimal:      237,50
    r"|\d+\.\d{2}"                        # US simple dot decimal:        82.50
    r")"
    r"(?!\s*%)"
)

INT_CURRENCY_RE = re.compile(
    r"(?:USD|EUR|GBP|VND|CAD|AUD|SGD|[$€£¥₫])\s*(\d{1,3}(?:[.,]\d{3})+|\d+)(?!\s*%|[.,]\d)"
)


def _normalize_money_number(raw: str) -> float:
    s = raw.strip()
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            # European: 1.250,00 -> 1250.00
            s = s.replace(".", "").replace(",", ".")
        else:
            # US: 1,250.00 -> 1250.00
            s = s.replace(",", "")
    elif "," in s:
        parts = s.split(",")
        if len(parts[-1]) == 2:
            # European decimal comma: 237,50 -> 237.50
            s = "".join(parts[:-1]) + "." + parts[-1]
        else:
            # Thousands separator: 1,200 -> 1200
            s = s.replace(",", "")
    elif "." in s:
        parts = s.split(".")
        if len(parts) > 2 or (len(parts) == 2 and len(parts[1]) == 3):
            # European integer thousands: 1.200 -> 1200
            s = s.replace(".", "")
    return round(float(s), 2)


def _parse_money(text: str | None) -> float | None:
    if not text:
        return None
    # Remove parenthesized/inline percentage tokens so "Tax 8.25%: $82.50" never picks up 8.25
    cleaned = re.sub(r"\(?\s*\d+(?:[.,]\d+)?\s*%\s*\)?", " ", text)
    matches = MONEY_TOKEN_RE.findall(cleaned)
    if matches:
        return _normalize_money_number(matches[-1])
    int_matches = INT_CURRENCY_RE.findall(cleaned)
    if int_matches:
        return _normalize_money_number(int_matches[-1])
    return None


def _detect_currency(text: str) -> str:
    for code in ("USD", "EUR", "GBP", "VND", "CAD", "AUD", "SGD"):
        if re.search(rf"\b{code}\b", text):
            return code
    for sym, code in CURRENCY_SYMBOLS.items():
        if sym in text:
            return code
    return "USD"


def _extract_first(patterns: list[str], text: str) -> str | None:
    for pat in patterns:
        m = re.search(pat, text, flags=re.IGNORECASE | re.MULTILINE)
        if m:
            val = re.sub(r"\s+", " ", m.group(1)).strip(" :#-\t")
            if val:
                return val
    return None


def _reconcile(
    line_items: list[dict[str, Any]],
    subtotal: float | None,
    tax_amount: float | None,
    discount_amount: float | None,
    grand_total: float | None,
    tolerance: float = 0.02,
) -> dict[str, Any]:
    warnings: list[str] = []
    computed_line_sum = round(sum(float(item["lineTotal"]) for item in line_items if item.get("lineTotal") is not None), 2)

    line_items_match_subtotal: bool | None = None
    if line_items and subtotal is not None:
        diff_sub = round(subtotal - computed_line_sum, 2)
        line_items_match_subtotal = abs(diff_sub) <= tolerance
        if not line_items_match_subtotal:
            warnings.append(
                f"Line items sum ({computed_line_sum:.2f}) differs from stated subtotal ({subtotal:.2f}) by {diff_sub:+.2f}."
            )

    base = subtotal if subtotal is not None else (computed_line_sum if line_items else None)
    tax = tax_amount or 0.0
    discount = discount_amount or 0.0
    expected_grand_total = round(base + tax - discount, 2) if base is not None else None

    discrepancy: float | None = None
    totals_match: bool | None = None
    if expected_grand_total is not None and grand_total is not None:
        discrepancy = round(grand_total - expected_grand_total, 2)
        totals_match = abs(discrepancy) <= tolerance
        if not totals_match:
            warnings.append(
                f"Stated grand total ({grand_total:.2f}) differs from subtotal+tax-discount ({expected_grand_total:.2f}) by {discrepancy:+.2f}."
            )
    elif grand_total is None:
        warnings.append("Could not detect grand total.")

    is_balanced = bool(
        (totals_match is True)
        and (line_items_match_subtotal is not False)
    )

    return {
        "isBalanced": is_balanced,
        "computedLineItemsSum": computed_line_sum if line_items else None,
        "expectedGrandTotal": expected_grand_total,
        "discrepancyAmount": discrepancy,
        "lineItemsMatchSubtotal": line_items_match_subtotal,
        "totalsMatch": totals_match,
        "tolerance": tolerance,
        "warnings": warnings,
    }


def extract_invoice_from_text(
    text: str,
    source: str = "inline_text",
    document_type: str = "text",
    tolerance: float = 0.02,
    html_line_items: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Parse normalized invoice text into structured fields + arithmetic verification."""
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines() if ln.strip()]
    normalized = "\n".join(lines)
    currency = _detect_currency(normalized)

    invoice_number = _extract_first(
        [
            r"Invoice\s*(?:Number|No\.?|#)\s*[:#-]?\s*([A-Z0-9][A-Z0-9\-/_]{2,32})",
            r"\bInvoice\s+(?=[A-Z0-9\-/_]*\d)([A-Z0-9][A-Z0-9\-/_]{2,32})\b",
            r"\b(INV[-_#][A-Z0-9\-]{2,24})\b",
        ],
        normalized,
    )
    issue_date = _extract_first(
        [
            r"(?:Invoice\s*Date|Issue\s*Date|Date\s*Issued|Date)\s*[:\-]?\s*(\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4})",
        ],
        normalized,
    )
    due_date = _extract_first(
        [
            r"(?:Due\s*Date|Payment\s*Due)\s*[:\-]?\s*(\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4})",
        ],
        normalized,
    )
    vendor_name = _extract_first(
        [
            r"^(?:From|Vendor|Supplier)\s*[:\-]\s*(.+)$",
        ],
        normalized,
    )
    if not vendor_name and lines:
        for candidate in lines[:4]:
            if not re.match(r"^(invoice|receipt|bill\s*to|date)", candidate, flags=re.IGNORECASE):
                vendor_name = candidate
                break

    bill_to = _extract_first(
        [
            r"(?:Bill\s*To|Billed\s*To|Customer)\s*[:\-]\s*(.+)$",
            r"(?:Bill\s*To|Billed\s*To)\s*\n([^\n]+)",
        ],
        normalized,
    )

    # Extract line items from text if not already parsed from structured HTML table
    line_items: list[dict[str, Any]] = list(html_line_items or [])
    if not line_items:
        amt_pat = r"(?:\d{1,3}(?:\.\d{3})+,\d{2}|\d{1,3}(?:,\d{3})+\.\d{2}|\d+,\d{2}|\d+\.\d{2})"
        # Single-line row: "Description text  2  $150.00  $300.00" or EU "Description  2  €625,00  €1.250,00"
        row_re = re.compile(
            r"^(?P<desc>[A-Za-z0-9][A-Za-z0-9 &/.,()\-+]{2,120}?)\s+"
            r"(?P<qty>\d+(?:[.,]\d+)?)\s+"
            rf"[$€£¥₫]?\s*(?P<unit>{amt_pat})\s+"
            rf"[$€£¥₫]?\s*(?P<total>{amt_pat})$"
        )
        # Wrapped numeric-only tail row preceded by 1-2 description lines
        tail_re = re.compile(
            r"^(?P<qty>\d+(?:[.,]\d+)?)\s+"
            rf"[$€£¥₫]?\s*(?P<unit>{amt_pat})\s+"
            rf"[$€£¥₫]?\s*(?P<total>{amt_pat})$"
        )
        skip_line_re = re.compile(
            r"^(subtotal|sub-total|tax|sales\s*tax|vat|gst|discount|total|grand\s*total|balance|amount\s*due|"
            r"invoice|issue\s*date|due\s*date|bill\s*to|billed\s*to|from|vendor|supplier|description|qty|quantity|unit\s*price)\b",
            re.IGNORECASE,
        )
        consumed_indices: set[int] = set()
        for idx, ln in enumerate(lines):
            if skip_line_re.match(ln):
                continue
            m = row_re.match(ln)
            if m:
                qty = float(m.group("qty").replace(",", "."))
                unit = _normalize_money_number(m.group("unit"))
                total = _normalize_money_number(m.group("total"))
                line_items.append(
                    {
                        "description": m.group("desc").strip(),
                        "quantity": qty,
                        "unitPrice": unit,
                        "lineTotal": total,
                    }
                )
                consumed_indices.add(idx)
                continue

            tm = tail_re.match(ln)
            if tm and idx > 0:
                desc_parts: list[str] = []
                back = idx - 1
                while back >= 0 and len(desc_parts) < 3 and back not in consumed_indices:
                    cand = lines[back]
                    if skip_line_re.match(cand) or row_re.match(cand) or tail_re.match(cand):
                        break
                    if back == 0 and vendor_name and cand == vendor_name:
                        break
                    desc_parts.append(cand)
                    consumed_indices.add(back)
                    back -= 1
                desc_text = " ".join(reversed(desc_parts)).strip()
                if desc_text:
                    qty = float(tm.group("qty").replace(",", "."))
                    unit = _normalize_money_number(tm.group("unit"))
                    total = _normalize_money_number(tm.group("total"))
                    line_items.append(
                        {
                            "description": desc_text,
                            "quantity": qty,
                            "unitPrice": unit,
                            "lineTotal": total,
                        }
                    )
                    consumed_indices.add(idx)

    subtotal = _parse_money(_extract_first([r"(?:Sub\s*-?\s*total)\s*[:\-]?\s*([^\n]+)"], normalized))
    tax_amount = _parse_money(
        _extract_first([r"(?:Sales\s*Tax|Tax|VAT|GST)(?:\s*\([^)]*\)|\s+\d+(?:[.,]\d+)?\s*%)?\s*[:\-]?\s*([^\n]+)"], normalized)
    )
    discount_amount = _parse_money(
        _extract_first([r"(?:Discount)(?:\s*\([^)]*\)|\s+\d+(?:[.,]\d+)?\s*%)?\s*[:\-]?\s*-?([^\n]+)"], normalized)
    )
    grand_total = _parse_money(
        _extract_first(
            [
                r"(?:Grand\s*Total|Total\s*Due|Amount\s*Due|Balance\s*Due)\s*[:\-]?\s*([^\n]+)",
                r"^Total\s*[:\-]?\s*([^\n]+)$",
            ],
            normalized,
        )
    )

    reconciliation = _reconcile(
        line_items=line_items,
        subtotal=subtotal,
        tax_amount=tax_amount,
        discount_amount=discount_amount,
        grand_total=grand_total,
        tolerance=tolerance,
    )

    return {
        "source": source,
        "documentType": document_type,
        "status": "ok",
        "invoiceNumber": invoice_number,
        "issueDate": issue_date,
        "dueDate": due_date,
        "vendorName": vendor_name,
        "billTo": bill_to,
        "currency": currency,
        "lineItems": line_items,
        "subtotal": subtotal,
        "taxAmount": tax_amount,
        "discountAmount": discount_amount,
        "grandTotal": grand_total,
        "reconciliation": reconciliation,
    }


def extract_invoice_from_pdf_bytes(
    pdf_bytes: bytes,
    source: str = "inline.pdf",
    tolerance: float = 0.02,
) -> dict[str, Any]:
    """Extract text from PDF bytes via pypdf and parse structured invoice fields."""
    reader = PdfReader(io.BytesIO(pdf_bytes))
    pages_text: list[str] = []
    for page in reader.pages:
        pages_text.append(page.extract_text() or "")
    combined = "\n".join(pages_text)
    result = extract_invoice_from_text(combined, source=source, document_type="pdf", tolerance=tolerance)
    result["pageCount"] = len(reader.pages)
    if not combined.strip():
        result["status"] = "needs_ocr"
        result["needsOcr"] = True
        result["reconciliation"]["warnings"].insert(
            0,
            "PDF contains no embedded text layer (likely a scanned image); OCR is required.",
        )
    else:
        result["needsOcr"] = False
    return result


def extract_invoice_from_base64_pdf(
    content_base64: str,
    source: str = "inline_base64.pdf",
    tolerance: float = 0.02,
) -> dict[str, Any]:
    raw = base64.b64decode(content_base64, validate=True)
    return extract_invoice_from_pdf_bytes(raw, source=source, tolerance=tolerance)


def extract_invoice_from_html(
    html: str,
    source: str = "inline.html",
    tolerance: float = 0.02,
) -> dict[str, Any]:
    """Extract structured table rows + text fields from HTML invoice."""
    soup = BeautifulSoup(html, "html.parser")
    html_items: list[dict[str, Any]] = []

    for tr in soup.select("table tr"):
        cells = [c.get_text(" ", strip=True) for c in tr.find_all("td")]
        if len(cells) >= 4:
            desc, qty_s, unit_s, tot_s = cells[0], cells[1], cells[2], cells[3]
            unit_val = _parse_money(unit_s)
            tot_val = _parse_money(tot_s)
            try:
                qty_val = float(re.sub(r"[^0-9.]", "", qty_s))
            except ValueError:
                continue
            if desc and unit_val is not None and tot_val is not None:
                html_items.append(
                    {
                        "description": desc,
                        "quantity": qty_val,
                        "unitPrice": unit_val,
                        "lineTotal": tot_val,
                    }
                )

    text = soup.get_text("\n", strip=True)
    return extract_invoice_from_text(
        text,
        source=source,
        document_type="html",
        tolerance=tolerance,
        html_line_items=html_items,
    )
