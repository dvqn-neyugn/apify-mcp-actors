"""Standby HTTP + stdio Model Context Protocol (MCP) JSON-RPC 2.0 server for SEC EDGAR Form D."""

from __future__ import annotations

import inspect
import json
import math
import xml.etree.ElementTree as ET
from typing import Any, Awaitable, Callable

import httpx
from fastapi import FastAPI, Header, Query, Request, Response
from fastapi.responses import JSONResponse

from .edgar_client import SecEdgarClient, parse_form_d_xml

ChargeFn = Callable[..., Awaitable[Any]]

MCP_PROTOCOL_VERSION = "2024-11-05"
SUPPORTED_PROTOCOL_VERSIONS = ("2024-11-05", "2025-03-26", "2025-06-18")
SERVER_INFO = {"name": "sec-edgar-form-d-mcp", "version": "1.0.0"}

READ_ONLY_ANNOTATIONS: dict[str, bool] = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": True,
}

MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "search_form_d_filings",
        "description": (
            "Search official SEC EDGAR Form D and Form D/A private placement filings by date window, "
            "keyword, minimum amount raised, and operating-startup filter, then fetch and parse each "
            "filing's official primary_doc.xml into normalized JSON."
        ),
        "annotations": dict(READ_ONLY_ANNOTATIONS),
        "inputSchema": {
            "type": "object",
            "properties": {
                "startDate": {
                    "type": "string",
                    "description": "Inclusive start filing date in YYYY-MM-DD format (defaults to 7 days ago when omitted).",
                },
                "endDate": {
                    "type": "string",
                    "description": "Inclusive end filing date in YYYY-MM-DD format (defaults to today UTC when omitted).",
                },
                "query": {
                    "type": "string",
                    "description": "Optional full-text SEC EFTS keyword query (e.g., company name, sector, or 'AI').",
                },
                "maxFilings": {
                    "type": "integer",
                    "default": 5,
                    "minimum": 1,
                    "maximum": 50,
                    "description": "Maximum number of matching Form D XML filings to fetch and parse (1 to 50).",
                },
                "minAmountSoldUsd": {
                    "type": "number",
                    "default": 0,
                    "minimum": 0,
                    "description": "Minimum total amount sold in USD required to keep a filing in results.",
                },
                "excludePooledFunds": {
                    "type": "boolean",
                    "default": False,
                    "description": "When true, excludes Pooled Investment Funds (VC/hedge/PE funds) to isolate operating startups.",
                },
            },
        },
    },
    {
        "name": "parse_form_d_xml",
        "description": (
            "Parse raw official SEC EDGAR Form D primary_doc.xml content into structured JSON funding "
            "metrics, issuer details, federal exemptions, investor counts, and executive contacts."
        ),
        "annotations": dict(READ_ONLY_ANNOTATIONS),
        "inputSchema": {
            "type": "object",
            "required": ["xml"],
            "properties": {
                "xml": {
                    "type": "string",
                    "description": "Raw SEC EDGAR Form D XML document string (primary_doc.xml).",
                },
                "accessionNumber": {
                    "type": "string",
                    "description": "Optional SEC accession number (e.g., 0001999999-26-000001) to attach to the output record.",
                },
                "fileDate": {
                    "type": "string",
                    "description": "Optional SEC filing date (YYYY-MM-DD) to attach to the output record.",
                },
            },
        },
    },
]


def parse_error_response() -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": None,
        "error": {"code": -32700, "message": "Parse error: invalid JSON payload"},
    }


def _make_charge_adapter(charge_fn: ChargeFn | None) -> Callable[[str, int, str | None], Awaitable[None]]:
    accepts_request_id = False
    if charge_fn is not None:
        sig = inspect.signature(charge_fn)
        accepts_request_id = "request_id" in sig.parameters or any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
        )

    async def _charge(event_name: str, count: int = 1, request_id: str | None = None) -> None:
        if charge_fn is not None and count > 0:
            if accepts_request_id and request_id is not None:
                await charge_fn(event_name, count, request_id=request_id)
            else:
                await charge_fn(event_name, count)

    return _charge


