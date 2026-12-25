"""User sign-in through the staff IAM, the same login the OAN dashboards use.

- The staff IAM starts the login (`/auth/start_authentication_transaction`) and keeps the session in
  its own HttpOnly cookies on the shared parent domain: `X-Access-Token`, `X-ID-Token`,
  `X-Session-Id`, `X-CSRF-Token`. Tokens never reach page JavaScript.
- A session is valid when the IAM accepts it at `/auth/get_user_profile`.
- Roles come from the access token, trusted only after its RS256 signature, issuer and expiry check
  out against the realm's published keys (`/protocol/openid-connect/certs`).
- Role entries are "role" for a realm role and "client:role" for a client role.
"""

from __future__ import annotations

import base64
import json
import time
from typing import Any
from urllib.parse import urlsplit

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicNumbers

from app.core.config import Settings, get_settings

IAM_COOKIES = ("X-Access-Token", "X-ID-Token", "X-Session-Id", "X-CSRF-Token")
KEYS_TTL_SECONDS = 600
PROFILE_TTL_SECONDS = 30


class AuthUnavailable(Exception):
    """The IAM or Keycloak could not be reached (5xx / timeout). Never ends the session."""


class AuthRejected(Exception):
    def __init__(self, status_code: int, reason: str = ""):
        super().__init__(reason or f"HTTP {status_code}")
        self.status_code = status_code


def enabled(settings: Settings | None = None) -> bool:
    return bool((settings or get_settings()).iam_url)


def _iam(settings: Settings) -> str:
    return settings.iam_url.rstrip("/")


# Tests swap this for an httpx.MockTransport.
transport: httpx.AsyncBaseTransport | None = None


async def _request(method: str, url: str, settings: Settings, **kwargs) -> httpx.Response:
    try:
        async with httpx.AsyncClient(timeout=settings.auth_timeout_seconds, transport=transport) as client:
            return await client.request(method, url, **kwargs)
    except httpx.HTTPError as exc:
        raise AuthUnavailable(str(exc)) from exc


def _check(res: httpx.Response) -> None:
    if res.status_code >= 500:
        raise AuthUnavailable(f"HTTP {res.status_code}")
    if res.status_code >= 400:
        raise AuthRejected(res.status_code)


def iam_cookies(cookies: dict[str, str]) -> dict[str, str]:
    """Only the IAM cookies; never the browser's other cookies."""
    return {n: cookies[n] for n in IAM_COOKIES if n in cookies}


def _cookie_header(cookies: dict[str, str]) -> str:
    return "; ".join(f"{k}={v}" for k, v in iam_cookies(cookies).items())


def access_token(cookies: dict[str, str]) -> str:
    return cookies.get("X-Access-Token", "")


def token_dropped(cookies: dict[str, str]) -> bool:
    """ID token present without an access token: the browser dropped an oversized (>4 KB) access token."""
    return not access_token(cookies) and bool(cookies.get("X-ID-Token"))


async def list_providers(settings: Settings | None = None) -> list[dict[str, Any]]:
    """The one staff sign-in option; the IAM has no list of options to ask."""
    settings = settings or get_settings()
    if not settings.iam_provider_id:
        return []
    return [{"key": settings.iam_provider_id, "name": "staff account"}]


async def start_login(return_url: str, settings: Settings | None = None) -> str:
    settings = settings or get_settings()
    res = await _request(
        "POST",
        f"{_iam(settings)}/auth/start_authentication_transaction",
        settings,
        params={"id": settings.iam_provider_id, "redirect_uri": return_url},
        headers={"Accept": "application/json"},
    )
    _check(res)
    try:
        url = str(res.json().get("redirectUrl") or "")
    except (ValueError, AttributeError):
        url = ""
    # Only the identity provider; never whatever the IAM answered.
    if not safe_redirect(url) or (settings.iam_keycloak_origin and _origin(url) != settings.iam_keycloak_origin):
        raise AuthUnavailable("unsafe redirectUrl")
    return url


def _origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


# ---------------------------------------------------------------- tokens

_keys: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_profiles: dict[str, tuple[float, dict[str, Any]]] = {}


