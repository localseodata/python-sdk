# Changelog

All notable changes to this package are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the package uses [Semantic Versioning](https://semver.org/).

## [0.2.0] - 2026-12-15

This release follows breaking changes to four API endpoints. Calls that relied on the removed fields or on `"trustpilot"` need updating.

### Changed

- `multi_platform_reviews`: `platforms` takes `"google"`, `"bing"` and `"apple"` (typed as `ReviewPlatform`; default: all three). `"trustpilot"` was removed and the API rejects it with a 400 (`InvalidRequestError`). Each platform in the response is `{matched, rating, count, recent_trend, data_source}`, `combined_rating` can be `None`, and `unavailable_platforms` lists lookups that failed (refunded). Price: 9 credits for all three platforms.
- `review_velocity`: `sentiment_themes` was removed from the response; use `sentiment=True`.
- `reputation_audit`: the word-list `sentiment` was removed and `reputation_score` is now rating 45 + volume 33 + response rate 22; `platforms.google.trend` comes from review dates and can be `None`.
- `local_authority`: `breakdown.citations` can be `None`, and when present is `{score, max, detail, source, found, checked, checked_at}`. The response can include `notes`. Citations are scored by default (10-30 credits), and a fresh directory check can take up to 90 seconds, which the default 120-second timeout covers.
- `keyword_opportunities`: `your_rank`, `top_competitor`, `competitor_rank` and `estimated_difficulty` were removed. Each keyword is `{keyword, search_volume, keyword_difficulty, competition_level}`.

### Added

- `sentiment` parameter on `google_reviews`, `review_velocity` and `reputation_audit`: with `sentiment=True` the response gains `sentiment` (`positive` and `negative` themes as `{label, count, quote}`, `reviews_analyzed`, `model`). It costs 7 credits per model call.
- `citations` parameter on `local_authority` (default `True`); `citations=False` skips the component and costs 10 credits.
- `competitors` parameter on `keyword_opportunities` (1-3 domains, +20 credits each): each keyword gains `competitors: [{domain, position}]`, and the response gains `competitors` and `ranking_scope`.
- `ReviewPlatform` type.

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

[0.2.0]: https://github.com/localseodata/python-sdk/releases/tag/v0.2.0
[0.1.0]: https://github.com/localseodata/python-sdk/releases/tag/v0.1.0