async def dispatch_mcp_message(
    body: Any,
    edgar: SecEdgarClient,
    charge_fn: ChargeFn | None = None,
    request_id: str | None = None,
) -> tuple[dict[str, Any] | None, int]:
    """Dispatch a single decoded JSON-RPC 2.0 MCP message.

    Returns ``(response_dict_or_none, http_status_code)``.
    When ``response_dict_or_none`` is ``None`` (e.g. JSON-RPC notifications),
    HTTP returns 202 Accepted and stdio writes nothing to stdout.
    """
    if not isinstance(body, dict):
        return (
            {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32600, "message": "Invalid Request: expected JSON object"},
            },
            400,
        )

    req_id = body.get("id")
    method = body.get("method")
    if not isinstance(method, str) or not method:
        return (
            {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32600, "message": "Invalid Request: missing string method"},
            },
            400,
        )

    raw_params = body.get("params")
    if raw_params is None:
        params: dict[str, Any] = {}
    elif isinstance(raw_params, dict):
        params = raw_params
    else:
        return (
            {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32602, "message": "Invalid params: expected JSON object"},
            },
            200,
        )

    # Standard JSON-RPC 2.0 & MCP notifications (missing "id" or notifications/*) must never return a response body
    if method.startswith("notifications/") or "id" not in body:
        return None, 202

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}, 200

    if method == "initialize":
        requested_ver = params.get("protocolVersion")
        negotiated_ver = (
            requested_ver
            if isinstance(requested_ver, str) and requested_ver in SUPPORTED_PROTOCOL_VERSIONS
            else MCP_PROTOCOL_VERSION
        )
        return (
            {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": negotiated_ver,
                    "capabilities": {"tools": {}, "resources": {}, "prompts": {}},
                    "serverInfo": dict(SERVER_INFO),
                },
            },
            200,
        )

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": MCP_TOOLS}}, 200

    if method == "resources/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"resources": []}}, 200

    if method == "resources/templates/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"resourceTemplates": []}}, 200

    if method == "prompts/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"prompts": []}}, 200

    if method == "tools/call":
        charge = _make_charge_adapter(charge_fn)
        tool_name = params.get("name")
        raw_args = params.get("arguments")
        if raw_args is None:
            args: dict[str, Any] = {}
        elif isinstance(raw_args, dict):
            args = raw_args
        else:
            return (
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32602, "message": "Invalid arguments: expected JSON object"},
                },
                200,
            )

        if tool_name == "search_form_d_filings":
            try:
                raw_max = 5 if args.get("maxFilings") is None else args.get("maxFilings")
                raw_min = 0.0 if args.get("minAmountSoldUsd") is None else args.get("minAmountSoldUsd")
                raw_exclude = False if args.get("excludePooledFunds") is None else args.get("excludePooledFunds")
                if isinstance(raw_max, bool) or isinstance(raw_min, bool):
                    raise ValueError("Boolean is not a valid numeric argument")
                if not isinstance(raw_exclude, bool):
                    raise ValueError("excludePooledFunds must be a boolean")
                if isinstance(raw_max, float):
                    if not math.isfinite(raw_max) or not raw_max.is_integer():
                        raise ValueError("maxFilings must be an integer between 1 and 50")
                max_f = int(raw_max)
                min_sold = float(raw_min)
                if not math.isfinite(min_sold):
                    raise ValueError("minAmountSoldUsd must be a finite number")
                if max_f < 1 or max_f > 50:
                    raise ValueError("maxFilings must be between 1 and 50")
                if min_sold < 0:
                    raise ValueError("minAmountSoldUsd must be >= 0")
            except (TypeError, ValueError) as exc:
                return (
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32602, "message": f"Invalid arguments: {exc}"},
                    },
                    200,
                )

            try:
                raw_query = args.get("query")
                data = await edgar.search_and_parse_form_d(
                    start_date=args.get("startDate"),
                    end_date=args.get("endDate"),
                    query="" if raw_query is None else str(raw_query),
                    max_filings=max_f,
                    min_amount_sold_usd=min_sold,
                    exclude_pooled_funds=raw_exclude,
                )
            except httpx.HTTPError as exc:
                return (
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32603, "message": f"Upstream SEC EDGAR request failed: {exc}"},
                    },
                    200,
                )

            await charge("mcp-tool-call", 1, request_id)
            await charge("filing-parsed", len(data["filings"]), request_id)
            return (
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {"content": [{"type": "text", "text": json.dumps(data)}]},
                },
                200,
            )

        if tool_name == "parse_form_d_xml":
            xml_raw = args.get("xml", "")
            if not xml_raw or not isinstance(xml_raw, str):
                return (
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32602, "message": "Missing required argument: xml"},
                    },
                    200,
                )
            try:
                raw_acc = args.get("accessionNumber")
                raw_fdate = args.get("fileDate")
                parsed = parse_form_d_xml(
                    xml_raw,
                    accession_number="" if raw_acc is None else str(raw_acc),
                    file_date="" if raw_fdate is None else str(raw_fdate),
                )
            except ET.ParseError as exc:
                return (
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32602, "message": f"Malformed Form D XML: {exc}"},
                    },
                    200,
                )
            await charge("mcp-tool-call", 1, request_id)
            await charge("filing-parsed", 1, request_id)
            return (
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {"content": [{"type": "text", "text": json.dumps(parsed)}]},
                },
                200,
            )

        return (
            {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Unknown tool: {tool_name}"},
            },
            200,
        )

    return (
        {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        },
        200,
    )


