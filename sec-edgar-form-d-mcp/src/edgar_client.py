"""Zero-proxy SEC EDGAR Form D / Form D-A search and XML parser."""

from __future__ import annotations

import asyncio
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx


EFTS_SEARCH_URL = "https://efts.sec.gov/LATEST/search-index"
SEC_ARCHIVES_BASE = "https://www.sec.gov/Archives/edgar/data"
DEFAULT_SEC_USER_AGENT = "SecEdgarFormDMCP/1.0 (apify-actor@example.com)"


def _xml_text(root: ET.Element | None, path: str) -> str | None:
    if root is None:
        return None
    el = root.find(path)
    if el is None or el.text is None:
        return None
    text = el.text.strip()
    return text if text else None


def _parse_money(value: str | None) -> tuple[float | None, bool]:
    """Parse SEC dollar field. Returns (amount_usd, is_indefinite)."""
    if not value:
        return None, False
    norm = value.strip().lower()
    if norm == "indefinite":
        return None, True
    try:
        return float(norm.replace(",", "").replace("$", "")), False
    except ValueError:
        return None, False


def _parse_int(value: str | None) -> int | None:
    if not value:
        return None
    try:
        return int(float(value.strip().replace(",", "")))
    except ValueError:
        return None


def _parse_bool(value: str | None) -> bool | None:
    if not value:
        return None
    low = value.strip().lower()
    if low in {"true", "1", "yes"}:
        return True
    if low in {"false", "0", "no"}:
        return False
    return None


def build_primary_xml_url(cik: str, accession_number: str, filename: str = "primary_doc.xml") -> str:
    cik_num = str(int(cik.strip()))
    adsh_nodash = accession_number.strip().replace("-", "")
    return f"{SEC_ARCHIVES_BASE}/{cik_num}/{adsh_nodash}/{filename}"


def _strip_xml_namespaces(root: ET.Element) -> None:
    for el in root.iter():
        if isinstance(el.tag, str) and "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]


