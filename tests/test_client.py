from __future__ import annotations

import inspect
import json
from pathlib import Path
from typing import Any, Dict, List

import httpx
import pytest

import localseodata
from localseodata import (
    APIConnectionError,
    APITimeoutError,
    AuthenticationError,
    Client,
    InsufficientCreditsError,
    InvalidRequestError,
    JobFailedError,
    JobTimeoutError,
    LocalSEODataError,
    NotFoundError,
    RateLimitError,
    ServerError,
)
from localseodata._base import parse_retry_after, retry_delay

from .conftest import Recorder, api_error, make_client, ok


# -- construction ----------------------------------------------------------


def test_key_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    rec = Recorder(ok({}))
    monkeypatch.setenv("LOCALSEODATA_API_KEY", "sk_env_primary")
    Client(http_client=httpx.Client(transport=httpx.MockTransport(rec))).balance()
    monkeypatch.delenv("LOCALSEODATA_API_KEY")
    monkeypatch.setenv("LSD_API_KEY", "sk_env_short")
    Client(http_client=httpx.Client(transport=httpx.MockTransport(rec))).balance()
    assert [r.headers["authorization"] for r in rec.requests] == ["Bearer sk_env_primary", "Bearer sk_env_short"]


def test_missing_key() -> None:
    with pytest.raises(LocalSEODataError, match="No API key") as exc:
        Client()
    assert exc.value.code == "missing_api_key"


def test_base_url_and_headers() -> None:
    rec = Recorder(ok({}))
    make_client(rec, headers={"X-Team": "a"}).local_pack(keyword="k", location="l", request_options={"headers": {"X-Trace": "t"}})
    make_client(rec, base_url="http://localhost:8787/").balance()
    first, second = rec.requests
    assert str(first.url) == "https://api.localseodata.com/v1/serp/local-pack"
    assert str(second.url) == "http://localhost:8787/v1/account/balance"
    assert first.headers["authorization"] == "Bearer sk_test_123"
    assert first.headers["content-type"] == "application/json"
    assert first.headers["accept"] == "application/json"
    assert first.headers["x-team"] == "a" and first.headers["x-trace"] == "t"
    assert first.headers["user-agent"].startswith("localseodata-python/")


def test_context_manager_closes_own_client() -> None:
    with Client(api_key="k") as c:
        assert isinstance(c, Client)
    assert c._http.is_closed


# -- quick start from the docs ----------------------------------------------


def test_quick_start_local_pack() -> None:
    rec = Recorder(ok({"results": [{"position": 1, "name": "Roto-Rooter"}]}, credits_used=2, credits_remaining=398))
    client = make_client(rec)
    results = client.local_pack(keyword="plumber", location="Denver, CO")
    assert rec.calls() == ["POST /v1/serp/local-pack"]
    assert rec.body(0) == {"keyword": "plumber", "location": "Denver, CO"}
    assert results["results"][0]["name"] == "Roto-Rooter"


def test_quick_start_geogrid_waits_by_default() -> None:
    rec = Recorder(
        ok({"job_id": "geo_1", "status": "pending", "poll_url": "/v1/geogrid/status/geo_1"}, credits_used=50, credits_remaining=350),
        ok({"job_id": "geo_1", "status": "processing"}),
        ok({"job_id": "geo_1", "status": "complete", "average_rank": 2.4, "grid": [[1, 2], [3, 4]]}, credits_remaining=350),
    )
    client = make_client(rec)
    grid = client.geogrid_scan(business="Joe's Pizza", location="Brooklyn, NY", keyword="pizza", grid_size="5x5")
    assert rec.body(0) == {"business": "Joe's Pizza", "location": "Brooklyn, NY", "keyword": "pizza", "grid_size": "5x5"}
    assert rec.calls()[1:] == ["GET /v1/geogrid/status/geo_1", "GET /v1/geogrid/status/geo_1"]
    assert grid["status"] == "complete" and grid["average_rank"] == 2.4
    assert client.total_credits_used == 50
    assert client.credits_remaining == 350


