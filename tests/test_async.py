from __future__ import annotations

from typing import List

import httpx
import pytest

from localseodata import AsyncClient, InvalidRequestError, JobFailedError, ServerError

from .conftest import Recorder, api_error, make_async_client, ok


async def test_async_quick_start() -> None:
    rec = Recorder(
        ok({"results": []}, credits_used=2, credits_remaining=98),
        ok({"job_id": "geo_1", "status": "pending"}, credits_used=50, credits_remaining=48),
        ok({"job_id": "geo_1", "status": "complete", "solv": 40}, credits_remaining=48),
        ok({"job_id": "audit_1", "status": "pending"}, credits_used=50, credits_remaining=-2),
        ok({"job_id": "audit_1", "status": "complete", "score": 71}, credits_remaining=-2),
    )
    async with make_async_client(rec) as client:
        assert isinstance(client, AsyncClient)
        assert await client.local_pack(keyword="plumber", location="Denver, CO") == {"results": []}
        grid = await client.geogrid_scan(business="Joe's Pizza", location="Brooklyn, NY", keyword="pizza", grid_size="5x5")
        audit = await client.local_audit(business_name="Mike's Plumbing", location="Denver, CO")
    assert grid["solv"] == 40 and audit["score"] == 71
    assert client.total_credits_used == 102
    assert client.credits_remaining == -2
    assert rec.calls() == [
        "POST /v1/serp/local-pack",
        "POST /v1/geogrid/scan",
        "GET /v1/geogrid/status/geo_1",
        "POST /v1/audit/local",
        "GET /v1/audit/local/status/audit_1",
    ]


async def test_async_retries_and_errors() -> None:
    rec = Recorder(httpx.ConnectError("refused"), api_error(503, "upstream_error"), ok({"ok": True}))
    client = make_async_client(rec)
    slept: List[float] = []

    async def fake_sleep(s: float) -> None:
        slept.append(s)

    client._sleep = fake_sleep  # type: ignore[assignment]
    assert await client.balance() == {"ok": True}
    assert len(slept) == 2 and len(rec.requests) == 3

    with pytest.raises(InvalidRequestError):
        await make_async_client(Recorder(api_error(400, "invalid_params"))).local_pack(keyword="", location="l")
    with pytest.raises(ServerError):
        await make_async_client(Recorder(api_error(500, "boom")), max_retries=1).balance()


async def test_async_jobs_and_monitors() -> None:
    rec = Recorder(ok({"job_id": "smp_1", "status": "pending"}), ok({"job_id": "smp_1", "status": "failed", "error": "x"}))
    client = make_async_client(rec)
    job = await client.ai_sample(keyword="k", platform="chat_gpt", samples=3)
    with pytest.raises(JobFailedError):
        await client.wait_for_ai_sample(job)

    rec2 = Recorder(ok({"id": "mon_1"}))
    c2 = make_async_client(rec2)
    await c2.monitors.create(name="n", endpoint="/v1/serp/maps", inputs=[{"keyword": "k"}], schedule={"every": "week"})
    await c2.monitors.pause("mon_1")
    await c2.monitors.delete("mon_1")
    await c2.citation_audit_status("cit_1")
    await c2.request("GET", "/v1/account/balance")
    assert rec2.calls() == [
        "POST /v1/monitors",
        "PATCH /v1/monitors/mon_1",
        "DELETE /v1/monitors/mon_1",
        "GET /v1/audit/citation/status/cit_1",
        "GET /v1/account/balance",
    ]
    await c2.aclose()