def parse_form_d_xml(
    xml_text: str,
    accession_number: str = "",
    file_date: str = "",
    xml_url: str = "",
) -> dict[str, Any]:
    """Parse an official SEC EDGAR Form D / Form D-A primary_doc.xml document."""
    root = ET.fromstring(xml_text.strip())
    _strip_xml_namespaces(root)

    issuer = root.find("primaryIssuer")
    offering = root.find("offeringData")

    cik = (_xml_text(issuer, "cik") or "").zfill(10) if _xml_text(issuer, "cik") else ""
    entity_name = _xml_text(issuer, "entityName") or ""

    year_val = _xml_text(issuer, "yearOfInc/value")
    over_five = _parse_bool(_xml_text(issuer, "yearOfInc/overFiveYears"))
    within_five = _parse_bool(_xml_text(issuer, "yearOfInc/withinFiveYears"))

    industry_group = _xml_text(offering, "industryGroup/industryGroupType") or ""
    investment_fund_type = _xml_text(offering, "industryGroup/investmentFundInfo/investmentFundType")
    is_40_act = _parse_bool(_xml_text(offering, "industryGroup/investmentFundInfo/is40Act"))

    exemptions = [
        el.text.strip()
        for el in (offering.findall("federalExemptionsExclusions/item") if offering is not None else [])
        if el.text and el.text.strip()
    ]

    is_amendment = bool(_parse_bool(_xml_text(offering, "typeOfFiling/newOrAmendment/isAmendment")))
    first_sale_date = _xml_text(offering, "typeOfFiling/dateOfFirstSale/value")
    first_sale_yet_to_occur = bool(_parse_bool(_xml_text(offering, "typeOfFiling/dateOfFirstSale/yetToOccur")))

    securities_offered: list[str] = []
    sec_node = offering.find("typesOfSecuritiesOffered") if offering is not None else None
    if sec_node is not None:
        for child in sec_node:
            if child.tag.startswith("is") and _parse_bool(child.text):
                securities_offered.append(child.tag[2:].replace("Type", ""))

    offering_amt, is_indefinite = _parse_money(_xml_text(offering, "offeringSalesAmounts/totalOfferingAmount"))
    amount_sold, _ = _parse_money(_xml_text(offering, "offeringSalesAmounts/totalAmountSold"))
    remaining_amt, remaining_indef = _parse_money(_xml_text(offering, "offeringSalesAmounts/totalRemaining"))
    min_invest, _ = _parse_money(_xml_text(offering, "minimumInvestmentAccepted"))
    total_investors = _parse_int(_xml_text(offering, "investors/totalNumberAlreadyInvested"))
    has_non_accredited = _parse_bool(_xml_text(offering, "investors/hasNonAccreditedInvestors"))

    executives: list[dict[str, Any]] = []
    for person in root.findall("relatedPersonsList/relatedPersonInfo"):
        first = _xml_text(person, "relatedPersonName/firstName") or ""
        last = _xml_text(person, "relatedPersonName/lastName") or ""
        rels = [
            el.text.strip()
            for el in person.findall("relatedPersonRelationshipList/relationship")
            if el.text and el.text.strip()
        ]
        executives.append(
            {
                "name": f"{first} {last}".strip(),
                "relationships": rels,
                "city": _xml_text(person, "relatedPersonAddress/city"),
                "stateOrCountry": _xml_text(person, "relatedPersonAddress/stateOrCountry"),
            }
        )

    return {
        "accessionNumber": accession_number,
        "cik": cik,
        "formType": _xml_text(root, "submissionType") or "D",
        "schemaVersion": _xml_text(root, "schemaVersion"),
        "fileDate": file_date,
        "entityName": entity_name,
        "entityType": _xml_text(issuer, "entityType") or "",
        "jurisdictionOfInc": _xml_text(issuer, "jurisdictionOfInc") or "",
        "yearOfInc": _parse_int(year_val),
        "withinFiveYears": within_five,
        "overFiveYears": over_five,
        "street1": _xml_text(issuer, "issuerAddress/street1"),
        "city": _xml_text(issuer, "issuerAddress/city") or "",
        "stateOrCountry": _xml_text(issuer, "issuerAddress/stateOrCountry") or "",
        "zipCode": _xml_text(issuer, "issuerAddress/zipCode"),
        "phone": _xml_text(issuer, "issuerPhoneNumber"),
        "industryGroup": industry_group,
        "investmentFundType": investment_fund_type,
        "is40Act": is_40_act,
        "revenueRange": _xml_text(offering, "issuerSize/revenueRange"),
        "federalExemptions": exemptions,
        "isAmendment": is_amendment,
        "dateOfFirstSale": first_sale_date,
        "firstSaleYetToOccur": first_sale_yet_to_occur,
        "securitiesOffered": securities_offered,
        "totalOfferingAmountUsd": offering_amt,
        "isIndefiniteOffering": is_indefinite,
        "totalAmountSoldUsd": amount_sold,
        "totalRemainingUsd": remaining_amt,
        "isRemainingIndefinite": remaining_indef,
        "minimumInvestmentUsd": min_invest,
        "totalInvestors": total_investors,
        "hasNonAccreditedInvestors": has_non_accredited,
        "executives": executives,
        "xmlUrl": xml_url,
    }