def test_geogrid_wait_false_returns_job() -> None:
    rec = Recorder(ok({"job_id": "geo_2", "status": "pending"}))
    job = make_client(rec).geogrid_scan(business="b", location="l", keyword="k", wait=False)
    assert job == {"job_id": "geo_2", "status": "pending"}
    assert len(rec.requests) == 1


def test_geogrid_cached_result_returns_without_polling() -> None:
    rec = Recorder(ok({"status": "complete", "grid": [], "cached": True}, cached=True))
    assert make_client(rec).geogrid_scan(business="b", location="l", keyword="k")["grid"] == []
    assert len(rec.requests) == 1


def test_quick_start_local_audit() -> None:
    rec = Recorder(ok({"job_id": "audit_1", "status": "pending"}), ok({"job_id": "audit_1", "status": "complete", "score": 71}))
    audit = make_client(rec).local_audit(business_name="Mike's Plumbing", location="Denver, CO")
    assert rec.body(0) == {"business_name": "Mike's Plumbing", "location": "Denver, CO"}
    assert rec.calls()[1] == "GET /v1/audit/local/status/audit_1"
    assert audit["score"] == 71


# -- endpoints changed on 2026-12-15 ---------------------------------------------

SENTIMENT = {
    "positive": [{"label": "Fast response", "count": 4, "quote": "They came within the hour."}],
    "negative": [{"label": "Pricing", "count": 2, "quote": "A bit expensive."}],
    "reviews_analyzed": 20,
    "model": "claude-sonnet-5",
}


def test_multi_platform_reviews_google_bing_apple() -> None:
    data = {
        "platforms": {
            "google": {"matched": True, "rating": 4.6, "count": 212, "recent_trend": "improving", "data_source": "google_reviews"},
            "bing": {"matched": True, "rating": 4.2, "count": 18, "recent_trend": None, "data_source": "bing_places"},
        },
        "combined_rating": 4.57,
        "total_reviews": 230,
        "unavailable_platforms": [{"platform": "apple", "reason": "lookup failed"}],
    }
    rec = Recorder(ok(data, credits_used=4))
    result = make_client(rec).multi_platform_reviews(business_name="Acme", location="Denver, CO", platforms=["google", "bing", "apple"])
    assert rec.calls() == ["POST /v1/reviews/multi-platform"]
    assert rec.body(0) == {"business_name": "Acme", "location": "Denver, CO", "platforms": ["google", "bing", "apple"]}
    assert result["platforms"]["google"]["recent_trend"] == "improving"
    assert "trustpilot" not in result["platforms"]
    assert result["unavailable_platforms"][0]["platform"] == "apple"


def test_multi_platform_reviews_trustpilot_is_rejected() -> None:
    rec = Recorder(api_error(400, "invalid_params", 'platforms: "trustpilot" is not supported.'))
    with pytest.raises(InvalidRequestError, match="trustpilot"):
        make_client(rec).multi_platform_reviews(business_name="Acme", location="Denver, CO", platforms=["trustpilot"])  # type: ignore[list-item]
    assert len(rec.requests) == 1


def test_multi_platform_reviews_combined_rating_can_be_null() -> None:
    rec = Recorder(ok({"platforms": {"apple": {"matched": False, "rating": None, "count": 0, "recent_trend": None, "data_source": "apple_maps"}}, "combined_rating": None, "total_reviews": 0}))
    assert make_client(rec).multi_platform_reviews(business_name="Acme", location="Denver, CO", platforms=["apple"])["combined_rating"] is None


