"""Apify Actor entrypoint supporting Batch Dataset runs, Standby HTTP MCP, and stdio MCP modes."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

from .edgar_client import DEFAULT_SEC_USER_AGENT, SecEdgarClient
from .mcp_server import create_mcp_app, dispatch_mcp_message, parse_error_response


async def run_batch_actor(
    actor_input: dict[str, Any],
    charge_fn: Any = None,
    push_fn: Any = None,
    client: SecEdgarClient | None = None,
) -> dict[str, Any]:
    edgar_client = client or SecEdgarClient(user_agent=str(actor_input.get("secUserAgent") or DEFAULT_SEC_USER_AGENT))
    if charge_fn:
        start_charge = await charge_fn("actor-start", 1)
        if getattr(start_charge, "event_charge_limit_reached", False):
            return {"totalMatchingInEdgar": 0, "returnedCount": 0, "filings": [], "errors": []}

    def _is_unset(val: Any) -> bool:
        return val is None or (isinstance(val, str) and not val.strip())

    raw_max = actor_input.get("maxFilings")
    if _is_unset(raw_max):
        raw_max = actor_input.get("maxResults")
    max_filings = 10 if _is_unset(raw_max) else int(raw_max)

    raw_min = actor_input.get("minAmountSoldUsd")
    min_sold = 0.0 if _is_unset(raw_min) else float(raw_min)

    result = await edgar_client.search_and_parse_form_d(
        start_date=actor_input.get("startDate"),
        end_date=actor_input.get("endDate"),
        query=str(actor_input.get("query") or ""),
        forms=actor_input.get("forms") or ["D", "D/A"],
        max_filings=max_filings,
        min_amount_sold_usd=min_sold,
        exclude_pooled_funds=bool(actor_input.get("excludePooledFunds", False)),
    )

    for filing in result["filings"]:
        if push_fn:
            await push_fn(filing)
        if charge_fn:
            charge_res = await charge_fn("filing-parsed", 1)
            if getattr(charge_res, "event_charge_limit_reached", False):
                break

    return result


async def run_stdio_server(client: SecEdgarClient | None = None) -> None:
    """Run newline-delimited JSON-RPC 2.0 MCP server over stdin/stdout with strict stdout purity.

    All diagnostics are routed strictly to ``sys.stderr`` so ``sys.stdout`` emits ONLY
    valid JSON-RPC 2.0 response frames (one JSON object per line).
    """
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    logging.basicConfig(
        stream=sys.stderr,
        level=logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
        force=True,
    )
    logger = logging.getLogger("sec_edgar_mcp.stdio")
    edgar = client or SecEdgarClient(user_agent=os.getenv("SEC_USER_AGENT") or DEFAULT_SEC_USER_AGENT)

    while True:
        raw_line = await asyncio.to_thread(sys.stdin.readline)
        if raw_line == "":
            break

        line = raw_line.strip()
        if not line:
            continue

        try:
            body = json.loads(line)
        except json.JSONDecodeError:
            sys.stdout.write(json.dumps(parse_error_response(), separators=(",", ":")) + "\n")
            sys.stdout.flush()
            continue

        try:
            response, _status = await dispatch_mcp_message(body, edgar=edgar)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Unhandled error dispatching MCP message: %s", exc)
            req_id = body.get("id") if isinstance(body, dict) else None
            response = {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32603, "message": "Internal server error"},
            }

        if response is not None:
            sys.stdout.write(json.dumps(response, separators=(",", ":")) + "\n")
            sys.stdout.flush()


async def main() -> None:
    is_stdio = "--stdio" in sys.argv or os.getenv("MCP_TRANSPORT", "").strip().lower() == "stdio"
    if is_stdio:
        # Bypass Apify Actor SDK completely so stdout remains 100% pure JSON-RPC 2.0
        await run_stdio_server()
        return

    import uvicorn

    try:
        from apify import Actor  # type: ignore[import-not-found]
    except ImportError:  # Local offline execution without Apify SDK installed
        Actor = None

    is_standby = os.getenv("APIFY_META_ORIGIN") == "STANDBY" or "--standby" in sys.argv
    port = int(os.getenv("ACTOR_STANDBY_PORT", os.getenv("APIFY_CONTAINER_PORT", "8080")))

    if Actor is not None:
        async with Actor:
            async def apify_charge(event_name: str, count: int = 1, request_id: str | None = None) -> Any:
                kwargs: dict[str, Any] = {"event_name": event_name, "count": count}
                if request_id:
                    kwargs["request_id"] = request_id
                return await Actor.charge(**kwargs)

            if is_standby:
                app = create_mcp_app(charge_fn=apify_charge)
                config = uvicorn.Config(app, host="0.0.0.0", port=port, log_level="info")
                server = uvicorn.Server(config)
                await server.serve()
                return

            actor_input = await Actor.get_input() or {}
            await run_batch_actor(actor_input, charge_fn=apify_charge, push_fn=Actor.push_data)
            return

    # Local standalone CLI execution fallback
    if is_standby:
        app = create_mcp_app()
        config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="info")
        await uvicorn.Server(config).serve()
        return

    sample_input = json.loads(os.getenv("LOCAL_ACTOR_INPUT", "{}"))
    result = await run_batch_actor(sample_input)
    out_file = os.getenv("LOCAL_OUTPUT_FILE")
    if out_file:
        Path(out_file).parent.mkdir(parents=True, exist_ok=True)
        Path(out_file).write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
