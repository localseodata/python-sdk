"""Transport, retries, credit tracking and job polling, shared by the sync and async clients."""
from __future__ import annotations

import asyncio
import email.utils
import json
import os
import random
import time
from typing import Any, Dict, Mapping, Optional, Tuple, Union, cast
from urllib.parse import quote

import httpx

from ._errors import (
    APIConnectionError,
    APITimeoutError,
    JobFailedError,
    JobTimeoutError,
    LocalSEODataError,
    error_from_response,
)
from ._types import ApiData, RequestOptions, ResponseMeta
from ._version import __version__

DEFAULT_BASE_URL = "https://api.localseodata.com"
DEFAULT_TIMEOUT = 120.0
DEFAULT_MAX_RETRIES = 3


def parse_retry_after(value: Optional[str], now: Optional[float] = None) -> Optional[float]:
    """Parse a Retry-After header (seconds or an HTTP date) into seconds."""
    if value is None or not value.strip():
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        parsed = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if parsed is None:
        return None
    return max(0.0, parsed.timestamp() - (time.time() if now is None else now))


def retry_delay(attempt: int, base: float, maximum: float, retry_after: Optional[float], rand: float = -1.0) -> float:
    """Seconds to wait before retry number ``attempt`` (0-based).

    The server's Retry-After when it gave one, otherwise exponential backoff with
    jitter (between half and all of ``base * 2**attempt``). Capped at ``maximum``.
    """
    if retry_after is not None:
        return min(maximum, retry_after)
    ceiling = min(maximum, base * (2.0 ** attempt))
    r = random.random() if rand < 0 else rand
    return ceiling / 2 + r * ceiling / 2


def _is_retryable(status: int) -> bool:
    return status == 429 or status >= 500


def _job_id(job: Union[str, Mapping[str, Any]]) -> str:
    job_id = job if isinstance(job, str) else (job.get("job_id") if isinstance(job, Mapping) else None)
    if not isinstance(job_id, str) or not job_id:
        raise TypeError("Expected a job id or a job dict with 'job_id'")
    return job_id


def _job_state(job: Any) -> str:
    """'done' (return it), 'failed' (raise) or 'running' (keep polling)."""
    if not isinstance(job, Mapping) or not job.get("job_id"):
        return "done"  # A result without a job id (e.g. served from cache) is final.
    status = job.get("status")
    if status == "complete":
        return "done"
    if status == "failed":
        return "failed"
    return "running"