@pytest.mark.parametrize(
    "method, path, data",
    [
        ("google_reviews", "/v1/business/reviews", {"reviews": [], "total_reviews": 212, "average_rating": 4.6}),
        ("review_velocity", "/v1/reviews/velocity", {"reviews_per_month": 3.2, "rating_trend": "stable", "reply_rate": 0.5}),
        ("reputation_audit", "/v1/audit/reputation", {"reputation_score": 81, "platforms": {"google": {"rating": 4.6, "count": 212, "trend": None}}, "response_rate": 0.5, "recommendations": []}),
    ],
)
def test_sentiment_is_opt_in(method: str, path: str, data: Dict[str, Any]) -> None:
    rec = Recorder(ok(data), ok({**data, "sentiment": SENTIMENT}))
    c: Any = make_client(rec)
    plain = getattr(c, method)(business_name="Acme", location="Denver, CO")
    with_sentiment = getattr(c, method)(business_name="Acme", location="Denver, CO", sentiment=True)
    assert rec.calls() == [f"POST {path}", f"POST {path}"]
    assert rec.body(0) == {"business_name": "Acme", "location": "Denver, CO"}
    assert rec.body(1) == {"business_name": "Acme", "location": "Denver, CO", "sentiment": True}
    assert "sentiment" not in plain and "sentiment_themes" not in plain
    assert with_sentiment["sentiment"]["negative"][0]["label"] == "Pricing"


def test_local_authority_citations_param_and_nullable_component() -> None:
    data = {
        "authority_score": 74,
        "breakdown": {
            "ranking": {"score": 20, "max": 25, "detail": "#2 in the local pack"},
            "reviews": {"score": 24, "max": 30, "detail": "212 reviews, 4.6 stars"},
            "profile": {"score": 15, "max": 25, "detail": "Profile 60% complete"},
            "citations": None,
        },
        "percentile": "Top 25%",
        "notes": ["Citations were not scored (citations: false); the score is out of the other three parts, rescaled to 100."],
    }
    rec = Recorder(ok(data, credits_used=10))
    result = make_client(rec).local_authority(business_name="Acme", location="Denver, CO", citations=False)
    assert rec.body(0) == {"business_name": "Acme", "location": "Denver, CO", "citations": False}
    assert result["breakdown"]["citations"] is None and result["notes"]


def test_local_authority_default_timeout_covers_a_directory_check() -> None:
    rec = Recorder(ok({"authority_score": 70}))
    make_client(rec).local_authority(business_name="Acme", location="Denver, CO")
    assert "citations" not in rec.body(0)
    timeouts = rec.requests[0].extensions["timeout"]
    assert min(timeouts.values()) >= 120


def test_keyword_opportunities_with_competitors() -> None:
    data = {
        "keywords": [
            {"keyword": "emergency plumber", "search_volume": 880, "keyword_difficulty": 34, "competition_level": "HIGH", "competitors": [{"domain": "rivalplumbing.com", "position": 3}]},
        ],
        "competitors": [{"domain": "rivalplumbing.com", "status": "ok", "keywords_ranked": 1}],
        "ranking_scope": "country",
    }
    rec = Recorder(ok(data, credits_used=24))
    result = make_client(rec).keyword_opportunities(business_name="Acme", location="Denver, CO", competitors=["rivalplumbing.com"])
    assert rec.calls() == ["POST /v1/keywords/local-opportunities"]
    assert rec.body(0) == {"business_name": "Acme", "location": "Denver, CO", "competitors": ["rivalplumbing.com"]}
    kw = result["keywords"][0]
    assert set(kw) == {"keyword", "search_volume", "keyword_difficulty", "competition_level", "competitors"}
    assert result["ranking_scope"] == "country"


# -- parameters ---------------------------------------------------------------


def test_none_values_are_dropped_and_extra_is_sent() -> None:
    rec = Recorder(ok({}))
    make_client(rec).local_pack(keyword="k", location="l", limit=None, new_param=True)
    assert rec.body(0) == {"keyword": "k", "location": "l", "new_param": True}


