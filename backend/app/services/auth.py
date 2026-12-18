"""User sign-in through oan_auth_service IAM login options.

Follows oan_auth_service docs/IAM_LOGIN_UI_INTEGRATION_PLAN.md:

- oan_auth_service lists the login options and starts a login; IAM keeps the session in its own
  HttpOnly cookies on the shared parent domain: `<prefix>X-Access-Token`, `<prefix>X-ID-Token`,
  `<prefix>X-Session-Id`.
- This API remembers which option the session came through in its own `login_option` cookie
  and sends the access token to oan_auth_service as `Authorization: Bearer`. Tokens never reach
  page JavaScript.
- Access is decided by `/api/v1/auth/me`, never by roles decoded from the token.
"""

from __future__ import annotations

import base64
import json
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.core.config import Settings, get_settings

LOGIN_OPTION_COOKIE = "login_option"
IAM_COOKIES = ("X-Access-Token", "X-ID-Token", "X-Session-Id")


class AuthUnavailable(Exception):
    """oan_auth_service or IAM could not be reached (5xx / timeout). Never ends the session."""


class AuthRejected(Exception):
    def __init__(self, status_code: int, reason: str = ""):
        super().__init__(reason or f"HTTP {status_code}")
        self.status_code = status_code


@dataclass
class LoginOption:
    key: str
    cookie_prefix: str

    def encode(self) -> str:
        raw = json.dumps({"key": self.key, "cookie_prefix": self.cookie_prefix}, separators=(",", ":"))
        return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")

    @classmethod
    def decode(cls, value: str | None) -> LoginOption | None:
        if not value:
            return None
        try:
            raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
            data = json.loads(raw)
            return cls(key=str(data.get("key") or ""), cookie_prefix=str(data.get("cookie_prefix") or ""))
        except (ValueError, TypeError):
            return None


def enabled(settings: Settings | None = None) -> bool:
    return bool((settings or get_settings()).auth_api_base_url)


def _url(path: str, settings: Settings) -> str:
    return f"{settings.auth_api_base_url.rstrip('/')}/api/v1/auth{path}"


def response_data(res: httpx.Response) -> dict[str, Any]:
    try:
        body = res.json()
    except ValueError:
        return {}
    if isinstance(body, dict) and isinstance(body.get("data"), dict):
        return body["data"]
    return body if isinstance(body, dict) else {}


def _check(res: httpx.Response) -> None:
    if res.status_code >= 500:
        raise AuthUnavailable(f"HTTP {res.status_code}")
    if res.status_code >= 400:
        raise AuthRejected(res.status_code)


# Tests swap this for an httpx.MockTransport.
transport: httpx.AsyncBaseTransport | None = None


async def _request(method: str, path: str, settings: Settings, *, cookies=None, **kwargs) -> httpx.Response:
    if cookies:
        headers = dict(kwargs.pop("headers", None) or {})
        headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in cookies.items())
        kwargs["headers"] = headers
    try:
        async with httpx.AsyncClient(timeout=settings.auth_timeout_seconds, transport=transport) as client:
            return await client.request(method, _url(path, settings), **kwargs)
    except httpx.HTTPError as exc:
        raise AuthUnavailable(str(exc)) from exc


def iam_cookies(cookies: dict[str, str], option: LoginOption) -> dict[str, str]:
    """Only the IAM cookies of the active option; never the browser's other cookies."""
    names = [f"{option.cookie_prefix}{n}" for n in IAM_COOKIES]
    return {n: cookies[n] for n in names if n in cookies}


def access_token(cookies: dict[str, str], option: LoginOption) -> str:
    return cookies.get(f"{option.cookie_prefix}X-Access-Token", "")


def token_dropped(cookies: dict[str, str], option: LoginOption) -> bool:
    """ID token present without an access token: the browser dropped an oversized (>4 KB) access token."""
    return not access_token(cookies, option) and bool(cookies.get(f"{option.cookie_prefix}X-ID-Token"))


def token_expired(token: str, *, leeway: int = 10) -> bool:
    """Reads `exp` only. The token is verified by oan_auth_service on every /me call."""
    try:
        payload = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        return float(claims.get("exp", 0)) <= time.time() + leeway
    except (IndexError, ValueError, TypeError):
        return True


async def list_providers(settings: Settings | None = None) -> list[dict[str, Any]]:
    settings = settings or get_settings()
    res = await _request("GET", "/iam/providers", settings)
    _check(res)
    providers = response_data(res).get("providers") or []
    # The Report Center has no username/password form: offer IAM options only.
    return [p for p in providers if isinstance(p, dict) and p.get("key") and p.get("key") != "local"]


async def start_login(key: str, return_url: str, settings: Settings | None = None) -> tuple[str, LoginOption]:
    settings = settings or get_settings()
    res = await _request("POST", "/iam/login", settings, json={"key": key, "return_url": return_url})
    _check(res)
    data = response_data(res)
    redirect_url = str(data.get("redirect_url") or "")
    if not safe_redirect(redirect_url):
        raise AuthRejected(502, "unsafe redirect_url")
    return redirect_url, LoginOption(key=key, cookie_prefix=str(data.get("cookie_prefix") or ""))


async def fetch_me(token: str, settings: Settings | None = None) -> dict[str, Any]:
    settings = settings or get_settings()
    res = await _request("GET", "/me", settings, headers={"Authorization": f"Bearer {token}"})
    _check(res)
    return response_data(res)


async def refresh(token: str, cookies: dict[str, str], settings: Settings | None = None) -> httpx.Response:
    """Returns the raw response so the caller can relay every Set-Cookie unchanged."""
    settings = settings or get_settings()
    res = await _request("POST", "/refresh", settings, json={"access_token": token}, cookies=cookies)
    _check(res)
    return res


async def logout(token: str, cookies: dict[str, str], settings: Settings | None = None) -> httpx.Response:
    settings = settings or get_settings()
    res = await _request("POST", "/logout", settings, json={"access_token": token}, cookies=cookies)
    _check(res)
    return res


def safe_redirect(url: str) -> bool:
    parts = urlsplit(url)
    if parts.scheme == "https" and parts.netloc:
        return True
    return parts.scheme == "http" and parts.hostname in ("localhost", "127.0.0.1")


def safe_return_path(path: str | None, default: str = "/") -> str:
    """Same-origin path only: no scheme, no host, no `//`, no backslash."""
    if not path or not path.startswith("/") or path.startswith("//") or "\\" in path:
        return default
    parts = urlsplit(path)
    if parts.scheme or parts.netloc:
        return default
    return path


def has_access(user: dict[str, Any], settings: Settings | None = None) -> bool:
    allowed = (settings or get_settings()).auth_allowed_role_list
    if not allowed:
        return True
    return bool(set(user.get("roles") or []) & set(allowed))


def public_user(user: dict[str, Any]) -> dict[str, Any]:
    """The subset of /me the SPA needs (no profiles, no phone numbers)."""
    name = user.get("full_name") or " ".join(x for x in (user.get("first_name"), user.get("last_name")) if x)
    return {
        "id": user.get("user") or "",
        "name": name or user.get("login_email") or "",
        "email": user.get("login_email") or "",
        "roles": list(user.get("roles") or []),
    }