class _Core:
    """Configuration and response handling, independent of sync or async I/O."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
        retry_base_delay: float = 0.5,
        retry_max_delay: float = 60.0,
        poll_interval: float = 3.0,
        wait_timeout: float = 600.0,
        headers: Optional[Mapping[str, str]] = None,
    ) -> None:
        key = api_key or os.environ.get("LOCALSEODATA_API_KEY") or os.environ.get("LSD_API_KEY")
        if not key:
            raise LocalSEODataError(
                "No API key: pass api_key=... or set LOCALSEODATA_API_KEY. Get one at https://localseodata.com/signup",
                code="missing_api_key",
            )
        self._api_key = key
        self.base_url = (base_url or os.environ.get("LOCALSEODATA_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self.retry_base_delay = retry_base_delay
        self.retry_max_delay = retry_max_delay
        self.poll_interval = poll_interval
        self.wait_timeout = wait_timeout
        self._headers = dict(headers or {})
        #: Metadata of the most recent response (request id, credits used and remaining).
        self.last_response: Optional[ResponseMeta] = None
        #: Credits spent through this client so far.
        self.total_credits_used: float = 0

    @property
    def credits_remaining(self) -> Optional[float]:
        """Account balance after the last call, or ``None`` before the first call."""
        return self.last_response.credits_remaining if self.last_response else None

    def __repr__(self) -> str:
        return f"{type(self).__name__}(base_url={self.base_url!r})"

    # -- request building -------------------------------------------------

    def _prepare(
        self, method: str, path: str, body: Optional[Mapping[str, Any]], query: Optional[Mapping[str, Any]], options: RequestOptions
    ) -> Tuple[str, str, Dict[str, str], Optional[bytes], Optional[Dict[str, Any]]]:
        method = method.upper()
        url = path if path.startswith(("http://", "https://")) else self.base_url + ("" if path.startswith("/") else "/") + path
        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {self._api_key}",
            "User-Agent": f"localseodata-python/{__version__}",
            **self._headers,
            **dict(options.get("headers") or {}),
        }
        content = None
        if body is not None and method not in ("GET", "DELETE"):
            headers["Content-Type"] = "application/json"
            content = json.dumps(body, default=str).encode("utf-8")
        params = None
        if query:
            params = {}
            for k, v in query.items():
                if v is None:
                    continue
                if isinstance(v, bool):
                    v = "true" if v else "false"
                params[k] = [str(i) for i in v] if isinstance(v, (list, tuple)) else str(v)
        return method, url, headers, content, params

    def _record(self, response: httpx.Response, body: Any) -> None:
        def num(v: Any) -> Optional[float]:
            return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None

        def header(name: str) -> Optional[float]:
            try:
                return float(response.headers[name])
            except (KeyError, ValueError):
                return None

        env = body if isinstance(body, dict) else {}
        used = num(env.get("credits_used"))
        if used is None:
            used = (header("x-credits-used") if response.status_code < 400 else 0) or 0
        remaining = num(env.get("credits_remaining"))
        if remaining is None:
            remaining = header("x-credits-remaining")
        if remaining is None and isinstance(env.get("error"), dict):
            remaining = num(env["error"].get("current_balance"))
        if remaining is None and self.last_response is not None:
            remaining = self.last_response.credits_remaining
        request_id = env.get("request_id") if isinstance(env.get("request_id"), str) else response.headers.get("x-request-id")
        self.last_response = ResponseMeta(
            http_status=response.status_code,
            request_id=request_id,
            credits_used=used,
            credits_remaining=remaining,
            cached=bool(env.get("cached")),
            headers=response.headers,
        )
        self.total_credits_used += used

    def _handle(self, response: httpx.Response) -> Tuple[bool, Any, Optional[LocalSEODataError], Optional[float]]:
        """Returns (ok, data, error, retry_after)."""
        body: Any = None
        if response.content:
            try:
                body = response.json()
            except ValueError:
                body = None
        self._record(response, body)
        if response.is_success and not (isinstance(body, dict) and body.get("status") == "error"):
            if isinstance(body, dict) and "data" in body:
                return True, body["data"], None, None
            return True, body if body is not None else response.text, None, None
        retry_after = parse_retry_after(response.headers.get("retry-after"))
        if retry_after is None and isinstance(body, dict) and isinstance(body.get("error"), dict):
            ra = body["error"].get("retry_after")
            retry_after = float(ra) if isinstance(ra, (int, float)) else None
        if body is None and response.text:
            body = {"error": {"message": response.text[:500]}}
        return False, None, error_from_response(response.status_code, body, response.headers, retry_after), retry_after

    def _transport_error(self, exc: Exception, method: str, path: str, timeout: float) -> LocalSEODataError:
        if isinstance(exc, httpx.TimeoutException):
            err: LocalSEODataError = APITimeoutError(f"Request timed out after {timeout}s: {method} {path}", code="timeout")
        else:
            err = APIConnectionError(f"Could not reach {self.base_url}: {exc}", code="connection_error")
        err.__cause__ = exc
        return err


class SyncTransport(_Core):
    """Synchronous transport on top of :class:`httpx.Client`."""

    def __init__(self, api_key: Optional[str] = None, *, http_client: Optional[httpx.Client] = None, **kwargs: Any) -> None:
        super().__init__(api_key, **kwargs)
        self._owns_http = http_client is None
        self._http = http_client or httpx.Client()
        self._sleep = time.sleep

    def close(self) -> None:
        """Close the underlying HTTP client (if this client created it)."""
        if self._owns_http:
            self._http.close()

    def __enter__(self) -> "SyncTransport":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    def request(
        self,
        method: str,
        path: str,
        params: Optional[Mapping[str, Any]] = None,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> ApiData:
        """Call any endpoint. ``params`` go in the query string for GET and DELETE,
        otherwise in the JSON body. Returns the response's ``data``."""
        if method.upper() in ("GET", "DELETE"):
            return self._call(method, path, query=params, request_options=request_options)
        return self._call(method, path, body=params if params is not None else {}, request_options=request_options)

    def _call(
        self,
        method: str,
        path: str,
        body: Optional[Mapping[str, Any]] = None,
        query: Optional[Mapping[str, Any]] = None,
        request_options: Optional[RequestOptions] = None,
    ) -> ApiData:
        options: RequestOptions = request_options or {}
        method, url, headers, content, params = self._prepare(method, path, body, query, options)
        max_retries = options.get("max_retries", self.max_retries)
        timeout = options.get("timeout", self.timeout)
        attempt = 0
        while True:
            try:
                response = self._http.request(method, url, headers=headers, content=content, params=params, timeout=timeout)
            except httpx.TransportError as exc:
                if attempt < max_retries:
                    self._sleep(retry_delay(attempt, self.retry_base_delay, self.retry_max_delay, None))
                    attempt += 1
                    continue
                raise self._transport_error(exc, method, path, timeout) from exc
            ok, data, error, retry_after = self._handle(response)
            if ok:
                return cast(ApiData, data)
            assert error is not None
            if _is_retryable(response.status_code) and attempt < max_retries:
                self._sleep(retry_delay(attempt, self.retry_base_delay, self.retry_max_delay, retry_after))
                attempt += 1
                continue
            raise error

    def _submit_job(
        self,
        method: str,
        path: str,
        body: Optional[Mapping[str, Any]] = None,
        *,
        status_path: str,
        wait: bool,
        poll_interval: Optional[float],
        wait_timeout: Optional[float],
        request_options: Optional[RequestOptions],
    ) -> ApiData:
        job = self._call(method, path, body=body, request_options=request_options)
        if not wait:
            return job
        return self._settle(status_path, job, poll_interval, wait_timeout, request_options)

    def _wait_for_job(
        self,
        status_path: str,
        job: Union[str, Mapping[str, Any]],
        *,
        poll_interval: Optional[float] = None,
        wait_timeout: Optional[float] = None,
        request_options: Optional[RequestOptions] = None,
    ) -> ApiData:
        return self._settle(status_path, {"job_id": _job_id(job), "status": "pending"}, poll_interval, wait_timeout, request_options)

    def _settle(
        self,
        status_path: str,
        job: Any,
        poll_interval: Optional[float],
        wait_timeout: Optional[float],
        request_options: Optional[RequestOptions],
    ) -> ApiData:
        interval = self.poll_interval if poll_interval is None else poll_interval
        limit = self.wait_timeout if wait_timeout is None else wait_timeout
        started = time.monotonic()
        polled = False
        while True:
            state = _job_state(job)
            if state == "done":
                return cast(ApiData, job)
            if state == "failed":
                raise JobFailedError(job, self.last_response.request_id if self.last_response else None)
            elapsed = time.monotonic() - started
            if polled and elapsed >= limit:
                raise JobTimeoutError(job["job_id"], job, elapsed)
            self._sleep(max(0.0, min(interval, limit - elapsed)))
            job = self._call("GET", status_path + quote(job["job_id"], safe=""), request_options=request_options)
            polled = True