def test_nested_typed_dict_param() -> None:
    rec = Recorder(ok({"matched": True}))
    make_client(rec).ai_match(target={"business_name": "Acme", "place_id": "p", "location": "Buffalo, NY"}, businesses=[{"name": "Acme"}])
    assert rec.body(0) == {"target": {"business_name": "Acme", "place_id": "p", "location": "Buffalo, NY"}, "businesses": [{"name": "Acme"}]}


def test_get_params_go_in_query_and_keywords_are_escaped() -> None:
    rec = Recorder(ok({"entries": []}))
    make_client(rec).history_search(business_name="Acme", limit=5, from_="2026-01-01")
    req = rec.requests[0]
    assert req.method == "GET" and req.content == b""
    assert dict(req.url.params) == {"business_name": "Acme", "limit": "5", "from": "2026-01-01"}


def test_path_params_are_encoded() -> None:
    rec = Recorder(ok({}))
    make_client(rec).history_get("req/1 2")
    assert rec.requests[0].url.raw_path == b"/v1/history/req%2F1%202"
    with pytest.raises(TypeError):
        make_client(rec).geogrid_status("")


# -- credits --------------------------------------------------------------------


def test_credit_tracking() -> None:
    rec = Recorder(
        ok({}, request_id="req_a", credits_used=2, credits_remaining=98),
        ok({}, request_id="req_b", credits_used=0, credits_remaining=98, cached=True),
    )
    client = make_client(rec)
    assert client.last_response is None and client.credits_remaining is None
    client.maps(keyword="k", location="l")
    meta = client.last_response
    assert meta is not None
    assert (meta.request_id, meta.credits_used, meta.credits_remaining, meta.cached, meta.http_status) == ("req_a", 2, 98, False, 200)
    client.maps(keyword="k", location="l")
    assert client.last_response is not None and client.last_response.cached is True
    assert client.total_credits_used == 2
    assert client.credits_remaining == 98


def test_402_records_balance() -> None:
    rec = Recorder(api_error(402, "insufficient_credits", "need more", required_credits=50, current_balance=7))
    client = make_client(rec)
    with pytest.raises(InsufficientCreditsError) as exc:
        client.geogrid_scan(business="b", location="l", keyword="k")
    assert exc.value.required_credits == 50 and exc.value.current_balance == 7
    assert client.credits_remaining == 7


# -- errors ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "status,code,cls",
    [(400, "invalid_params", InvalidRequestError), (401, "invalid_api_key", AuthenticationError), (404, "business_not_found", NotFoundError)],
)
def test_error_mapping_without_retry(status: int, code: str, cls: type) -> None:
    rec = Recorder(api_error(status, code, "bad"))
    with pytest.raises(cls) as exc:
        make_client(rec).business_profile(business_name="x", location="y")
    err = exc.value
    assert isinstance(err, LocalSEODataError)
    assert (err.status, err.code, err.request_id, err.message) == (status, code, "req_err", "bad")
    assert f"[{status} {code}] bad (request_id=req_err)" == str(err)
    assert len(rec.requests) == 1


def test_non_json_error_body() -> None:
    rec = Recorder(httpx.Response(502, text="Bad Gateway"))
    with pytest.raises(ServerError) as exc:
        make_client(rec, max_retries=0).balance()
    assert exc.value.status == 502 and exc.value.message == "Bad Gateway"


# -- retries ----------------------------------------------------------------------


def test_retries_429_and_5xx_then_succeeds() -> None:
    rec = Recorder(
        api_error(429, "rate_limited", "slow", headers={"Retry-After": "0"}, retry_after=0),
        api_error(503, "upstream_error", "busy"),
        ok({"results": []}),
    )
    assert make_client(rec).local_pack(keyword="k", location="l") == {"results": []}
    assert len(rec.requests) == 3
    assert rec.body(2) == rec.body(0)  # identical resubmit; the API dedupes


