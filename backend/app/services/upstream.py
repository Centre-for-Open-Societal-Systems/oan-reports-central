"""Fetch chart payloads from the upstream dashboard services (shapes in postman/)."""

from __future__ import annotations

from datetime import date, timedelta
from time import monotonic
from typing import Any
from urllib.parse import parse_qsl

import httpx

from app.core.config import Settings, get_settings


def _base_for(service: str, settings: Settings) -> str:
    mapping = {
        "a2c": settings.upstream_a2c_base_url,
        "grievance": settings.upstream_grievance_base_url,
        "farmer": settings.upstream_farmer_base_url,
        "livestock": settings.upstream_livestock_base_url,
        "crop": settings.upstream_crop_base_url,
        "gateway": settings.upstream_gateway_base_url,
        "da": settings.upstream_da_base_url,
        "messaging": settings.upstream_messaging_base_url,
        "partner": settings.upstream_partner_base_url,
        "consent": settings.upstream_consent_base_url,
        "sandbox": settings.upstream_sandbox_base_url,
    }
    return (mapping.get(service) or "").rstrip("/")


# Upstreams that don't serve their data at /api/v1/charts/{key}.
CHART_PATHS = {
    "da": "/api/v1/da-services/charts/{key}",
    "partner": "/{key}",
    "consent": "/consent/v1/{key}",
    "sandbox": "/admin/{key}",
}
# Sandbox reports that take their filters as a JSON body.
POST_CHARTS = {"api-usage"}

# Every upstream is asked for dates in the user's calendar (calendar=ethiopian|gregorian). One that
# honours it says so in meta.calendar; otherwise its dates are in the calendar listed here.
CALENDARS = ("ethiopian", "gregorian")
DATE_CALENDARS = {"messaging": "ethiopian"}


def _param(value: str) -> str:
    """'today' and '-<n>d' become dates, so a report can ask for a rolling window."""
    if value == "today":
        return date.today().isoformat()
    if value[:1] == "-" and value[-1:] == "d" and value[1:-1].isdigit():
        return (date.today() - timedelta(days=int(value[1:-1]))).isoformat()
    return value


def split_key(chart_key: str) -> tuple[str, dict]:
    """'visits?groupBy=month' -> ('visits', {'groupBy': 'month'})."""
    name, _, query = chart_key.partition("?")
    return name, {k: _param(v) for k, v in parse_qsl(query)}


def chart_path(service: str, chart_key: str) -> str:
    return CHART_PATHS.get(service, "/api/v1/charts/{key}").format(key=split_key(chart_key)[0])


_auth_cache: dict[tuple, tuple[dict, float]] = {}


async def _cached(key: tuple, login) -> dict:
    hit = _auth_cache.get(key)
    if hit and hit[1] > monotonic():
        return hit[0]
    headers, ttl = await login()
    _auth_cache[key] = (headers, monotonic() + max(ttl - 30, 0))
    return headers


def _uses_service_account(service: str, settings: Settings) -> bool:
    return settings.service_account_configured and service in settings.upstream_auth_service_list


async def _auth_headers(
    client: httpx.AsyncClient, service: str, base: str, settings: Settings, viewer_token: str = ""
) -> dict:
    use_service_account = _uses_service_account(service, settings)

    # No service account for this upstream: forward the signed-in user's own token, so the service,
    # not this app, decides what they may see.
    if not use_service_account and viewer_token and service in settings.upstream_viewer_token_service_list:
        return {"Authorization": f"Bearer {viewer_token}"}

    if service == "messaging" and settings.upstream_messaging_token:
        return {"Authorization": f"Bearer {settings.upstream_messaging_token}"}

    if service == "sandbox" and settings.upstream_sandbox_username:
        async def login():
            res = await client.post(
                f"{base}/admin/auth/login",
                json={"username": settings.upstream_sandbox_username, "password": settings.upstream_sandbox_password},
            )
            res.raise_for_status()
            token = res.json()["data"]["access_token"]
            return {"x-access-token": token, "x-auth-key": res.headers.get("x-auth-key", "")}, 600

        return await _cached((base, settings.upstream_sandbox_username), login)

    if use_service_account:
        async def token():
            res = await client.post(
                settings.oidc_token_url,
                data={
                    "grant_type": "client_credentials",
                    "client_id": settings.oidc_client_id,
                    "client_secret": settings.oidc_client_secret,
                },
            )
            res.raise_for_status()
            body = res.json()
            return {"Authorization": f"Bearer {body['access_token']}"}, body.get("expires_in", 300)

        return await _cached((settings.oidc_token_url, settings.oidc_client_id), token)

    return {}


