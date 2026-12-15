# Local SEO Data Python SDK: a Local SEO API client for Python

[![CI](https://github.com/localseodata/python-sdk/actions/workflows/ci.yml/badge.svg)](https://github.com/localseodata/python-sdk/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/localseodata.svg)](https://pypi.org/project/localseodata/)

**`localseodata` is the official Python SDK for the [Local SEO Data API](https://localseodata.com), a local SEO API that returns Google local pack, Maps and organic rankings, geogrid rank scans, Google Business Profiles, reviews, citation audits, keyword data, backlinks and AI visibility from one API key.** Install it, pass your key, and every endpoint is one typed method call.

- Automatic retries with exponential backoff
- Credit usage tracking
- Type hints for every parameter (`py.typed`)
- Async support via `localseodata.AsyncClient`
- Python 3.10+, one dependency ([httpx](https://www.python-httpx.org/))

## Install

```bash
pip install localseodata
```

## Quick start

```python
from localseodata import Client

client = Client(api_key="sk_live_your_key")

# Local pack rankings
results = client.local_pack(keyword="plumber", location="Denver, CO")

# Geogrid scan
grid = client.geogrid_scan(business="Joe's Pizza", location="Brooklyn, NY", keyword="pizza", grid_size="5x5")

# Full audit
audit = client.local_audit(business_name="Mike's Plumbing", location="Denver, CO")
```

Every method returns the response's `data` as a dict, with the field names documented at [localseodata.com/docs](https://localseodata.com/docs). Parameters are keyword arguments named as in the API. Parameters this SDK version does not know yet can be passed as extra keyword arguments and are sent as given. `from` is spelled `from_`.

### Async

```python
import asyncio
from localseodata import AsyncClient

async def main():
    async with AsyncClient(api_key="sk_live_your_key") as client:
        results, grid = await asyncio.gather(
            client.local_pack(keyword="plumber", location="Denver, CO"),
            client.geogrid_scan(business="Joe's Pizza", location="Brooklyn, NY", keyword="pizza", grid_size="5x5"),
        )

asyncio.run(main())
```

`AsyncClient` has the same methods as `Client`, awaited. Close clients with `client.close()` / `await client.aclose()` or use them as context managers.

## What you can build

The SDK covers every Local SEO Data endpoint, so the usual local SEO jobs are a call or two each:

| To | Use | More |
|---|---|---|
| Track local pack and Google Maps rankings | `local_pack`, `maps` | [Local Pack API](https://localseodata.com/local-pack-api) |
| Run geogrid rank scans with SoLV, ARP and ATRP | `geogrid_scan`, `geogrid_map` | [Local Rank Tracking API](https://localseodata.com/local-rank-tracking-api) |
| Pull a Google Business Profile | `business_profile` | [Google Business Profile API](https://localseodata.com/google-business-profile-api) |
| Read and monitor Google reviews | `google_reviews` | [Google Reviews API](https://localseodata.com/google-reviews-api) |
| Audit NAP citations across directories | `citation_audit` | [Citation Audit API](https://localseodata.com/citation-audit-api) |
| Check rankings on Apple Maps and Bing | `apple_maps`, `bing_local` | [Apple Maps API](https://localseodata.com/apple-maps-api) |
| Research local keywords | `keyword_suggestions`, `search_volume` | [Keyword Suggestions API](https://localseodata.com/keyword-suggestions-api) |
| Measure how often ChatGPT, Gemini and AI Mode recommend a business | `ai_sample`, `ai_visibility` | [AI Visibility API](https://localseodata.com/ai-visibility-api) |
| Find the sources AI answers cite for competitors | `ai_citation_gap` | [AI Citation Gap API](https://localseodata.com/ai-citation-gap-api) |

Weekly tracking with alerts runs on the API's own scheduler through `client.monitors`, so there is no cron job to host. See [Monitors](#monitors).

## Authentication

Get an API key at [localseodata.com/signup](https://localseodata.com/signup) (every account starts with free credits). The SDK sends it as `Authorization: Bearer <key>`.

```python
Client(api_key="sk_live_...")  # explicit
Client()                       # reads LOCALSEODATA_API_KEY, then LSD_API_KEY
```

| Argument | Default | |
|---|---|---|
| `api_key` | `LOCALSEODATA_API_KEY` or `LSD_API_KEY` | `sk_test_...` keys return sandbox data and cost nothing. |
| `base_url` | `LOCALSEODATA_BASE_URL` or `https://api.localseodata.com` | |
| `max_retries` | `3` | Retries for 429, 5xx and network errors. `0` disables them. |
| `timeout` | `120.0` | Seconds, per attempt. |
| `retry_base_delay` / `retry_max_delay` | `0.5` / `60.0` | Backoff bounds, in seconds. |
| `poll_interval` / `wait_timeout` | `3.0` / `600.0` | Async job polling, in seconds. |
| `headers` | | Extra headers on every request. |
| `http_client` | | Your own `httpx.Client` / `httpx.AsyncClient` (proxies, custom transports). |

Every method also takes `request_options={"timeout": ..., "max_retries": ..., "headers": {...}}`.

## Credits

Every response reports what it cost. The client keeps the last response's metadata and a running total:

```python
client.local_pack(keyword="plumber", location="Denver, CO")

client.last_response
# ResponseMeta(http_status=200, request_id='req_...', credits_used=2, credits_remaining=398, cached=False)
client.credits_remaining   # 398
client.total_credits_used  # credits spent through this client

client.balance()  # free: {"balance", "monthly_balance", "wallet_balance", "plan"}
client.usage()    # free: spend this period, by endpoint
```

Cached answers cost nothing (`cached=True`). `request_id` opens the full response later with `client.history_get(request_id)`.

## Errors

Failed calls raise a `LocalSEODataError` subclass carrying the HTTP `status`, the API's error `code`, its `message`, the `request_id`, and the full error object as `details`:

```python
from localseodata import Client, LocalSEODataError, InsufficientCreditsError

try:
    client.geogrid_scan(business="Joe's Pizza", location="Brooklyn, NY", keyword="pizza", grid_size="25x25")
except InsufficientCreditsError as err:
    print(f"Need {err.required_credits}, have {err.current_balance}")
except LocalSEODataError as err:
    print(err.status, err.code, err.message, err.request_id)
```

| Exception | When |
|---|---|
| `InvalidRequestError` | 400 / 422: `invalid_params`, `invalid_grid_size`, `upstream_input_rejected` |
| `AuthenticationError` | 401: `invalid_api_key`, `expired_api_key` |
| `InsufficientCreditsError` | 402: `insufficient_credits` (`required_credits`, `current_balance`) |
| `PermissionDeniedError` | 403: e.g. `email_not_verified`, `monitor_limit_reached` |
| `NotFoundError` | 404: `business_not_found`, `job_not_found`, `no_results`, ... |
| `RateLimitError` | 429 after retries ran out (`retry_after`) |
| `ServerError` | 5xx after retries ran out |
| `APIConnectionError` / `APITimeoutError` | no response after retries ran out (`status` is `None`) |
| `JobFailedError` | an async job finished with `status: "failed"` (`job`) |
| `JobTimeoutError` | an async job was still running after `wait_timeout` (`job_id`) |

## Retries

429s, 5xx responses, timeouts and network errors are retried up to `max_retries` times (3 by default) with exponential backoff and jitter (about 0.5s, 1s, 2s, ... capped at `retry_max_delay`). When the API sends `Retry-After` (or `error.retry_after`), the SDK waits that long instead. Other 4xx errors are never retried.

Billed `POST` calls are retried too. That is safe because the API deduplicates identical submits: a retried geogrid scan, AI sample or citation-gap job joins the job the first attempt started instead of paying twice, an identical citation audit that is still running is joined, and most other endpoints serve an identical recent call from cache at no charge. If you would rather never resend a billed call, pass `request_options={"max_retries": 0}`.

## Async jobs

Geogrid scans, local audits, AI answer sampling, AI citation gap and (with `wait_seconds`) citation audits run as jobs. Status polls are free.

- `geogrid_scan` and `local_audit` wait for the finished result by default (as in the quick start). Pass `wait=False` to get the job back right away.
- `ai_sample`, `ai_citation_gap` and `citation_audit` return what the API returns (the job, or the result if it is already done). Pass `wait=True` to wait.
- `wait_for_geogrid`, `wait_for_local_audit`, `wait_for_ai_sample`, `wait_for_ai_citation_gap` and `wait_for_citation_audit` take a job dict or a job id and poll until it is `complete` (returning the result) or `failed` (raising `JobFailedError`).

```python
job = client.geogrid_scan(business="Joe's Pizza", location="Brooklyn, NY", keyword="pizza", grid_size="9x9", wait=False)
print(job["job_id"], job.get("estimated_seconds"))

# ...later, or in another process
grid = client.wait_for_geogrid(job["job_id"], poll_interval=5, wait_timeout=900)
print(grid["average_rank"], grid["solv"])

sample = client.ai_sample(keyword="best plumber in Buffalo", platform="chat_gpt", samples=10)
answers = client.wait_for_ai_sample(sample)
```

A `JobTimeoutError` does not cancel anything: the job keeps running and you can wait for it again with its id.

## Reviews, authority and keyword opportunities

```python
# Google, Bing and Apple ratings in one call (9 credits for all three)
multi = client.multi_platform_reviews(business_name="Acme Plumbing", location="Denver, CO", platforms=["google", "bing", "apple"])
print(multi["combined_rating"])  # None when no platform has a rating
for platform, p in multi["platforms"].items():
    print(platform, p["matched"], p["rating"], p["count"], p["recent_trend"])
for missing in multi.get("unavailable_platforms", []):
    print("unavailable:", missing["platform"], missing["reason"])  # refunded

# Praise and complaint themes are opt-in on google_reviews, review_velocity and reputation_audit
velocity = client.review_velocity(business_name="Acme Plumbing", location="Denver, CO", sentiment=True)
if velocity.get("sentiment"):  # None if the model read failed (not charged)
    for theme in velocity["sentiment"]["negative"]:
        print(theme["label"], theme["count"], theme["quote"])

# Local authority: citations are scored by default and a fresh directory check can take up to 90s
authority = client.local_authority(business_name="Acme Plumbing", location="Denver, CO")
citations = authority["breakdown"]["citations"]  # None when not scored; see authority["notes"]
quick = client.local_authority(business_name="Acme Plumbing", location="Denver, CO", citations=False)

# Keyword opportunities, with the competitor domains that rank for each keyword (+20 credits each)
opps = client.keyword_opportunities(business_name="Acme Plumbing", location="Denver, CO", competitors=["rivalplumbing.com"])
for kw in opps["keywords"]:
    print(kw["keyword"], kw["search_volume"], kw["keyword_difficulty"], kw["competition_level"], kw["competitors"])
```

`multi_platform_reviews` no longer accepts `"trustpilot"`: the API rejects it with a 400 (`InvalidRequestError`). Keep the client's default 120-second `timeout` (or pass `request_options={"timeout": 120}`) for `local_authority` with citations on.

## Monitors

Monitors run a call on a schedule and record what changed. Managing them is free; each run costs the normal credits of its calls.

```python
monitor = client.monitors.create(
    name="Acme Plumbing — map pack",
    endpoint="/v1/serp/local-pack",
    params={"location": "Orchard Park, NY"},
    inputs=[{"keyword": "emergency plumber"}, {"keyword": "water heater repair"}],
    target={"name": "Acme Plumbing"},
    schedule={"every": "week", "day": "mon", "hour_utc": 13},
    deliveries=[{"type": "email", "mode": "immediate"}],
    max_credits_per_month=500,
)

client.monitors.list()
client.monitors.get(monitor["id"])
client.monitors.update(monitor["id"], inputs=[{"keyword": "emergency plumber"}])
client.monitors.pause(monitor["id"])  # resume(id)
client.monitors.run(monitor["id"])    # run now, at the normal price
client.monitors.events(monitor["id"], severity="alert")
client.monitors.series(monitor["id"], from_="2026-01-01T00:00:00Z")
client.monitors.runs(monitor["id"])   # get_run(id, run_id)
client.monitors.delete(monitor["id"])
```

Also: `monitors.preview(**fields)` (runs the first input once, saves nothing), `monitors.create_ai_visibility(...)` and `monitors.share_of_voice(id)`. Webhooks are signed with Standard Webhooks; get the secret with `client.webhook_secret()` and replace it with `client.rotate_webhook_secret()`.

## Any endpoint

`request` calls any path with the parameters as given and returns `data`:

```python
data = client.request("POST", "/v1/serp/local-pack", {"keyword": "plumber", "location": "Denver, CO", "limit": 10})
locations = client.request("GET", "/v1/locations/search", {"q": "Buffalo"})
```

## Methods

One method per endpoint in the [API reference](https://localseodata.com/docs). Each method's docstring has the endpoint's description, cost, arguments and documented response fields.

**SERP Endpoints**

| Method | Endpoint | |
|---|---|---|
| `local_pack` | `POST /v1/serp/local-pack` | Local Pack Rankings |
| `organic_serp` | `POST /v1/serp/organic` | Full SERP Analysis |
| `local_services_ads` | `POST /v1/serp/lsa` | Local Services Ads |
| `maps` | `POST /v1/serp/maps` | Google Maps SERP |
| `local_finder` | `POST /v1/serp/local-finder` | Local Finder |
| `ai_overview` | `POST /v1/serp/ai-overview` | AI Overview |
| `ai_mode` | `POST /v1/serp/ai-mode` | AI Mode |

**Business Data**

| Method | Endpoint | |
|---|---|---|
| `business_profile` | `POST /v1/business/profile` | Business Profile |
| `google_reviews` | `POST /v1/business/reviews` | Google Reviews |
| `qa` | `POST /v1/business/qa` | Google Q&A |

**Composite Endpoints**

| Method | Endpoint | |
|---|---|---|
| `local_audit` | `POST /v1/audit/local` | Local Audit |
| `local_audit_status(job_id)` | `GET /v1/audit/local/status/{job_id}` | Local Audit Status |
| `citation_audit` | `POST /v1/audit/citation` | Citation Audit |
| `reputation_audit` | `POST /v1/audit/reputation` | Reputation Audit |

**Apple Maps & Bing**

| Method | Endpoint | |
|---|---|---|
| `apple_maps` | `POST /v1/serp/apple-maps` | Apple Maps Rankings |
| `bing_local` | `POST /v1/serp/bing-local` | Bing Local Rankings |
| `apple_business_profile` | `POST /v1/business/apple-profile` | Apple Maps Business Profile |
| `bing_business_profile` | `POST /v1/business/bing-profile` | Bing Places Business Profile |

**Competitive Intelligence**

| Method | Endpoint | |
|---|---|---|
| `business_listings` | `POST /v1/business/listings` | Business Listings |
| `multi_platform_reviews` | `POST /v1/reviews/multi-platform` | Multi-Platform Reviews |
| `competitor_ads` | `POST /v1/ads/competitor` | Competitor Ads |
| `brand_mentions` | `POST /v1/brand/mentions` | Brand Mentions |

**Geogrid**

| Method | Endpoint | |
|---|---|---|
| `geogrid_scan` | `POST /v1/geogrid/scan` | Geogrid Rank Scan |
| `geogrid_status(job_id)` | `GET /v1/geogrid/status/{job_id}` | Geogrid Scan Status |
| `geogrid_map` | `POST /v1/geogrid/map` | Geogrid Map |

**Composite Reports**

| Method | Endpoint | |
|---|---|---|
| `competitor_gap` | `POST /v1/report/competitor-gap` | Competitor Gap Report |
| `review_velocity` | `POST /v1/reviews/velocity` | Review Velocity |
| `local_authority` | `POST /v1/score/local-authority` | Local Authority Score |
| `keyword_opportunities` | `POST /v1/keywords/local-opportunities` | Keyword Opportunities |

**Audits**

| Method | Endpoint | |
|---|---|---|
| `profile_health` | `POST /v1/profile/health` | Business Profile Health |
| `citation_consistency` | `POST /v1/audit/citation-consistency` | Citation Consistency Check |

**Keyword Research**

| Method | Endpoint | |
|---|---|---|
| `search_volume` | `POST /v1/keywords/search-volume` | Keyword Search Volume |
| `keyword_overview` | `POST /v1/keywords/overview` | Keyword Overview |
| `keyword_suggestions` | `POST /v1/keywords/suggestions` | Keyword Suggestions |
| `keywords_for_site` | `POST /v1/keywords/for-site` | Keywords for Site |
| `related_keywords` | `POST /v1/keywords/related` | Related Keywords |
| `keyword_trends` | `POST /v1/keywords/trends` | Google Trends |

**AI Optimization**

| Method | Endpoint | |
|---|---|---|
| `ai_keyword_data` | `POST /v1/ai/keyword-data` | AI Keyword Data |
| `ai_mentions` | `POST /v1/ai/mentions` | LLM Mentions |
| `ai_top_sources` | `POST /v1/ai/top-sources` | LLM Top Sources |
| `ai_top_pages` | `POST /v1/ai/top-pages` | LLM Top Pages |
| `ai_visibility` | `POST /v1/ai/visibility` | AI Visibility Score |
| `ai_compare` | `POST /v1/ai/compare` | AI Compare |
| `ai_llm_response` | `POST /v1/ai/llm-response` | LLM Response |
| `ai_scraper` | `POST /v1/ai/scraper` | AI Answer Capture |

**AI Visibility**

| Method | Endpoint | |
|---|---|---|
| `ai_match` | `POST /v1/ai/match` | AI Entity Match |
| `ai_sample` | `POST /v1/ai/sample` | AI Answer Sampling |
| `ai_sample_status(job_id)` | `GET /v1/ai/sample/status/{job_id}` | AI Sample Status |
| `ai_citation_gap` | `POST /v1/ai/citation-gap` | AI Citation Gap |
| `ai_citation_gap_status(job_id)` | `GET /v1/ai/citation-gap/status/{job_id}` | AI Citation Gap Status |

**Backlinks & Site**

| Method | Endpoint | |
|---|---|---|
| `backlink_summary` | `POST /v1/backlinks/summary` | Backlinks Summary |
| `backlink_gap` | `POST /v1/backlinks/gap` | Backlink Gap Analysis |
| `page_audit` | `POST /v1/site/page-audit` | Page Audit |

**Getting Started**

| Method | Endpoint | |
|---|---|---|
| `history_search` | `GET /v1/history` | History Search |
| `history_get(id)` | `GET /v1/history/{id}` | History Get |

**Locations**

| Method | Endpoint | |
|---|---|---|
| `location_search` | `GET /v1/locations/search` | Location Search |

**Account, jobs and monitors**

| Method | Endpoint |
|---|---|
| `balance()` | `GET /v1/account/balance` |
| `usage()` | `GET /v1/account/usage` |
| `webhook_secret()` / `rotate_webhook_secret()` | `GET /v1/account/webhook-secret`, `POST /v1/account/webhook-secret/rotate` |
| `citation_audit_status(job_id)` | `GET /v1/audit/citation/status/{job_id}` |
| `wait_for_geogrid`, `wait_for_local_audit`, `wait_for_ai_sample`, `wait_for_ai_citation_gap`, `wait_for_citation_audit` | the matching status endpoint, polled |
| `monitors.list / get / create / preview / create_ai_visibility / update / pause / resume / delete / run / runs / get_run / events / series / share_of_voice` | `/v1/monitors...` |
| `request(method, path, params)` | any |

## FAQ

### What is the Local SEO Data Python SDK?

It is the official Python client for the Local SEO Data API. `pip install localseodata` gives you one method per endpoint, with retries, credit tracking and waiting on async jobs built in.

### How much does it cost?

The SDK is free and MIT licensed. API calls are paid per call from a credit balance that never expires: 1 credit is $0.005, a local pack check is 2 credits and a 5x5 geogrid is 50. New accounts get 400 free credits, and `sk_test_` keys return realistic sample data for free. See [pricing](https://localseodata.com/pricing).

### Can I track Google Maps rankings with Python?

Yes. `geogrid_scan` searches a keyword from every point of a grid around a business and returns its rank at each point with share of local voice (SoLV), average rank (ARP) and average total rank (ATRP). `local_pack` and `maps` check a single location.

### Does it work with AI agents?

Yes. Call the SDK from your agent's tools, or connect the agent to the same tools through the [Local SEO Data MCP server](https://localseodata.com/docs/mcp-server) instead of writing code.

### Is there a Node.js version?

Yes, the [Node.js SDK](https://github.com/localseodata/node-sdk) has the same methods and behavior.

## Related projects

- [Local Rank Tracker](https://github.com/localseodata/local-rank-tracker): free, open-source geogrid rank tracker built on this API
- [Local AI Visibility Tracker](https://github.com/localseodata/local-ai-visibility-tracker): free, open-source tracker for ChatGPT, Gemini and Google AI Mode recommendations
- [Node.js SDK](https://github.com/localseodata/node-sdk)
- [Local SEO Skills](https://github.com/madeinsweats/localseoskills): open-source local SEO skills for Claude, powered by the same data

## Development

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
python scripts/generate.py   # regenerate _endpoints.py from spec/openapi.json
pytest
mypy
python -m build
```

`src/localseodata/_endpoints.py` is generated from `spec/openapi.json` (the spec the API serves at `https://localseodata.com/openapi.json`) by `scripts/generate.py` and committed. To pick up new endpoints, run `python scripts/update_spec.py && python scripts/generate.py`.

## Releasing

Publishing runs in GitHub Actions (`.github/workflows/publish.yml`) when a `v*` tag is pushed, using PyPI [trusted publishing](https://docs.pypi.org/trusted-publishers/) (no API token):

1. One time: on PyPI, add a pending trusted publisher for the project `localseodata` (Account settings → Publishing): owner `localseodata`, repository `python-sdk`, workflow `publish.yml`, environment `pypi`. In the GitHub repository, create the `pypi` environment (Settings → Environments), optionally with required reviewers.
2. Bump `src/localseodata/_version.py` and `CHANGELOG.md`, merge to `main`.
3. `git tag v0.1.0 && git push origin v0.1.0`. The workflow checks the tag matches the version, runs the tests, builds, smoke-tests the wheel and publishes.

## License

MIT
