"""Apify Actor entrypoint for Domain Intelligence & AI-Visibility / GEO Auditor."""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any

from .auditor import audit_domain

try:
    from apify import Actor  # type: ignore[import-not-found]
except ImportError:
    Actor = None


async def run_audits(
    actor_input: dict[str, Any],
    charge_fn: Any = None,
    push_fn: Any = None,
) -> list[dict[str, Any]]:
    domains = actor_input.get("domains") or []
    concurrency = max(1, min(int(actor_input.get("concurrency", 5)), 20))
    timeout = float(actor_input.get("timeoutSeconds", 10.0))

    if charge_fn:
        start_res = await charge_fn("actor-start", 1)
        if getattr(start_res, "event_charge_limit_reached", False):
            return []

    sem = asyncio.Semaphore(concurrency)
    results: list[dict[str, Any]] = []

    async def _worker(raw_domain: str) -> dict[str, Any]:
        async with sem:
            try:
                return await audit_domain(raw_domain, timeout=timeout)
            except Exception as exc:  # noqa: BLE001
                return {"domain": str(raw_domain), "status": "error", "error": str(exc)}

    completed = await asyncio.gather(*(_worker(d) for d in domains))
    for item in completed:
        results.append(item)
        if push_fn:
            await push_fn(item)
        if item.get("status") == "ok" and charge_fn:
            charge_res = await charge_fn("domain-audited", 1)
            if getattr(charge_res, "event_charge_limit_reached", False):
                break

    return results


async def main() -> None:
    if Actor is not None:
        async with Actor:
            async def apify_charge(event_name: str, count: int = 1) -> Any:
                return await Actor.charge(event_name=event_name, count=count)

            actor_input = await Actor.get_input() or {}
            await run_audits(actor_input, charge_fn=apify_charge, push_fn=Actor.push_data)
            return

    actor_input = json.loads(os.getenv("LOCAL_ACTOR_INPUT", '{"domains":["example.com"]}'))
    results = await run_audits(actor_input)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