def unwrap_chart_payload(payload: Any) -> Any:
    """`{status, data: [...]}` -> rows; a gateway map holding one chart -> that chart's data."""
    if not isinstance(payload, dict) or "data" not in payload:
        return [] if payload is None else payload
    data = payload["data"]
    if isinstance(data, dict) and len(data) == 1:
        only = next(iter(data.values()))
        if isinstance(only, dict) and ("data" in only or "chartName" in only):
            return only.get("data", only)
    return data


async def fetch_chart(
    *,
    service: str,
    chart_key: str,
    endpoint: str | None = None,
    params: dict | None = None,
    settings: Settings | None = None,
    token: str = "",
) -> tuple[Any, dict]:
    """Returns (data, meta); meta carries upstream_ok, url and error. `token` is the viewer's IAM token."""
    settings = settings or get_settings()
    base = _base_for(service, settings)
    meta: dict[str, Any] = {"service": service, "chart_key": chart_key, "upstream_ok": False}

    if not base:
        meta["error"] = (
            f"Upstream '{service}' is not configured. "
            f"Set UPSTREAM_{service.upper()}_BASE_URL in the environment."
        )
        return [], meta

    name, fixed = split_key(chart_key)
    params = {**(params or {}), **fixed}
    path = endpoint or chart_path(service, chart_key)
    url = path if path.startswith("http") else f"{base}/{path.lstrip('/')}"
    meta["url"] = url
    try:
        async with httpx.AsyncClient(timeout=settings.upstream_timeout_seconds) as client:
            headers = await _auth_headers(client, service, base, settings, token)
            if name in POST_CHARTS:
                res = await client.post(url, json=params, headers=headers)
            else:
                res = await client.get(url, params=params, headers=headers)
        if res.status_code >= 400:
            forwarded = token and not _uses_service_account(service, settings) and service in settings.upstream_viewer_token_service_list
            denied = forwarded and res.status_code in (401, 403)
            meta["error"] = (
                f"You do not have access to the {service} service."
                if denied
                else f"HTTP {res.status_code}: {res.text[:300]}"
            )
            meta["status_code"] = res.status_code
            return [], meta
        meta["upstream_ok"] = True
        payload = res.json()
        upstream_meta = payload.get("meta") if isinstance(payload, dict) else None
        asked = (params or {}).get("calendar")
        honoured = asked and isinstance(upstream_meta, dict) and upstream_meta.get("calendar") == asked
        meta["calendar"] = asked if honoured else DATE_CALENDARS.get(service, "gregorian")
        return unwrap_chart_payload(payload), meta
    except Exception as exc:  # noqa: BLE001 - shown on the report page rather than failing the request
        meta["error"] = str(exc)
        return [], meta


async def fetch_report_charts(
    *,
    service: str,
    chart_keys: list[str],
    endpoint: str | None = None,
    params: dict | None = None,
    token: str = "",
) -> tuple[dict[str, Any], dict]:
    """Fetch each chart key into {key: data}; `endpoint`, when set, replaces the first key's URL."""
    out: dict[str, Any] = {}
    errors: list[str] = []
    urls: list[str] = []
    calendars: set = set()
    for i, key in enumerate(chart_keys):
        data, meta = await fetch_chart(
            service=service, chart_key=key, endpoint=endpoint if i == 0 else None, params=params, token=token
        )
        out[key] = data
        calendars.add(meta.get("calendar"))
        if meta.get("url"):
            urls.append(meta["url"])
        if not meta["upstream_ok"]:
            errors.append(f"{key}: {meta['error']}")
    calendar = next(iter(calendars - {None}), DATE_CALENDARS.get(service, "gregorian"))
    return out, {"upstream_ok": bool(chart_keys) and not errors, "errors": errors, "urls": urls, "calendar": calendar}
