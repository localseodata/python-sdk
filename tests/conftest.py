from __future__ import annotations

import json
from typing import Any, Callable, Dict, List, Optional, Union

import httpx
import pytest

import localseodata

Reply = Union[httpx.Response, Exception, Callable[[httpx.Request], httpx.Response]]


def ok(data: Any, **envelope: Any) -> httpx.Response:
    body = {"status": "success", "request_id": "req_1", "credits_used": 0, "credits_remaining": 100, "cached": False, "data": data}
    body.update(envelope)
    return httpx.Response(200, json=body)


def api_error(status: int, code: str, message: str = "nope", headers: Optional[Dict[str, str]] = None, **extra: Any) -> httpx.Response:
    return httpx.Response(status, json={"status": "error", "request_id": "req_err", "error": {"code": code, "message": message, **extra}}, headers=headers)


class Recorder:
    """An httpx transport handler answering from a queue (the last reply repeats)."""

    def __init__(self, *replies: Reply) -> None:
        self.replies = list(replies)
        self.requests: List[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        reply = self.replies[min(len(self.requests) - 1, len(self.replies) - 1)]
        if isinstance(reply, Exception):
            raise reply
        if callable(reply) and not isinstance(reply, httpx.Response):
            return reply(request)
        return reply

    def body(self, i: int) -> Any:
        content = self.requests[i].content
        return json.loads(content) if content else None

    def calls(self) -> List[str]:
        return [f"{r.method} {r.url.raw_path.decode()}" for r in self.requests]


def make_client(rec: Recorder, **kwargs: Any) -> localseodata.Client:
    kwargs.setdefault("retry_base_delay", 0.0001)
    kwargs.setdefault("poll_interval", 0.0001)
    return localseodata.Client(api_key="sk_test_123", http_client=httpx.Client(transport=httpx.MockTransport(rec)), **kwargs)


def make_async_client(rec: Recorder, **kwargs: Any) -> localseodata.AsyncClient:
    kwargs.setdefault("retry_base_delay", 0.0001)
    kwargs.setdefault("poll_interval", 0.0001)
    return localseodata.AsyncClient(api_key="sk_test_123", http_client=httpx.AsyncClient(transport=httpx.MockTransport(rec)), **kwargs)


@pytest.fixture(autouse=True)
def _no_env_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LOCALSEODATA_API_KEY", raising=False)
    monkeypatch.delenv("LSD_API_KEY", raising=False)
    monkeypatch.delenv("LOCALSEODATA_BASE_URL", raising=False)
