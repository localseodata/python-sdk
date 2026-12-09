"""The public clients."""
from __future__ import annotations

from typing import Any, Mapping, Optional

import httpx

from ._endpoints import AsyncEndpoints, SyncEndpoints, _seg
from ._monitors import AsyncMonitors, Monitors
from ._types import ApiData, RequestOptions


class Client(SyncEndpoints):
    """Synchronous client for the Local SEO Data API.

    Example::

        from localseodata import Client

        client = Client(api_key="sk_live_...")
        results = client.local_pack(keyword="plumber", location="Denver, CO")
        print(client.last_response.credits_used, client.credits_remaining)

    Args:
        api_key: Your API key. Defaults to ``LOCALSEODATA_API_KEY``, then ``LSD_API_KEY``.
        base_url: Defaults to ``LOCALSEODATA_BASE_URL`` or ``https://api.localseodata.com``.
        timeout: Per-attempt timeout in seconds (default 120).
        max_retries: Retries for 429, 5xx and network errors (default 3).
        retry_base_delay: First backoff delay in seconds; doubles each retry, with jitter (default 0.5).
        retry_max_delay: Longest wait between retries, Retry-After included (default 60).
        poll_interval: Seconds between async job polls (default 3).
        wait_timeout: Seconds to wait for an async job (default 600).
        headers: Extra headers sent with every request.
        http_client: Your own :class:`httpx.Client` (proxies, transports). Not closed by :meth:`close`.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        timeout: float = 120.0,
        max_retries: int = 3,
        retry_base_delay: float = 0.5,
        retry_max_delay: float = 60.0,
        poll_interval: float = 3.0,
        wait_timeout: float = 600.0,
        headers: Optional[Mapping[str, str]] = None,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        super().__init__(
            api_key,
            base_url=base_url,
            timeout=timeout,
            max_retries=max_retries,
            retry_base_delay=retry_base_delay,
            retry_max_delay=retry_max_delay,
            poll_interval=poll_interval,
            wait_timeout=wait_timeout,
            headers=headers,
            http_client=http_client,
        )
        #: Scheduled monitors: create, list, update, run and read results.
        self.monitors = Monitors(self)

    def __enter__(self) -> "Client":
        return self

    def balance(self, *, request_options: Optional[RequestOptions] = None) -> ApiData:
        """``GET /v1/account/balance`` (free): total, monthly and wallet balance, and the plan."""
        return self._call("GET", "/v1/account/balance", request_options=request_options)

    def usage(self, *, request_options: Optional[RequestOptions] = None) -> ApiData:
        """``GET /v1/account/usage`` (free): credits spent this period, by endpoint."""
        return self._call("GET", "/v1/account/usage", request_options=request_options)

    def webhook_secret(self, *, request_options: Optional[RequestOptions] = None) -> ApiData:
        """``GET /v1/account/webhook-secret``: the secret that signs monitor webhooks (Standard Webhooks)."""
        return self._call("GET", "/v1/account/webhook-secret", request_options=request_options)

    def rotate_webhook_secret(self, *, request_options: Optional[RequestOptions] = None) -> ApiData:
        """``POST /v1/account/webhook-secret/rotate``: replace the webhook signing secret."""
        return self._call("POST", "/v1/account/webhook-secret/rotate", request_options=request_options)

    def citation_audit_status(self, job_id: str, *, request_options: Optional[RequestOptions] = None) -> ApiData:
        """``GET /v1/audit/citation/status/{job_id}`` (free): a citation audit started with ``wait_seconds``."""
        return self._call("GET", f"/v1/audit/citation/status/{_seg(job_id)}", request_options=request_options)


class AsyncClient(AsyncEndpoints):
    """Asynchronous client for the Local SEO Data API. Same methods as :class:`Client`, awaited.

    Example::

        import asyncio
        from localseodata import AsyncClient

        async def main():
            async with AsyncClient(api_key="sk_live_...") as client:
                results = await client.local_pack(keyword="plumber", location="Denver, CO")

        asyncio.run(main())

    Takes the same arguments as :class:`Client`; ``http_client`` is an :class:`httpx.AsyncClient`.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        timeout: float = 120.0,
        max_retries: int = 3,
        retry_base_delay: float = 0.5,
        retry_max_delay: float = 60.0,
        poll_interval: float = 3.0,
        wait_timeout: float = 600.0,
        headers: Optional[Mapping[str, str]] = None,
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        super().__init__(
            api_key,
            base_url=base_url,
            timeout=timeout,
            max_retries=max_retries,
            retry_base_delay=retry_base_delay,
            retry_max_delay=retry_max_delay,
            poll_interval=poll_interval,
            wait_timeout=wait_timeout,
            headers=headers,
            http_client=http_client,
        )
        #: Scheduled monitors: create, list, update, run and read results.
        self.monitors = AsyncMonitors(self)

    async def __aenter__(self) -> "AsyncClient":
        return self

    async def balance(self, *, request_options: Optional[RequestOptions] = None) -> ApiData:
        """``GET /v1/account/balance`` (free): total, monthly and wallet balance, and the plan."""
        return await self._call("GET", "/v1/account/balance", request_options=request_options)

    async def usage(self, *, request_options: Optional[RequestOptions] = None) -> ApiData:
        """``GET /v1/account/usage`` (free): credits spent this period, by endpoint."""
        return await self._call("GET", "/v1/account/usage", request_options=request_options)

    async def webhook_secret(self, *, request_options: Optional[RequestOptions] = None) -> ApiData:
        """``GET /v1/account/webhook-secret``: the secret that signs monitor webhooks (Standard Webhooks)."""
        return await self._call("GET", "/v1/account/webhook-secret", request_options=request_options)

    async def rotate_webhook_secret(self, *, request_options: Optional[RequestOptions] = None) -> ApiData:
        """``POST /v1/account/webhook-secret/rotate``: replace the webhook signing secret."""
        return await self._call("POST", "/v1/account/webhook-secret/rotate", request_options=request_options)

    async def citation_audit_status(self, job_id: str, *, request_options: Optional[RequestOptions] = None) -> ApiData:
        """``GET /v1/audit/citation/status/{job_id}`` (free): a citation audit started with ``wait_seconds``."""
        return await self._call("GET", f"/v1/audit/citation/status/{_seg(job_id)}", request_options=request_options)