class AsyncTransport(_Core):
    """Asynchronous transport on top of :class:`httpx.AsyncClient`."""

    def __init__(self, api_key: Optional[str] = None, *, http_client: Optional[httpx.AsyncClient] = None, **kwargs: Any) -> None:
        super().__init__(api_key, **kwargs)
        self._owns_http = http_client is None
        self._http = http_client or httpx.AsyncClient()
        self._sleep = asyncio.sleep

    async def aclose(self) -> None:
        """Close the underlying HTTP client (if this client created it)."""
        if self._owns_http:
            await self._http.aclose()

    async def __aenter__(self) -> "AsyncTransport":
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.aclose()

    async def request(
        self,
        method: str,
        path: str,
        params: Optional[Mapping[str, Any]] = None,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> ApiData:
        """Call any endpoint. ``params`` go in the query string for GET and DELETE,
        otherwise in the JSON body. Returns the response's ``data``."""
        if method.upper() in ("GET", "DELETE"):
            return await self._call(method, path, query=params, request_options=request_options)
        return await self._call(method, path, body=params if params is not None else {}, request_options=request_options)

    async def _call(
        self,
        method: str,
        path: str,
        body: Optional[Mapping[str, Any]] = None,
        query: Optional[Mapping[str, Any]] = None,
        request_options: Optional[RequestOptions] = None,
    ) -> ApiData:
        options: RequestOptions = request_options or {}
        method, url, headers, content, params = self._prepare(method, path, body, query, options)
        max_retries = options.get("max_retries", self.max_retries)
        timeout = options.get("timeout", self.timeout)
        attempt = 0
        while True:
            try:
                response = await self._http.request(method, url, headers=headers, content=content, params=params, timeout=timeout)
            except httpx.TransportError as exc:
                if attempt < max_retries:
                    await self._sleep(retry_delay(attempt, self.retry_base_delay, self.retry_max_delay, None))
                    attempt += 1
                    continue
                raise self._transport_error(exc, method, path, timeout) from exc
            ok, data, error, retry_after = self._handle(response)
            if ok:
                return cast(ApiData, data)
            assert error is not None
            if _is_retryable(response.status_code) and attempt < max_retries:
                await self._sleep(retry_delay(attempt, self.retry_base_delay, self.retry_max_delay, retry_after))
                attempt += 1
                continue
            raise error

    async def _submit_job(
        self,
        method: str,
        path: str,
        body: Optional[Mapping[str, Any]] = None,
        *,
        status_path: str,
        wait: bool,
        poll_interval: Optional[float],
        wait_timeout: Optional[float],
        request_options: Optional[RequestOptions],
    ) -> ApiData:
        job = await self._call(method, path, body=body, request_options=request_options)
        if not wait:
            return job
        return await self._settle(status_path, job, poll_interval, wait_timeout, request_options)

    async def _wait_for_job(
        self,
        status_path: str,
        job: Union[str, Mapping[str, Any]],
        *,
        poll_interval: Optional[float] = None,
        wait_timeout: Optional[float] = None,
        request_options: Optional[RequestOptions] = None,
    ) -> ApiData:
        return await self._settle(status_path, {"job_id": _job_id(job), "status": "pending"}, poll_interval, wait_timeout, request_options)

    async def _settle(
        self,
        status_path: str,
        job: Any,
        poll_interval: Optional[float],
        wait_timeout: Optional[float],
        request_options: Optional[RequestOptions],
    ) -> ApiData:
        interval = self.poll_interval if poll_interval is None else poll_interval
        limit = self.wait_timeout if wait_timeout is None else wait_timeout
        started = time.monotonic()
        polled = False
        while True:
            state = _job_state(job)
            if state == "done":
                return cast(ApiData, job)
            if state == "failed":
                raise JobFailedError(job, self.last_response.request_id if self.last_response else None)
            elapsed = time.monotonic() - started
            if polled and elapsed >= limit:
                raise JobTimeoutError(job["job_id"], job, elapsed)
            await self._sleep(max(0.0, min(interval, limit - elapsed)))
            job = await self._call("GET", status_path + quote(job["job_id"], safe=""), request_options=request_options)
            polled = True
