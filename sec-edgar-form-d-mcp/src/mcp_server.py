"""Standby HTTP + Model Context Protocol (MCP) JSON-RPC 2.0 server for SEC EDGAR Form D."""

from __future__ import annotations

import inspect
import json
import xml.etree.ElementTree as ET
from typing import Any, Awaitable, Callable

from fastapi import FastAPI, Header, Query, Request, Response
from fastapi.responses import JSONResponse

from .edgar_client import SecEdgarClient, parse_form_d_xml

ChargeFn = Callable[..., Awaitable[Any]]


MCP_TOOLS = [
    {
        "name": "search_form_d_filings",
        "description": "Search and parse live SEC EDGAR Form D / D-A startup funding filings directly from official SEC XML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "startDate": {"type": "string", "description": "YYYY-MM-DD start date"},
                "endDate": {"type": "string", "description": "YYYY-MM-DD end date"},
                "query": {"type": "string", "description": "Optional full-text query"},
                "maxFilings": {"type": "integer", "default": 5, "minimum": 1, "maximum": 50},
                "minAmountSoldUsd": {"type": "number", "default": 0},
                "excludePooledFunds": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "parse_form_d_xml",
        "description": "Parse raw SEC EDGAR Form D primary_doc.xml content into normalized JSON funding metrics.",
        "inputSchema": {
            "type": "object",
            "required": ["xml"],
            "properties": {
                "xml": {"type": "string", "description": "Raw SEC Form D XML string"},
                "accessionNumber": {"type": "string"},
                "fileDate": {"type": "string"},
            },
        },
    },
]


def create_mcp_app(
    client: SecEdgarClient | None = None,
    charge_fn: ChargeFn | None = None,
) -> FastAPI:
    edgar = client or SecEdgarClient()
    app = FastAPI(title="SEC EDGAR Form D MCP Server", version="1.0.0")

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
        await _charge("filing-parsed", len(result["filings"]), request_id=x_actor_request_id)
        return result

    @app.post("/mcp")
    async def mcp_rpc(
        request: Request,
        x_actor_request_id: str | None = Header(default=None, alias="x-actor-request-id"),
    ) -> Response:
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001
            return JSONResponse(
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": "Parse error: invalid JSON payload"},
                },
                status_code=400,
            )

        if not isinstance(body, dict):
            return JSONResponse(
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32600, "message": "Invalid Request: expected JSON object"},
                },
                status_code=400,
            )

        req_id = body.get("id")
        method = body.get("method", "")
        params = body.get("params") or {}

        # Standard MCP JSON-RPC notifications (no id) must not return an error
        if method.startswith("notifications/") or (method == "notifications/initialized"):
            return Response(status_code=202)

        if method == "ping":
            return JSONResponse({"jsonrpc": "2.0", "id": req_id, "result": {}})

        if method == "initialize":
            return JSONResponse(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "protocolVersion": "2024-11-05",
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": "sec-edgar-form-d-mcp", "version": "1.0.0"},
                    },
                }
            )

        if method == "tools/list":
            return JSONResponse({"jsonrpc": "2.0", "id": req_id, "result": {"tools": MCP_TOOLS}})

        if method == "tools/call":
            tool_name = params.get("name")
            args = params.get("arguments") or {}

            if tool_name == "search_form_d_filings":
                try:
                    max_f = int(args.get("maxFilings", 5))
                    min_sold = float(args.get("minAmountSoldUsd", 0.0))
                except (TypeError, ValueError) as exc:
                    return JSONResponse(
                        {
                            "jsonrpc": "2.0",
                            "id": req_id,
                            "error": {"code": -32602, "message": f"Invalid arguments: {exc}"},
                        }
                    )
                data = await edgar.search_and_parse_form_d(
                    start_date=args.get("startDate"),
                    end_date=args.get("endDate"),
                    query=str(args.get("query", "")),
                    max_filings=max_f,
                    min_amount_sold_usd=min_sold,
                    exclude_pooled_funds=bool(args.get("excludePooledFunds", False)),
                )
                await _charge("mcp-tool-call", 1, request_id=x_actor_request_id)
                await _charge("filing-parsed", len(data["filings"]), request_id=x_actor_request_id)
                return JSONResponse(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {"content": [{"type": "text", "text": json.dumps(data)}]},
                    }
                )

            if tool_name == "parse_form_d_xml":
                xml_raw = args.get("xml", "")
                if not xml_raw or not isinstance(xml_raw, str):
                    return JSONResponse(
                        {
                            "jsonrpc": "2.0",
                            "id": req_id,
                            "error": {"code": -32602, "message": "Missing required argument: xml"},
                        }
                    )
                try:
                    parsed = parse_form_d_xml(
                        xml_raw,
                        accession_number=str(args.get("accessionNumber", "")),
                        file_date=str(args.get("fileDate", "")),
                    )
                except ET.ParseError as exc:
                    return JSONResponse(
                        {
                            "jsonrpc": "2.0",
                            "id": req_id,
                            "error": {"code": -32602, "message": f"Malformed Form D XML: {exc}"},
                        }
                    )
                await _charge("mcp-tool-call", 1, request_id=x_actor_request_id)
                await _charge("filing-parsed", 1, request_id=x_actor_request_id)
                return JSONResponse(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {"content": [{"type": "text", "text": json.dumps(parsed)}]},
                    }
                )

            return JSONResponse(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Unknown tool: {tool_name}"},
                }
            )

        return JSONResponse(
            {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            }
        )

    return app
