"""Sign-in routes and per-user preferences.

With AUTH_API_BASE_URL unset, sign-in is off: /auth/session reports `enabled: false` and the SPA
keeps preferences in the browser, as before.
"""

from __future__ import annotations

import html
from http.cookies import SimpleCookie
from typing import Any
from urllib.parse import quote, urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.services.upstream import CALENDARS
from app.core.db import get_db
from app.models.entities import UserPreference
from app.services import auth

router = APIRouter()

THEMES = ("ati", "harvest-light", "blue-nile")
LANGUAGES = ("en", "am")
DEFAULT_PREFERENCES = {"theme": "ati", "language": "en", "calendar": "ethiopian"}

SIGNIN_PATH = "/signin"


# ------------------------------------------------------------------ helpers


def _public_origin(request: Request) -> str:
    settings = get_settings()
    if settings.public_base_url:
        return settings.public_base_url.rstrip("/")
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
    return f"{proto.split(',')[0].strip()}://{host.split(',')[0].strip()}"


def _same_origin(request: Request) -> bool:
    site = request.headers.get("sec-fetch-site")
    if site:
        return site in ("same-origin", "none")
    origin = request.headers.get("origin")
    if not origin:
        return False
    return urlsplit(origin).netloc == urlsplit(_public_origin(request)).netloc


def _set_login_option(response: Response, option: auth.LoginOption) -> None:
    response.set_cookie(
        auth.LOGIN_OPTION_COOKIE,
        option.encode(),
        httponly=True,
        secure=get_settings().auth_cookie_secure,
        samesite="lax",
        path="/",
    )


def _clear_login_option(response: Response) -> None:
    response.delete_cookie(auth.LOGIN_OPTION_COOKIE, path="/")


def _relay_set_cookies(upstream, response: Response) -> dict[str, str]:
    """Copies every Set-Cookie unchanged (they carry IAM's cookie domain) and returns their values."""
    values: dict[str, str] = {}
    for header in upstream.headers.get_list("set-cookie"):
        response.headers.append("set-cookie", header)
        jar = SimpleCookie()
        try:
            jar.load(header)
        except Exception:  # noqa: BLE001 - an unparsable cookie is still relayed
            continue
        for name, morsel in jar.items():
            values[name] = morsel.value
    return values


def _signin_redirect(reason: str, return_path: str = "/") -> RedirectResponse:
    target = f"{SIGNIN_PATH}?error={quote(reason)}&returnUrl={quote(return_path)}"
    return RedirectResponse(target, status_code=303)


async def current_user(request: Request, response: Response) -> dict[str, Any] | None:
    """The signed-in user from oan_auth_service /me, refreshing an expired token once. None = no session."""
    cookies = dict(request.cookies)
    option = auth.LoginOption.decode(cookies.get(auth.LOGIN_OPTION_COOKIE)) or auth.LoginOption("", "")
    token = auth.access_token(cookies, option)
    if not token:
        return None

    async def refreshed() -> str:
        try:
            res = await auth.refresh(token, auth.iam_cookies(cookies, option))
        except auth.AuthRejected:
            _clear_login_option(response)
            return ""
        values = _relay_set_cookies(res, response)
        return values.get(f"{option.cookie_prefix}X-Access-Token", token)

    if auth.token_expired(token):
        new = await refreshed()
        if not new:
            return None
        token = new
    try:
        user = await auth.fetch_me(token)
        request.state.viewer_token = token
        return user
    except auth.AuthRejected as exc:
        if exc.status_code != 401:
            return None
    new = await refreshed()
    if not new or new == token:
        return None
    try:
        user = await auth.fetch_me(new)
        request.state.viewer_token = new
        return user
    except auth.AuthRejected:
        return None


async def require_user(request: Request, response: Response) -> dict[str, Any]:
    if not auth.enabled():
        raise HTTPException(404, "Sign-in is not enabled.")
    try:
        user = await current_user(request, response)
    except auth.AuthUnavailable as exc:
        raise HTTPException(503, "Sign-in service is unavailable.") from exc
    if not user:
        raise HTTPException(401, "Not signed in.")
    if not auth.has_access(user):
        raise HTTPException(403, "No access to the Report Center.")
    return user


def viewer_token(request: Request) -> str:
    """The signed-in user's IAM access token, for upstream calls; blank when sign-in is off."""
    return getattr(request.state, "viewer_token", "")


async def signed_in_if_enabled(request: Request, response: Response) -> None:
    """Report API guard: with sign-in on, every call needs a signed-in user with access (not /health)."""
    if not auth.enabled() or request.url.path.endswith("/health"):
        return
    await require_user(request, response)


# ------------------------------------------------------------------- routes


@router.get("/auth/session")
async def session(request: Request, response: Response):
    return {**await _session(request, response), "hidden": get_settings().hidden_section_list}


async def _session(request: Request, response: Response):
    if not auth.enabled():
        return {"enabled": False, "user": None}
    try:
        user = await current_user(request, response)
    except auth.AuthUnavailable as exc:
        raise HTTPException(503, "Sign-in service is unavailable.") from exc
    if user and not auth.has_access(user):
        return {"enabled": True, "user": None, "error": "no_access"}
    return {"enabled": True, "user": auth.public_user(user) if user else None}


