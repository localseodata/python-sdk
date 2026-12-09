"""Smoke test for an installed build: run it with the wheel installed, outside the source tree.

    pip install dist/*.whl && python scripts/smoke_test.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx

import localseodata
from localseodata import Client, InsufficientCreditsError

src = Path(__file__).resolve().parent.parent / "src"
assert src not in Path(localseodata.__file__).resolve().parents, f"imported from the source tree: {localseodata.__file__}"
assert (Path(localseodata.__file__).parent / "py.typed").exists(), "py.typed missing"

replies = iter(
    [
        {"results": [{"position": 1}]},
        {"job_id": "geo_1", "status": "pending"},
        {"job_id": "geo_1", "status": "complete", "average_rank": 1.5},
        {"job_id": "audit_1", "status": "complete", "score": 80},
    ]
)


def handler(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/v1/account/balance":
        return httpx.Response(402, json={"status": "error", "request_id": "r", "error": {"code": "insufficient_credits", "message": "no", "required_credits": 2, "current_balance": 0}})
    body = {"status": "success", "request_id": "r", "credits_used": 2, "credits_remaining": 98, "cached": False, "data": next(replies)}
    return httpx.Response(200, content=json.dumps(body))


client = Client(api_key="sk_live_smoke", http_client=httpx.Client(transport=httpx.MockTransport(handler)), poll_interval=0.001)
results = client.local_pack(keyword="plumber", location="Denver, CO")
grid = client.geogrid_scan(business="Joe's Pizza", location="Brooklyn, NY", keyword="pizza", grid_size="5x5")
audit = client.local_audit(business_name="Mike's Plumbing", location="Denver, CO")
assert results["results"][0]["position"] == 1 and grid["average_rank"] == 1.5 and audit["score"] == 80
assert client.credits_remaining == 98 and client.last_response is not None
try:
    client.balance()
except InsufficientCreditsError as err:
    assert err.required_credits == 2
else:
    raise AssertionError("expected InsufficientCreditsError")
assert len(localseodata.ENDPOINTS) > 50 and hasattr(localseodata, "AsyncClient")
print(f"smoke test passed: localseodata {localseodata.__version__} from {Path(localseodata.__file__).parent} on Python {sys.version.split()[0]}")