def test_gives_up_after_max_retries() -> None:
    rec = Recorder(api_error(500, "internal_error", "boom"))
    with pytest.raises(ServerError):
        make_client(rec, max_retries=2).local_pack(keyword="k", location="l")
    assert len(rec.requests) == 3


def test_per_call_max_retries() -> None:
    rec = Recorder(api_error(500, "internal_error", "boom"))
    with pytest.raises(ServerError):
        make_client(rec).local_pack(keyword="k", location="l", request_options={"max_retries": 0})
    assert len(rec.requests) == 1


def test_rate_limit_error_after_retries() -> None:
    rec = Recorder(api_error(429, "rate_limited", "slow", headers={"Retry-After": "0"}))
    with pytest.raises(RateLimitError) as exc:
        make_client(rec, max_retries=0).local_pack(keyword="k", location="l")
    assert exc.value.retry_after == 0


def test_never_retries_other_4xx() -> None:
    rec = Recorder(api_error(402, "insufficient_credits"), ok({}))
    with pytest.raises(InsufficientCreditsError):
        make_client(rec).local_pack(keyword="k", location="l")
    assert len(rec.requests) == 1


def test_network_errors_are_retried_then_wrapped() -> None:
    rec = Recorder(httpx.ConnectError("refused"), ok({"ok": 1}))
    assert make_client(rec).balance() == {"ok": 1}
    assert len(rec.requests) == 2

    failing = Recorder(httpx.ConnectError("refused"))
    with pytest.raises(APIConnectionError) as exc:
        make_client(failing, max_retries=1).balance()
    assert exc.value.code == "connection_error" and exc.value.status is None
    assert isinstance(exc.value.__cause__, httpx.ConnectError)
    assert len(failing.requests) == 2


def test_timeouts_are_retried_then_raised() -> None:
    rec = Recorder(httpx.ReadTimeout("slow"))
    with pytest.raises(APITimeoutError) as exc:
        make_client(rec, max_retries=1).balance()
    assert exc.value.code == "timeout"
    assert len(rec.requests) == 2


def test_honours_retry_after() -> None:
    rec = Recorder(api_error(429, "rate_limited", "slow", headers={"Retry-After": "7"}), api_error(429, "site_busy", "busy", retry_after=4), ok({}))
    client = make_client(rec)
    slept: List[float] = []
    client._sleep = slept.append  # type: ignore[assignment]
    client.balance()
    assert slept == [7.0, 4.0]


def test_backoff_has_jitter_and_caps() -> None:
    assert retry_delay(0, 0.5, 60, None, rand=0) == 0.25
    assert retry_delay(0, 0.5, 60, None, rand=1) == 0.5
    assert retry_delay(3, 0.5, 60, None, rand=1) == 4.0
    assert retry_delay(20, 0.5, 8, None, rand=1) == 8.0
    assert retry_delay(0, 0.5, 60, 3) == 3
    assert retry_delay(0, 0.5, 10, 120) == 10
    assert 0.25 <= retry_delay(0, 0.5, 60, None) <= 0.5


def test_parse_retry_after() -> None:
    assert parse_retry_after("5") == 5
    assert parse_retry_after(None) is None
    assert parse_retry_after("soon") is None
    assert parse_retry_after("Thu, 01 Jan 2026 00:00:10 GMT", now=1767225600.0) == 10


# -- async jobs ---------------------------------------------------------------------


def test_ai_sample_returns_job_and_wait_for_polls() -> None:
    rec = Recorder(ok({"job_id": "smp_1", "status": "pending"}), ok({"job_id": "smp_1", "status": "pending"}), ok({"job_id": "smp_1", "status": "complete", "rate": 0.4}))
    client = make_client(rec)
    job = client.ai_sample(keyword="best plumber in Buffalo", platform="chat_gpt", samples=5)
    assert job["status"] == "pending"
    assert client.wait_for_ai_sample(job)["rate"] == 0.4
    assert rec.calls() == ["POST /v1/ai/sample", "GET /v1/ai/sample/status/smp_1", "GET /v1/ai/sample/status/smp_1"]


