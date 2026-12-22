"""DA, messaging and DPI commons sources: paths, fixed params, auth and per-widget rows."""

import asyncio
import json
from datetime import date, timedelta

import httpx
import pytest

from app.core.config import Settings
from app.services import upstream
from app.services.reports import _widget_rows
from app.services.spec_builder import (
    build_spec_from_rows,
    category_kpis_from_payload,
    tally,
)


@pytest.fixture
def calls(monkeypatch):
    seen: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path.endswith("/auth/login"):
            return httpx.Response(200, json={"data": {"access_token": "jwt"}}, headers={"x-auth-key": "key"})
        meta = {"calendar": request.url.params.get("calendar")} if request.url.host == "consent.test" else {}
        return httpx.Response(200, json={"status": True, "data": {"rows": [{"total_calls": 5}]}, "meta": meta})

    real = httpx.AsyncClient
    monkeypatch.setattr(upstream.httpx, "AsyncClient", lambda *a, **k: real(*a, transport=httpx.MockTransport(answer), **k))
    upstream._auth_cache.clear()
    return seen


def fetch(service, key, **values):
    s = Settings(_env_file=None, **{f"upstream_{service}_base_url": f"http://{service}.test", **values})
    return asyncio.run(upstream.fetch_chart(service=service, chart_key=key, settings=s))


def test_fixed_params_and_rolling_dates():
    name, params = upstream.split_key("visits?groupBy=month&from=-30d&to=today")
    assert name == "visits"
    assert params == {
        "groupBy": "month",
        "from": (date.today() - timedelta(days=30)).isoformat(),
        "to": date.today().isoformat(),
    }
    assert upstream.chart_path("da", "visits?groupBy=month") == "/api/v1/da-services/charts/visits"
    assert upstream.chart_path("grievance", "grvKpis") == "/api/v1/charts/grvKpis"


def test_da_chart_path_and_params(calls):
    fetch("da", "visits?groupBy=woreda")
    assert calls[0].url.path == "/api/v1/da-services/charts/visits"
    assert calls[0].url.params["groupBy"] == "woreda"


def test_messaging_sends_its_token(calls):
    fetch("messaging", "msgKpis", upstream_messaging_token="stats-reader")
    assert calls[0].headers["Authorization"] == "Bearer stats-reader"


def test_sandbox_signs_in_once_and_posts_usage_query(calls):
    creds = {"upstream_sandbox_username": "reports", "upstream_sandbox_password": "pw"}
    data, meta = fetch("sandbox", "api-usage?group_by=participant", **creds)
    fetch("sandbox", "auth/dashboard?period=week", **creds)
    login, usage, dashboard = calls
    assert login.url.path == "/admin/auth/login"
    assert usage.method == "POST" and json.loads(usage.content) == {"group_by": "participant"}
    assert usage.headers["x-access-token"] == "jwt" and usage.headers["x-auth-key"] == "key"
    assert dashboard.method == "GET" and dashboard.url.params["period"] == "week"
    assert meta["upstream_ok"] and data == {"rows": [{"total_calls": 5}]}


def test_tally_counts_and_splits():
    rows = [{"p": "a", "d": "permit"}, {"p": "a", "d": "deny"}, {"p": None, "d": "deny"}]
    assert tally(rows, "p", "d") == [
        {"p": "a", "total": 2, "permit": 1, "deny": 1},
        {"p": "unknown", "total": 1, "deny": 1},
    ]
    assert tally([{"c": "sms", "n": 3}, {"c": "sms", "n": 4}], "c", value="n") == [{"c": "sms", "total": 7}]


def test_widget_rows():
    charts = {"main": [{"x": 1}], "kpis": [{"by_channel": [{"channel": "sms"}]}]}
    assert _widget_rows({}, charts, "main", [{"x": 1}], "auto") == [{"x": 1}]
    assert _widget_rows({"chart_key": "kpis", "rows": "0.by_channel"}, charts, "main", [], "auto") == [{"channel": "sms"}]
    pairs = {"main": [{"bucket": "at_risk", "count": 4}, {"bucket": "breached", "count": 1}]}
    assert _widget_rows({"pivot": ["bucket", "count"]}, pairs, "main", [], "auto") == [{"at_risk": 4, "breached": 1}]


def test_spec_labels_and_months():
    rows = [{"month_start": "2026-11-01", "n": 3}, {"month_start": "2026-12-01", "n": 5}]
    spec = build_spec_from_rows(rows, {"label_field": "month_start", "value_fields": ["n"], "months": ["month_start"],
                                       "labels": {"n": "Applications"}})
    assert spec["labels"] == ["2026-11", "2026-12"]
    assert spec["datasets"][0]["label"] == "Applications"
    assert build_spec_from_rows(rows, {"value_fields": ["n"], "table": ["n"]})["table"]["rows"] == [{"n": 3}, {"n": 5}]
    table = build_spec_from_rows(rows, {"type": "table", "column_fields": ["month_start"], "labels": {"month_start": "Month"}})
    assert table["columns"][0]["label"] == "Month"


def test_grievance_library_tiles_read_metric_rows():
    data = [{"metric": "total", "value": 12}, {"metric": "awaiting_action", "value": 5, "delta": 2}]
    tiles = category_kpis_from_payload("grievance", data)
    assert [t["value"] for t in tiles[:2]] == ["12", "5"]
    assert tiles[1]["hint"] == "2 new this week"


def test_dates_calendar(calls):
    _, meta = fetch("da", "visits")
    assert meta["calendar"] == "gregorian"
    _, meta = fetch("messaging", "msgTrend")
    assert meta["calendar"] == "ethiopian"
    _, meta = fetch("consent", "verifications?calendar=ethiopian")  # honoured, so echoed
    assert meta["calendar"] == "ethiopian"
