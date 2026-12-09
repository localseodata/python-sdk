"""Shared type definitions."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Mapping, Optional, TypedDict

import httpx

ApiData = Dict[str, Any]
"""A response's ``data`` object, with the API's snake_case field names."""

Job = Dict[str, Any]
"""An async job (``job_id``, ``status``, ``poll_url``, ...) or, once ``status`` is
``"complete"``, its result. ``status`` is one of ``pending``, ``processing``,
``running``, ``complete`` or ``failed``."""


class RequestOptions(TypedDict, total=False):
    """Per-call overrides."""

    timeout: float
    """Per-attempt timeout in seconds."""
    max_retries: int
    """Retries for 429, 5xx and network errors."""
    headers: Mapping[str, str]
    """Extra request headers."""


@dataclass(frozen=True)
class ResponseMeta:
    """What an API response said about itself: use it for credit tracking."""

    http_status: int
    request_id: Optional[str]
    """The API's request id: quote it to support, or open the full response with ``history_get``."""
    credits_used: float
    """Credits this call cost (0 for free and cached calls)."""
    credits_remaining: Optional[float]
    """Account balance after the call, when the API reported it."""
    cached: bool
    """Whether the answer was served from cache."""
    headers: httpx.Headers = field(repr=False, compare=False)