def test_ai_citation_gap_wait_true() -> None:
    rec = Recorder(ok({"job_id": "gap_1", "status": "pending"}), ok({"job_id": "gap_1", "status": "complete", "gaps": []}))
    res = make_client(rec).ai_citation_gap(business_name="Acme", location="Buffalo, NY", category="plumbers", wait=True)
    assert res["gaps"] == []
    assert rec.calls()[1] == "GET /v1/ai/citation-gap/status/gap_1"


def test_citation_audit_wait_seconds_and_wait_for() -> None:
    rec = Recorder(ok({"job_id": "cit_1", "status": "running"}), ok({"job_id": "cit_1", "status": "complete", "score": 88}))
    client = make_client(rec)
    job = client.citation_audit(business_name="Acme", address="1 Main St", phone="555", wait_seconds=30)
    assert rec.body(0)["wait_seconds"] == 30
    assert client.wait_for_citation_audit(job["job_id"])["score"] == 88
    assert rec.calls()[1] == "GET /v1/audit/citation/status/cit_1"


def test_job_failed() -> None:
    rec = Recorder(ok({"job_id": "geo_f", "status": "pending"}), ok({"job_id": "geo_f", "status": "failed", "error": "No listing found"}))
    with pytest.raises(JobFailedError) as exc:
        make_client(rec).geogrid_scan(business="b", location="l", keyword="k")
    assert exc.value.job["error"] == "No listing found"
    assert "No listing found" in str(exc.value)


def test_job_timeout() -> None:
    rec = Recorder(ok({"job_id": "geo_t", "status": "processing"}))
    with pytest.raises(JobTimeoutError) as exc:
        make_client(rec).wait_for_geogrid("geo_t", wait_timeout=0.02, poll_interval=0.005)
    assert exc.value.job_id == "geo_t"


def test_wait_for_rejects_bad_job() -> None:
    with pytest.raises(TypeError):
        make_client(Recorder(ok({}))).wait_for_geogrid({"status": "pending"})


def test_status_methods() -> None:
    rec = Recorder(ok({"job_id": "x", "status": "pending"}))
    c = make_client(rec)
    c.geogrid_status("x")
    c.local_audit_status("x")
    c.ai_sample_status("x")
    c.ai_citation_gap_status("x")
    c.citation_audit_status("x")
    assert rec.calls() == [
        "GET /v1/geogrid/status/x",
        "GET /v1/audit/local/status/x",
        "GET /v1/ai/sample/status/x",
        "GET /v1/ai/citation-gap/status/x",
        "GET /v1/audit/citation/status/x",
    ]


# -- monitors, account, escape hatch ----------------------------------------------------


