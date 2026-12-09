# Changelog

All notable changes to this package are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the package uses [Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-12-09

### Added

- `Client` (sync) and `AsyncClient` (asyncio), built on httpx, with one method per endpoint of the Local SEO Data REST API (56 endpoints, generated from the OpenAPI spec) and type hints for every parameter.
- Automatic retries for 429, 5xx, timeouts and network errors: exponential backoff with jitter, honouring `Retry-After`; configurable with `max_retries`.
- Credit tracking: `last_response` (request id, credits used and remaining, cached), `credits_remaining`, `total_credits_used`, `balance()` and `usage()`.
- Typed exceptions: `LocalSEODataError` and subclasses with `status`, `code`, `request_id` and `details`.
- Async jobs: `geogrid_scan` and `local_audit` wait for the result by default; `wait_for_geogrid`, `wait_for_local_audit`, `wait_for_ai_sample`, `wait_for_ai_citation_gap` and `wait_for_citation_audit` poll the free status endpoints.
- Monitors: `client.monitors` create, preview, list, get, update, pause, resume, delete, run, runs, events, series and share of voice; webhook secret helpers.
- `request(method, path, params)` for any endpoint.
- `py.typed`; Python 3.10+.

[0.1.0]: https://github.com/localseodata/python-sdk/releases/tag/v0.1.0
