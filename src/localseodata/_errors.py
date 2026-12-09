"""Exceptions raised by the SDK."""
from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

import httpx


class LocalSEODataError(Exception):
    """Base class for every error the SDK raises.

    Attributes:
        message: Human-readable message from the API (or the SDK).
        status: HTTP status code, or ``None`` when no response was received.
        code: Machine-readable error code (``insufficient_credits``, ``invalid_params``, ...)
            or an SDK code such as ``connection_error``.
        request_id: The API's request id, when there was a response.
        details: The full ``error`` object the API returned.
    """

    def __init__(
        self,
        message: str,
        *,
        status: Optional[int] = None,
        code: str = "error",
        request_id: Optional[str] = None,
        details: Optional[Mapping[str, Any]] = None,
        headers: Optional[httpx.Headers] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code
        self.request_id = request_id
        self.details: Dict[str, Any] = dict(details or {})
        self.headers = headers

    def __str__(self) -> str:
        prefix = f"[{self.status} {self.code}] " if self.status else f"[{self.code}] "
        suffix = f" (request_id={self.request_id})" if self.request_id else ""
        return f"{prefix}{self.message}{suffix}"


class InvalidRequestError(LocalSEODataError):
    """400 / 422: the parameters were rejected."""


class AuthenticationError(LocalSEODataError):
    """401: the API key is missing, malformed, revoked or expired."""


class InsufficientCreditsError(LocalSEODataError):
    """402: not enough credits."""

    @property
    def required_credits(self) -> Optional[float]:
        value = self.details.get("required_credits")
        return value if isinstance(value, (int, float)) else None

    @property
    def current_balance(self) -> Optional[float]:
        value = self.details.get("current_balance")
        return value if isinstance(value, (int, float)) else None


class PermissionDeniedError(LocalSEODataError):
    """403: the account may not do this (e.g. email not verified, plan limit)."""


class NotFoundError(LocalSEODataError):
    """404: business, job, monitor or history entry not found, or no results."""


class RateLimitError(LocalSEODataError):
    """429: rate limited. Retried automatically; raised once retries run out."""

    def __init__(self, message: str, *, retry_after: Optional[float] = None, **kwargs: Any) -> None:
        super().__init__(message, **kwargs)
        self.retry_after = retry_after


class ServerError(LocalSEODataError):
    """5xx: the API or an upstream provider failed. Retried automatically."""


class APIConnectionError(LocalSEODataError):
    """No response: DNS failure, connection reset, and similar. Retried automatically."""


class APITimeoutError(APIConnectionError):
    """A request attempt timed out. Retried automatically."""


class JobFailedError(LocalSEODataError):
    """An async job finished with ``status: "failed"``. ``job`` holds the final status."""

    def __init__(self, job: Mapping[str, Any], request_id: Optional[str] = None) -> None:
        reason = job.get("error") or "no reason given"
        super().__init__(f"Job {job.get('job_id', '')} failed: {reason}", code="job_failed", request_id=request_id)
        self.job = dict(job)


class JobTimeoutError(LocalSEODataError):
    """An async job was still running when ``wait_timeout`` ran out.

    The job keeps running server-side: wait for it again with ``job_id``.
    """

    def __init__(self, job_id: str, last_status: Mapping[str, Any], waited: float) -> None:
        super().__init__(
            f"Job {job_id} was still {last_status.get('status', 'running')} after {round(waited)}s",
            code="job_timeout",
        )
        self.job_id = job_id
        self.last_status = dict(last_status)


def error_from_response(status: int, body: Any, headers: httpx.Headers, retry_after: Optional[float]) -> LocalSEODataError:
    """Map an HTTP error response to the matching exception."""
    err: Dict[str, Any] = body["error"] if isinstance(body, dict) and isinstance(body.get("error"), dict) else {}
    code: str = err["code"] if isinstance(err.get("code"), str) else f"http_{status}"
    message: str = err["message"] if isinstance(err.get("message"), str) else f"HTTP {status}"
    request_id: Optional[str] = body["request_id"] if isinstance(body, dict) and isinstance(body.get("request_id"), str) else None
    kwargs: Dict[str, Any] = dict(status=status, code=code, request_id=request_id or headers.get("x-request-id"), details=err, headers=headers)
    if status in (400, 422):
        return InvalidRequestError(message, **kwargs)
    if status == 401:
        return AuthenticationError(message, **kwargs)
    if status == 402:
        return InsufficientCreditsError(message, **kwargs)
    if status == 403:
        return PermissionDeniedError(message, **kwargs)
    if status == 404:
        return NotFoundError(message, **kwargs)
    if status == 429:
        return RateLimitError(message, retry_after=retry_after, **kwargs)
    if status >= 500:
        return ServerError(message, **kwargs)
    return LocalSEODataError(message, **kwargs)
