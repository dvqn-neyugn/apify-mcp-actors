"""Apify Actor entrypoint supporting both Batch Dataset runs and Standby MCP Server mode."""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

import uvicorn

from .edgar_client import DEFAULT_SEC_USER_AGENT, SecEdgarClient
from .mcp_server import create_mcp_app

try:
    from apify import Actor  # type: ignore[import-not-found]
except ImportError:  # Local offline execution without Apify SDK installed
    Actor = None


async def run_batch_actor(actor_input: dict[str, Any], charge_fn: Any = None, push_fn: Any = None) -> dict[str, Any]:
    client = SecEdgarClient(user_agent=str(actor_input.get("secUserAgent") or DEFAULT_SEC_USER_AGENT))
    if charge_fn:
        start_charge = await charge_fn("actor-start", 1)
        if getattr(start_charge, "event_charge_limit_reached", False):
            return {"totalMatchingInEdgar": 0, "returnedCount": 0, "filings": [], "errors": []}

    result = await client.search_and_parse_form_d(
        start_date=actor_input.get("startDate"),
        end_date=actor_input.get("endDate"),
        query=str(actor_input.get("query", "")),
        forms=actor_input.get("forms") or ["D", "D/A"],
        max_filings=int(actor_input.get("maxFilings", actor_input.get("maxResults", 10))),
        min_amount_sold_usd=float(actor_input.get("minAmountSoldUsd", 0.0)),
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


async def main() -> None:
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
