"""Official Python SDK for the Local SEO Data API (https://localseodata.com).

    from localseodata import Client

    client = Client(api_key="sk_live_...")
    results = client.local_pack(keyword="plumber", location="Denver, CO")
"""
from ._base import DEFAULT_BASE_URL
from ._client import AsyncClient, Client
from ._endpoints import ENDPOINTS, AiMatchTarget, GridSize, ReviewPlatform
from ._errors import (
    APIConnectionError,
    APITimeoutError,
    AuthenticationError,
    InsufficientCreditsError,
    InvalidRequestError,
    JobFailedError,
    JobTimeoutError,
    LocalSEODataError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitError,
    ServerError,
)
from ._monitors import AsyncMonitors, MonitorEndpoint, Monitors, MonitorSchedule, MonitorTarget
from ._types import ApiData, Job, RequestOptions, ResponseMeta
from ._version import __version__

__all__ = [
    "Client",
    "AsyncClient",
    "Monitors",
    "AsyncMonitors",
    "ENDPOINTS",
    "DEFAULT_BASE_URL",
    "ApiData",
    "Job",
    "RequestOptions",
    "ResponseMeta",
    "GridSize",
    "ReviewPlatform",
    "AiMatchTarget",
    "MonitorEndpoint",
    "MonitorSchedule",
    "MonitorTarget",
    "LocalSEODataError",
    "InvalidRequestError",
    "AuthenticationError",
    "InsufficientCreditsError",
    "PermissionDeniedError",
    "NotFoundError",
    "RateLimitError",
    "ServerError",
    "APIConnectionError",
    "APITimeoutError",
    "JobFailedError",
    "JobTimeoutError",
    "__version__",
]