def realm_url(settings: Settings) -> str:
    """The realm whose keys sign the access tokens: IAM_REALM_URL, else the service account's realm."""
    if settings.iam_realm_url:
        return settings.iam_realm_url.rstrip("/")
    return settings.oidc_token_url.rstrip("/").removesuffix("/protocol/openid-connect/token")


async def _realm_keys(realm: str, settings: Settings) -> list[dict[str, Any]]:
    cached = _keys.get(realm)
    if cached and cached[0] > time.time():
        return cached[1]
    res = await _request("GET", f"{realm}/protocol/openid-connect/certs", settings)
    _check(res)
    keys = res.json().get("keys") or []
    _keys[realm] = (time.time() + KEYS_TTL_SECONDS, keys)
    return keys


def _b64(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


async def verified_claims(token: str, settings: Settings | None = None) -> dict[str, Any] | None:
    """The token's claims once signature, issuer and expiry check out; otherwise None."""
    settings = settings or get_settings()
    realm = realm_url(settings)
    try:
        head, payload, signature = token.split(".")
    except ValueError:
        return None
    if not realm:
        return None
    try:
        header = json.loads(_b64(head))
        if header.get("alg") != "RS256":
            return None
        key = next((k for k in await _realm_keys(realm, settings) if k.get("kid") == header.get("kid")), None)
        if not key:
            return None
        public = RSAPublicNumbers(int.from_bytes(_b64(key["e"]), "big"), int.from_bytes(_b64(key["n"]), "big")).public_key()
        public.verify(_b64(signature), f"{head}.{payload}".encode(), padding.PKCS1v15(), hashes.SHA256())
        claims = json.loads(_b64(payload))
    except (InvalidSignature, KeyError, ValueError, TypeError):
        return None
    if claims.get("iss") != realm or float(claims.get("exp") or 0) <= time.time():
        return None
    return claims


async def fetch_me(token: str, cookies: dict[str, str], settings: Settings | None = None) -> dict[str, Any]:
    """The signed-in user: the IAM must accept the session, and the verified token supplies the roles."""
    settings = settings or get_settings()
    cached = _profiles.get(token)
    if not cached or cached[0] <= time.time():
        res = await _request(
            "GET",
            f"{_iam(settings)}/auth/get_user_profile",
            settings,
            headers={"Authorization": f"Bearer {token}", "Cookie": _cookie_header(cookies), "Accept": "application/json"},
        )
        _check(res)
        if len(_profiles) >= 500:
            _profiles.clear()
        _profiles[token] = cached = (time.time() + PROFILE_TTL_SECONDS, res.json() if res.content else {})
    claims = await verified_claims(token, settings)
    if claims is None:
        raise AuthRejected(401, "token not verified")
    realm_roles = (claims.get("realm_access") or {}).get("roles") or []
    client_roles = [
        f"{client}:{role}"
        for client, entry in (claims.get("resource_access") or {}).items()
        for role in (entry or {}).get("roles") or []
    ]
    profile = cached[1] if isinstance(cached[1], dict) else {}
    return {
        "user": claims.get("sub") or profile.get("sub") or "",
        "full_name": claims.get("name") or profile.get("name") or "",
        "login_email": claims.get("email") or profile.get("email") or "",
        "roles": [*realm_roles, *client_roles],
    }


async def logout(cookies: dict[str, str], settings: Settings | None = None) -> httpx.Response:
    """Returns the raw response so the caller can relay every Set-Cookie and the end-session redirect."""
    settings = settings or get_settings()
    headers = {"Cookie": _cookie_header(cookies), "Accept": "application/json"}
    if cookies.get("X-CSRF-Token"):
        headers["X-CSRF-Token"] = cookies["X-CSRF-Token"]
    url = f"{_iam(settings)}/auth/logout"
    res = await _request("GET", url, settings, headers=headers, follow_redirects=False)
    if res.status_code == 405:
        res = await _request("POST", url, settings, headers=headers, follow_redirects=False)
    if res.status_code >= 500:
        raise AuthUnavailable(f"HTTP {res.status_code}")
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
    """The subset of the user the SPA needs."""
    return {
        "id": user.get("user") or "",
        "name": user.get("full_name") or user.get("login_email") or "",
        "email": user.get("login_email") or "",
        "roles": list(user.get("roles") or []),
    }