def test_monitors_crud() -> None:
    rec = Recorder(ok({"id": "mon_1"}))
    c = make_client(rec)
    c.monitors.create(
        name="Acme — map pack",
        endpoint="/v1/serp/local-pack",
        params={"location": "Orchard Park, NY"},
        inputs=[{"keyword": "emergency plumber"}],
        target={"name": "Acme Plumbing"},
        schedule={"every": "week", "day": "mon", "hour_utc": 13},
        deliveries=[{"type": "email", "mode": "immediate"}],
        max_credits_per_month=500,
    )
    c.monitors.list(status="active")
    c.monitors.get("mon_1")
    c.monitors.update("mon_1", name="renamed", target=None)
    c.monitors.pause("mon_1")
    c.monitors.resume("mon_1")
    c.monitors.run("mon_1")
    c.monitors.runs("mon_1", limit=10)
    c.monitors.get_run("mon_1", "run_1")
    c.monitors.events("mon_1", severity="alert")
    c.monitors.series("mon_1", from_="2026-01-01T00:00:00Z")
    c.monitors.share_of_voice("mon_1")
    c.monitors.preview(endpoint="/v1/serp/maps", inputs=[{"keyword": "k"}], schedule={"every": "week"})
    c.monitors.create_ai_visibility(name="AI", prompts=["p"], platforms=["chat_gpt"], target={"name": "Acme"}, schedule={"every": "week"})
    c.monitors.delete("mon_1")
    c.balance()
    c.usage()
    c.webhook_secret()
    c.rotate_webhook_secret()
    assert [f"{r.method} {r.url.raw_path.decode()}" for r in rec.requests] == [
        "POST /v1/monitors",
        "GET /v1/monitors?status=active",
        "GET /v1/monitors/mon_1",
        "PATCH /v1/monitors/mon_1",
        "PATCH /v1/monitors/mon_1",
        "PATCH /v1/monitors/mon_1",
        "POST /v1/monitors/mon_1/run",
        "GET /v1/monitors/mon_1/runs?limit=10",
        "GET /v1/monitors/mon_1/runs/run_1",
        "GET /v1/monitors/mon_1/events?severity=alert",
        "GET /v1/monitors/mon_1/series?from=2026-01-01T00%3A00%3A00Z",
        "GET /v1/monitors/mon_1/share-of-voice",
        "POST /v1/monitors/preview",
        "POST /v1/monitors/ai-visibility",
        "DELETE /v1/monitors/mon_1",
        "GET /v1/account/balance",
        "GET /v1/account/usage",
        "GET /v1/account/webhook-secret",
        "POST /v1/account/webhook-secret/rotate",
    ]
    assert rec.body(0) == {
        "name": "Acme — map pack",
        "endpoint": "/v1/serp/local-pack",
        "params": {"location": "Orchard Park, NY"},
        "inputs": [{"keyword": "emergency plumber"}],
        "target": {"name": "Acme Plumbing"},
        "schedule": {"every": "week", "day": "mon", "hour_utc": 13},
        "deliveries": [{"type": "email", "mode": "immediate"}],
        "max_credits_per_month": 500,
    }
    assert rec.body(3) == {"name": "renamed", "target": None}
    assert rec.body(4) == {"status": "paused"} and rec.body(5) == {"status": "active"}
    assert rec.requests[14].content == b""


def test_request_escape_hatch() -> None:
    rec = Recorder(ok({"x": 1}))
    c = make_client(rec)
    assert c.request("POST", "/v1/serp/local-pack", {"keyword": "k", "location": "l"}) == {"x": 1}
    assert rec.body(0) == {"keyword": "k", "location": "l"}
    c.request("GET", "/v1/locations/search", {"q": "Buffalo"})
    assert rec.requests[1].url.query == b"q=Buffalo"


# -- generated surface ------------------------------------------------------------------


def test_one_method_per_spec_operation() -> None:
    spec = json.loads((Path(__file__).resolve().parent.parent / "spec" / "openapi.json").read_text(encoding="utf-8"))
    ops = [(m.upper(), p) for p, ms in spec["paths"].items() for m in ms]
    assert sorted((m, p) for _, m, p in localseodata.ENDPOINTS) == sorted(ops)


def test_every_generated_method_calls_its_path() -> None:
    rec = Recorder(ok({"status": "complete"}))
    c: Any = make_client(rec)
    for name, method, path in localseodata.ENDPOINTS:
        n_path = path.count("{")
        fn = getattr(c, name)
        params = inspect.signature(fn).parameters
        kwargs: Dict[str, Any] = {k: "x" for k, p in params.items() if p.kind is p.KEYWORD_ONLY and p.default is p.empty}
        if "wait" in params:
            kwargs["wait"] = False
        fn(*(["id1"] * n_path), **kwargs)
        last = rec.requests[-1]
        expected = path.replace("{job_id}", "id1").replace("{id}", "id1")
        assert (last.method, last.url.path) == (method, expected), name