@router.get("/auth/providers")
async def providers():
    if not auth.enabled():
        return []
    try:
        return await auth.list_providers()
    except auth.AuthUnavailable as exc:
        raise HTTPException(503, "Sign-in service is unavailable.") from exc
    except auth.AuthRejected as exc:
        raise HTTPException(502, "Could not load sign-in options.") from exc


@router.get("/auth/iam/login")
async def iam_login(request: Request, key: str, returnUrl: str = "/"):  # noqa: N803 - query name
    if not auth.enabled():
        raise HTTPException(404, "Sign-in is not enabled.")
    path = auth.safe_return_path(returnUrl)
    landing = f"{_public_origin(request)}{get_settings().api_prefix}/auth/iam/complete?returnUrl={quote(path)}"
    try:
        redirect_url, option = await auth.start_login(key, landing)
    except auth.AuthUnavailable:
        return _signin_redirect("unavailable", path)
    except auth.AuthRejected as exc:
        return _signin_redirect("not_available" if exc.status_code == 400 else "failed", path)
    res = RedirectResponse(redirect_url, status_code=303)
    _set_login_option(res, option)
    return res


@router.get("/auth/iam/complete")
async def iam_complete(request: Request, returnUrl: str = "/"):  # noqa: N803 - query name
    path = auth.safe_return_path(returnUrl)
    cookies = dict(request.cookies)
    option = auth.LoginOption.decode(cookies.get(auth.LOGIN_OPTION_COOKIE))
    if not auth.enabled() or not option:
        return _signin_redirect("failed", path)
    if auth.token_dropped(cookies, option):
        return _signin_redirect("token_too_large", path)
    token = auth.access_token(cookies, option)
    if not token:
        return _signin_redirect("failed", path)
    try:
        user = await auth.fetch_me(token)
    except auth.AuthUnavailable:
        return _signin_redirect("unavailable", path)
    except auth.AuthRejected:
        return _signin_redirect("no_access", path)
    if not auth.has_access(user):
        # Not logged out of IAM: the session is still valid for other apps.
        return _signin_redirect("no_access", path)
    href = html.escape(path, quote=True)
    # A page that navigates on, not a 30x: the chain started at the identity provider (cross-site).
    return HTMLResponse(
        f'<!doctype html><html><head><meta charset="utf-8"><meta http-equiv="refresh" content="0;url={href}">'
        f'<title>Signing in</title></head><body><a href="{href}">Continue</a></body></html>',
        headers={"Cache-Control": "no-store", "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'"},
    )


@router.post("/auth/logout")
async def logout(request: Request, response: Response):
    if not _same_origin(request):
        raise HTTPException(403, "Cross-site request refused.")
    cookies = dict(request.cookies)
    option = auth.LoginOption.decode(cookies.get(auth.LOGIN_OPTION_COOKIE)) or auth.LoginOption("", "")
    token = auth.access_token(cookies, option)
    _clear_login_option(response)
    result: dict[str, Any] = {"logged_out": True}
    if auth.enabled() and token:
        try:
            res = await auth.logout(token, auth.iam_cookies(cookies, option))
            _relay_set_cookies(res, response)
            data = auth.response_data(res)
            if data.get("logout_url") and auth.safe_redirect(str(data["logout_url"])):
                result["logout_url"] = data["logout_url"]
        except (auth.AuthUnavailable, auth.AuthRejected):
            pass  # best effort: local cookie is cleared either way
    return result


class PreferencesIn(BaseModel):
    theme: str | None = None
    language: str | None = None
    calendar: str | None = None


def _prefs(row: UserPreference | None) -> dict[str, str]:
    if not row:
        return dict(DEFAULT_PREFERENCES)
    return {"theme": row.theme, "language": row.language, "calendar": row.calendar}


@router.get("/me/preferences")
async def get_preferences(user: dict = Depends(require_user), db: Session = Depends(get_db)):
    return _prefs(db.get(UserPreference, user.get("user")))


@router.put("/me/preferences")
async def put_preferences(
    payload: PreferencesIn,
    request: Request,
    user: dict = Depends(require_user),
    db: Session = Depends(get_db),
):
    if not _same_origin(request):
        raise HTTPException(403, "Cross-site request refused.")
    if payload.theme is not None and payload.theme not in THEMES:
        raise HTTPException(400, f"theme must be one of {', '.join(THEMES)}")
    if payload.language is not None and payload.language not in LANGUAGES:
        raise HTTPException(400, f"language must be one of {', '.join(LANGUAGES)}")
    if payload.calendar is not None and payload.calendar not in CALENDARS:
        raise HTTPException(400, f"calendar must be one of {', '.join(CALENDARS)}")
    user_id = user.get("user")
    if not user_id:
        raise HTTPException(401, "Not signed in.")
    row = db.get(UserPreference, user_id)
    if not row:
        row = UserPreference(user_id=user_id, **DEFAULT_PREFERENCES)
        db.add(row)
    if payload.theme is not None:
        row.theme = payload.theme
    if payload.language is not None:
        row.language = payload.language
    if payload.calendar is not None:
        row.calendar = payload.calendar
    db.commit()
    db.refresh(row)
    return _prefs(row)