class SecEdgarClient:
    """Rate-limited (<= 7 req/s), zero-proxy async client for official SEC EDGAR APIs."""

    def __init__(
        self,
        user_agent: str = DEFAULT_SEC_USER_AGENT,
        min_request_interval: float = 0.14,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.user_agent = user_agent or DEFAULT_SEC_USER_AGENT
        self._min_interval = max(0.0, min_request_interval)
        self._transport = transport
        self._last_ts = 0.0
        self._lock = asyncio.Lock()

    async def _throttle(self) -> None:
        if self._min_interval <= 0:
            return
        async with self._lock:
            now = time.monotonic()
            wait = self._min_interval - (now - self._last_ts)
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_ts = time.monotonic()

    async def _get_with_retry(self, client: httpx.AsyncClient, url: str, params: dict[str, Any] | None = None) -> httpx.Response:
        for attempt in range(4):
            await self._throttle()
            resp = await client.get(url, params=params)
            if resp.status_code == 200:
                return resp
            if resp.status_code in {429, 500, 502, 503, 504} and attempt < 3:
                await asyncio.sleep(0.4 * (2**attempt))
                continue
            resp.raise_for_status()
        raise RuntimeError(f"Failed SEC request after retries: {url}")

    async def search_and_parse_form_d(
        self,
        start_date: str | None = None,
        end_date: str | None = None,
        query: str = "",
        forms: list[str] | None = None,
        max_filings: int = 10,
        min_amount_sold_usd: float = 0.0,
        exclude_pooled_funds: bool = False,
    ) -> dict[str, Any]:
        today = datetime.now(timezone.utc).date()
        cleaned_start = start_date.strip() if isinstance(start_date, str) else ""
        cleaned_end = end_date.strip() if isinstance(end_date, str) else ""
        if cleaned_end:
            resolved_end = cleaned_end
            try:
                end_anchor = date.fromisoformat(cleaned_end)
            except ValueError:
                end_anchor = today
        else:
            resolved_end = today.isoformat()
            end_anchor = today
        resolved_start = cleaned_start or (end_anchor - timedelta(days=7)).isoformat()
        resolved_forms = forms or ["D", "D/A"]
        limit = max(1, min(int(max_filings), 200))

        params: dict[str, Any] = {
            "forms": ",".join(resolved_forms),
            "dateRange": "custom",
            "startdt": resolved_start,
            "enddt": resolved_end,
            "from": 0,
            "size": min(max(limit * 2, 20), 100),
        }
        if query.strip():
            params["q"] = query.strip()

        headers = {
            "User-Agent": self.user_agent,
            "Accept": "application/json, application/xml, text/xml",
        }

        filings: list[dict[str, Any]] = []
        errors: list[dict[str, str]] = []
        total_matching = 0
        page_size = min(max(limit * 2, 20), 100)
        max_pages = 5 if (exclude_pooled_funds or min_amount_sold_usd > 0) else 2

        async with httpx.AsyncClient(
            headers=headers,
            timeout=20.0,
            follow_redirects=True,
            transport=self._transport,
        ) as client:
            for page_idx in range(max_pages):
                if len(filings) >= limit:
                    break
                page_params = {**params, "from": page_idx * page_size, "size": page_size}
                search_resp = await self._get_with_retry(client, EFTS_SEARCH_URL, params=page_params)
                data = search_resp.json()
                hits_obj = data.get("hits", {})
                total_obj = hits_obj.get("total", {})
                if page_idx == 0:
                    total_matching = total_obj.get("value", 0) if isinstance(total_obj, dict) else int(total_obj or 0)
                hits = hits_obj.get("hits", [])
                if not hits:
                    break

                for hit in hits:
                    if len(filings) >= limit:
                        break
                    src = hit.get("_source", {})
                    ciks = src.get("ciks") or []
                    adsh = src.get("adsh") or ""
                    if not ciks or not adsh:
                        continue

                    hit_id = str(hit.get("_id", ""))
                    filename = hit_id.split(":", 1)[1] if ":" in hit_id and hit_id.endswith(".xml") else "primary_doc.xml"
                    xml_url = build_primary_xml_url(ciks[0], adsh, filename=filename)

                    try:
                        xml_resp = await self._get_with_retry(client, xml_url)
                        parsed = parse_form_d_xml(
                            xml_resp.text,
                            accession_number=adsh,
                            file_date=str(src.get("file_date", "")),
                            xml_url=xml_url,
                        )
                    except Exception as exc:  # noqa: BLE001
                        errors.append({"accessionNumber": adsh, "xmlUrl": xml_url, "error": str(exc)})
                        continue

                    if exclude_pooled_funds and parsed.get("industryGroup", "").lower() == "pooled investment fund":
                        continue
                    sold = parsed.get("totalAmountSoldUsd") or 0.0
                    if min_amount_sold_usd > 0 and sold < min_amount_sold_usd:
                        continue

                    filings.append(parsed)

                if (page_idx + 1) * page_size >= total_matching:
                    break

        return {
            "totalMatchingInEdgar": total_matching,
            "returnedCount": len(filings),
            "startDate": resolved_start,
            "endDate": resolved_end,
            "filings": filings,
            "errors": errors,
        }