def create_mcp_app(
    client: SecEdgarClient | None = None,
    charge_fn: ChargeFn | None = None,
) -> FastAPI:
    edgar = client or SecEdgarClient()
    app = FastAPI(title="SEC EDGAR Form D MCP Server", version="1.0.0")
    charge = _make_charge_adapter(charge_fn)

    @app.get("/")
    async def root(
        x_apify_container_server_readiness_probe: str | None = Header(
            default=None, alias="x-apify-container-server-readiness-probe"
        )
    ) -> dict[str, Any]:
        return {
            "status": "ready",
            "service": "sec-edgar-form-d-mcp",
            "readinessProbe": bool(x_apify_container_server_readiness_probe),
            "mcpEndpoint": "/mcp",
            "restEndpoint": "/filings",
        }

    @app.get("/filings")
    async def get_filings(
        startDate: str | None = Query(default=None),
        endDate: str | None = Query(default=None),
        query: str = Query(default=""),
        maxFilings: int = Query(default=10, ge=1, le=50),
        minAmountSoldUsd: float = Query(default=0.0, ge=0.0),
        excludePooledFunds: bool = Query(default=False),
        x_actor_request_id: str | None = Header(default=None, alias="x-actor-request-id"),
    ) -> dict[str, Any]:
        result = await edgar.search_and_parse_form_d(
            start_date=startDate,
            end_date=endDate,
            query=query,
            max_filings=maxFilings,
            min_amount_sold_usd=minAmountSoldUsd,
            exclude_pooled_funds=excludePooledFunds,
        )
        await charge("filing-parsed", len(result["filings"]), x_actor_request_id)
        return result

    @app.post("/mcp")
    async def mcp_rpc(
        request: Request,
        x_actor_request_id: str | None = Header(default=None, alias="x-actor-request-id"),
    ) -> Response:
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001
            return JSONResponse(parse_error_response(), status_code=400)

        payload, status_code = await dispatch_mcp_message(
            body,
            edgar=edgar,
            charge_fn=charge_fn,
            request_id=x_actor_request_id,
        )
        if payload is None:
            return Response(status_code=status_code)
        return JSONResponse(payload, status_code=status_code)

    return app
