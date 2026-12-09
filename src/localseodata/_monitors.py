"""Monitors: saved calls that run on a schedule and record what changed.

Managing monitors is free; each run costs the normal credits of the calls it makes.
Docs: https://localseodata.com/docs/monitors
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, Literal, Mapping, Optional, Sequence, TypedDict
from urllib.parse import quote

from ._types import ApiData, RequestOptions

if TYPE_CHECKING:
    from ._base import AsyncTransport, SyncTransport

MonitorEndpoint = Literal[
    "/v1/serp/local-pack",
    "/v1/serp/maps",
    "/v1/serp/local-finder",
    "/v1/geogrid/scan",
    "/v1/ai/sample",
    "/v1/ai/scraper",
    "/v1/ai/llm-response",
    "/v1/serp/ai-overview",
    "/v1/serp/ai-mode",
    "/v1/reviews/google",
]
"""Endpoints a monitor can run on a schedule."""


class _ScheduleRequired(TypedDict):
    every: Literal["day", "week", "month"]


class MonitorSchedule(_ScheduleRequired, total=False):
    """When a monitor runs. ``day`` ("mon".."sun") for weekly, ``day_of_month`` (1-28) for monthly."""

    day: Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
    day_of_month: int
    hour_utc: int


class MonitorTarget(TypedDict, total=False):
    """The business a monitor tracks. A ``place_id`` is exact; a name alone is looked up once."""

    name: str
    place_id: str
    cid: str
    domain: str
    phone: str
    address: str


def _id(value: str) -> str:
    if not isinstance(value, str) or not value:
        raise TypeError("Expected a non-empty id")
    return quote(value, safe="")


def _body(values: Mapping[str, Any], extra: Mapping[str, Any]) -> Dict[str, Any]:
    out = {k: v for k, v in values.items() if v is not None}
    out.update(extra)
    return out


class Monitors:
    """``client.monitors``: create, list, update, run and read monitors."""

    def __init__(self, client: "SyncTransport") -> None:
        self._client = client

    def list(self, *, status: Optional[str] = None, tag: Optional[str] = None, request_options: Optional[RequestOptions] = None) -> ApiData:
        """``GET /v1/monitors``: all monitors, with status, next run and monthly estimates."""
        return self._client._call("GET", "/v1/monitors", query={"status": status, "tag": tag}, request_options=request_options)

    def get(self, monitor_id: str, *, request_options: Optional[RequestOptions] = None) -> ApiData:
        """``GET /v1/monitors/{id}``: one monitor and its last run."""
        return self._client._call("GET", f"/v1/monitors/{_id(monitor_id)}", request_options=request_options)

    def create(
        self,
        *,
        name: str,
        endpoint: str,
        inputs: Sequence[Mapping[str, Any]],
        schedule: MonitorSchedule,
        params: Optional[Mapping[str, Any]] = None,
        target: Optional[MonitorTarget] = None,
        competitors: Optional[Sequence[Mapping[str, Any]]] = None,
        rules: Optional[Sequence[Mapping[str, Any]]] = None,
        deliveries: Optional[Sequence[Mapping[str, Any]]] = None,
        max_credits_per_month: Optional[int] = None,
        tags: Optional[Sequence[str]] = None,
        request_options: Optional[RequestOptions] = None,
        **extra: Any,
    ) -> ApiData:
        """``POST /v1/monitors``: create a monitor.

        Args:
            name: Display name.
            endpoint: The endpoint to run, e.g. ``"/v1/serp/local-pack"`` (see :data:`MonitorEndpoint`).
            inputs: One dict per call each run makes, merged over ``params`` (up to 100).
            schedule: e.g. ``{"every": "week", "day": "mon", "hour_utc": 13}``.
            params: Parameters shared by every input, e.g. ``{"location": "Buffalo, NY"}``.
            target: The business to track.
            competitors: AI monitors only: ``[{"name": ..., "domain": ...}]`` (up to 10).
            rules: Which changes to record, e.g. ``[{"event": "rank_changed", "min_delta": 2}]``.
            deliveries: ``[{"type": "webhook", "url": ...}, {"type": "email", "mode": "immediate"}]``.
            max_credits_per_month: Skip any run that would take the month's spend past this.
            tags: Labels to filter by.
        """
        body = _body(
            {
                "name": name,
                "endpoint": endpoint,
                "params": params,
                "inputs": inputs,
                "target": target,
                "competitors": competitors,
                "schedule": schedule,
                "rules": rules,
                "deliveries": deliveries,
                "max_credits_per_month": max_credits_per_month,
                "tags": tags,
            },
            extra,
        )
        return self._client._call("POST", "/v1/monitors", body=body, request_options=request_options)

    def preview(self, *, request_options: Optional[RequestOptions] = None, **fields: Any) -> ApiData:
        """``POST /v1/monitors/preview``: same fields as :meth:`create` (``name`` optional). Runs the
        first input once at its normal price, shows what would be recorded, saves nothing."""
        return self._client._call("POST", "/v1/monitors/preview", body=fields, request_options=request_options)

    def create_ai_visibility(
        self,
        *,
        name: str,
        prompts: Sequence[str],
        platforms: Sequence[str],
        target: MonitorTarget,
        schedule: MonitorSchedule,
        samples: Optional[int] = None,
        location: Optional[str] = None,
        competitors: Optional[Sequence[Mapping[str, Any]]] = None,
        preview: Optional[bool] = None,
        request_options: Optional[RequestOptions] = None,
        **extra: Any,
    ) -> ApiData:
        """``POST /v1/monitors/ai-visibility``: one AI sample monitor that asks every prompt on every
        platform (``chat_gpt``, ``gemini``, ``google_ai_mode``) and measures the target against competitors."""
        body = _body(
            {
                "name": name,
                "prompts": prompts,
                "platforms": platforms,
                "samples": samples,
                "location": location,
                "target": target,
                "competitors": competitors,
                "schedule": schedule,
                "preview": preview,
            },
            extra,
        )
        return self._client._call("POST", "/v1/monitors/ai-visibility", body=body, request_options=request_options)

    def update(self, monitor_id: str, *, request_options: Optional[RequestOptions] = None, **fields: Any) -> ApiData:
        """``PATCH /v1/monitors/{id}``: change any field of :meth:`create`, or ``status="paused"`` /
        ``"active"``. Fields are sent as given: ``target=None`` clears the target."""
        return self._client._call("PATCH", f"/v1/monitors/{_id(monitor_id)}", body=fields, request_options=request_options)

    def pause(self, monitor_id: str, *, request_options: Optional[RequestOptions] = None) -> ApiData:
        """Pause a monitor."""
        return self.update(monitor_id, status="paused", request_options=request_options)

    def resume(self, monitor_id: str, *, request_options: Optional[RequestOptions] = None) -> ApiData:
        """Resume a paused monitor."""
        return self.update(monitor_id, status="active", request_options=request_options)

    def delete(self, monitor_id: str, *, request_options: Optional[RequestOptions] = None) -> ApiData:
        """``DELETE /v1/monitors/{id}``: stop a monitor for good."""
        return self._client._call("DELETE", f"/v1/monitors/{_id(monitor_id)}", request_options=request_options)

    def run(self, monitor_id: str, *, request_options: Optional[RequestOptions] = None) -> ApiData:
        """``POST /v1/monitors/{id}/run``: run it now, at the normal price."""
        return self._client._call("POST", f"/v1/monitors/{_id(monitor_id)}/run", request_options=request_options)

    def runs(self, monitor_id: str, *, limit: Optional[int] = None, offset: Optional[int] = None, request_options: Optional[RequestOptions] = None) -> ApiData:
        """``GET /v1/monitors/{id}/runs``: runs, newest first."""
        return self._client._call("GET", f"/v1/monitors/{_id(monitor_id)}/runs", query={"limit": limit, "offset": offset}, request_options=request_options)

    def get_run(self, monitor_id: str, run_id: str, *, request_options: Optional[RequestOptions] = None) -> ApiData:
        """``GET /v1/monitors/{id}/runs/{run_id}``: one run with its observations and events."""
        return self._client._call("GET", f"/v1/monitors/{_id(monitor_id)}/runs/{_id(run_id)}", request_options=request_options)

    def events(
        self,
        monitor_id: str,
        *,
        severity: Optional[str] = None,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
        request_options: Optional[RequestOptions] = None,
    ) -> ApiData:
        """``GET /v1/monitors/{id}/events``: the changes, newest first (``severity``: info, warn, alert)."""
        query = {"severity": severity, "limit": limit, "offset": offset}
        return self._client._call("GET", f"/v1/monitors/{_id(monitor_id)}/events", query=query, request_options=request_options)

    def series(
        self,
        monitor_id: str,
        *,
        input: Optional[str] = None,
        from_: Optional[str] = None,
        to: Optional[str] = None,
        request_options: Optional[RequestOptions] = None,
    ) -> ApiData:
        """``GET /v1/monitors/{id}/series``: recorded figures over time, per input (default: last 90 days).
        ``from_`` and ``to`` are ISO timestamps."""
        query = {"input": input, "from": from_, "to": to}
        return self._client._call("GET", f"/v1/monitors/{_id(monitor_id)}/series", query=query, request_options=request_options)

    def share_of_voice(self, monitor_id: str, *, request_options: Optional[RequestOptions] = None) -> ApiData:
        """``GET /v1/monitors/{id}/share-of-voice``: AI monitors: the target against its competitors."""
        return self._client._call("GET", f"/v1/monitors/{_id(monitor_id)}/share-of-voice", request_options=request_options)


class AsyncMonitors:
    """``client.monitors`` on :class:`AsyncClient`: create, list, update, run and read monitors."""

    def __init__(self, client: "AsyncTransport") -> None:
        self._client = client

    async def list(self, *, status: Optional[str] = None, tag: Optional[str] = None, request_options: Optional[RequestOptions] = None) -> ApiData:
        """``GET /v1/monitors``: all monitors, with status, next run and monthly estimates."""
        return await self._client._call("GET", "/v1/monitors", query={"status": status, "tag": tag}, request_options=request_options)

    async def get(self, monitor_id: str, *, request_options: Optional[RequestOptions] = None) -> ApiData:
        """``GET /v1/monitors/{id}``: one monitor and its last run."""
        return await self._client._call("GET", f"/v1/monitors/{_id(monitor_id)}", request_options=request_options)

    async def create(
        self,
        *,
        name: str,
        endpoint: str,
        inputs: Sequence[Mapping[str, Any]],
        schedule: MonitorSchedule,
        params: Optional[Mapping[str, Any]] = None,
        target: Optional[MonitorTarget] = None,
        competitors: Optional[Sequence[Mapping[str, Any]]] = None,
        rules: Optional[Sequence[Mapping[str, Any]]] = None,
        deliveries: Optional[Sequence[Mapping[str, Any]]] = None,
        max_credits_per_month: Optional[int] = None,
        tags: Optional[Sequence[str]] = None,
        request_options: Optional[RequestOptions] = None,
        **extra: Any,
    ) -> ApiData:
        """``POST /v1/monitors``: create a monitor.

        Args:
            name: Display name.
            endpoint: The endpoint to run, e.g. ``"/v1/serp/local-pack"`` (see :data:`MonitorEndpoint`).
            inputs: One dict per call each run makes, merged over ``params`` (up to 100).
            schedule: e.g. ``{"every": "week", "day": "mon", "hour_utc": 13}``.
            params: Parameters shared by every input, e.g. ``{"location": "Buffalo, NY"}``.
            target: The business to track.
            competitors: AI monitors only: ``[{"name": ..., "domain": ...}]`` (up to 10).
            rules: Which changes to record, e.g. ``[{"event": "rank_changed", "min_delta": 2}]``.
            deliveries: ``[{"type": "webhook", "url": ...}, {"type": "email", "mode": "immediate"}]``.
            max_credits_per_month: Skip any run that would take the month's spend past this.
            tags: Labels to filter by.
        """
        body = _body(
            {
                "name": name,
                "endpoint": endpoint,
                "params": params,
                "inputs": inputs,
                "target": target,
                "competitors": competitors,
                "schedule": schedule,
                "rules": rules,
                "deliveries": deliveries,
                "max_credits_per_month": max_credits_per_month,
                "tags": tags,
            },
            extra,
        )
        return await self._client._call("POST", "/v1/monitors", body=body, request_options=request_options)

    async def preview(self, *, request_options: Optional[RequestOptions] = None, **fields: Any) -> ApiData:
        """``POST /v1/monitors/preview``: same fields as :meth:`create` (``name`` optional). Runs the
        first input once at its normal price, shows what would be recorded, saves nothing."""
        return await self._client._call("POST", "/v1/monitors/preview", body=fields, request_options=request_options)

    async def create_ai_visibility(
        self,
        *,
        name: str,
        prompts: Sequence[str],
        platforms: Sequence[str],
        target: MonitorTarget,
        schedule: MonitorSchedule,
        samples: Optional[int] = None,
        location: Optional[str] = None,
        competitors: Optional[Sequence[Mapping[str, Any]]] = None,
        preview: Optional[bool] = None,
        request_options: Optional[RequestOptions] = None,
        **extra: Any,
    ) -> ApiData:
        """``POST /v1/monitors/ai-visibility``: one AI sample monitor that asks every prompt on every
        platform (``chat_gpt``, ``gemini``, ``google_ai_mode``) and measures the target against competitors."""
        body = _body(
            {
                "name": name,
                "prompts": prompts,
                "platforms": platforms,
                "samples": samples,
                "location": location,
                "target": target,
                "competitors": competitors,
                "schedule": schedule,
                "preview": preview,
            },
            extra,
        )
        return await self._client._call("POST", "/v1/monitors/ai-visibility", body=body, request_options=request_options)

    async def update(self, monitor_id: str, *, request_options: Optional[RequestOptions] = None, **fields: Any) -> ApiData:
        """``PATCH /v1/monitors/{id}``: change any field of :meth:`create`, or ``status="paused"`` /
        ``"active"``. Fields are sent as given: ``target=None`` clears the target."""
        return await self._client._call("PATCH", f"/v1/monitors/{_id(monitor_id)}", body=fields, request_options=request_options)

    async def pause(self, monitor_id: str, *, request_options: Optional[RequestOptions] = None) -> ApiData:
        """Pause a monitor."""
        return await self.update(monitor_id, status="paused", request_options=request_options)

    async def resume(self, monitor_id: str, *, request_options: Optional[RequestOptions] = None) -> ApiData:
        """Resume a paused monitor."""
        return await self.update(monitor_id, status="active", request_options=request_options)

    async def delete(self, monitor_id: str, *, request_options: Optional[RequestOptions] = None) -> ApiData:
        """``DELETE /v1/monitors/{id}``: stop a monitor for good."""
        return await self._client._call("DELETE", f"/v1/monitors/{_id(monitor_id)}", request_options=request_options)

    async def run(self, monitor_id: str, *, request_options: Optional[RequestOptions] = None) -> ApiData:
        """``POST /v1/monitors/{id}/run``: run it now, at the normal price."""
        return await self._client._call("POST", f"/v1/monitors/{_id(monitor_id)}/run", request_options=request_options)

    async def runs(self, monitor_id: str, *, limit: Optional[int] = None, offset: Optional[int] = None, request_options: Optional[RequestOptions] = None) -> ApiData:
        """``GET /v1/monitors/{id}/runs``: runs, newest first."""
        return await self._client._call("GET", f"/v1/monitors/{_id(monitor_id)}/runs", query={"limit": limit, "offset": offset}, request_options=request_options)

    async def get_run(self, monitor_id: str, run_id: str, *, request_options: Optional[RequestOptions] = None) -> ApiData:
        """``GET /v1/monitors/{id}/runs/{run_id}``: one run with its observations and events."""
        return await self._client._call("GET", f"/v1/monitors/{_id(monitor_id)}/runs/{_id(run_id)}", request_options=request_options)

    async def events(
        self,
        monitor_id: str,
        *,
        severity: Optional[str] = None,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
        request_options: Optional[RequestOptions] = None,
    ) -> ApiData:
        """``GET /v1/monitors/{id}/events``: the changes, newest first (``severity``: info, warn, alert)."""
        query = {"severity": severity, "limit": limit, "offset": offset}
        return await self._client._call("GET", f"/v1/monitors/{_id(monitor_id)}/events", query=query, request_options=request_options)

    async def series(
        self,
        monitor_id: str,
        *,
        input: Optional[str] = None,
        from_: Optional[str] = None,
        to: Optional[str] = None,
        request_options: Optional[RequestOptions] = None,
    ) -> ApiData:
        """``GET /v1/monitors/{id}/series``: recorded figures over time, per input (default: last 90 days).
        ``from_`` and ``to`` are ISO timestamps."""
        query = {"input": input, "from": from_, "to": to}
        return await self._client._call("GET", f"/v1/monitors/{_id(monitor_id)}/series", query=query, request_options=request_options)

    async def share_of_voice(self, monitor_id: str, *, request_options: Optional[RequestOptions] = None) -> ApiData:
        """``GET /v1/monitors/{id}/share-of-voice``: AI monitors: the target against its competitors."""
        return await self._client._call("GET", f"/v1/monitors/{_id(monitor_id)}/share-of-voice", request_options=request_options)
