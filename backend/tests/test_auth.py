"""Sign-in through oan_auth_service and per-user preferences."""

import base64
import json
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.services import auth

AUTH = "https://auth.test"


def jwt(exp_offset=600):
    def part(d):
        return base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")

    return f"{part({'alg': 'RS256'})}.{part({'sub': 'u1', 'exp': time.time() + exp_offset})}.sig"


GOOD = jwt()
FRESH = jwt(1200)


class FakeAuthService:
    def __init__(self, roles=("Report Viewer",), me_status=200):
        self.calls = []
        self.roles = list(roles)
        self.me_status = me_status

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.calls.append((request.method, path, dict(request.headers)))
        if path.endswith("/iam/providers"):
            return httpx.Response(200, json={"data": {"providers": [
                {"key": "local", "label": "Sign in"},
                {"key": "staff", "label": "Sign in with Staff SSO", "icon_url": ""},
            ]}})
        if path.endswith("/iam/login"):
            body = json.loads(request.content)
            if body["key"] != "staff":
                return httpx.Response(400, json={"message": "unknown key"})
            return httpx.Response(200, json={"data": {
                "redirect_url": "https://kc.test/realms/staff/auth?x=1", "iam": "staff", "cookie_prefix": "",
            }})
        if path.endswith("/me"):
            token = request.headers.get("authorization", "").removeprefix("Bearer ")
            if self.me_status != 200 or token not in (GOOD, FRESH):
                return httpx.Response(self.me_status if self.me_status != 200 else 401)
            return httpx.Response(200, json={"data": {
                "user": "USR-1", "full_name": "Abebe Bikila", "login_email": "a@example.org",
                "mobile_no": "+251911223344", "roles": self.roles,
            }})
        if path.endswith("/refresh"):
            return httpx.Response(200, json={"data": {"refreshed": True}},
                                  headers={"set-cookie": f"X-Access-Token={FRESH}; Domain=.test; Path=/; HttpOnly; Secure"})
        if path.endswith("/logout"):
            return httpx.Response(200, json={"data": {"logged_out": True, "provider_logout": True}},
                                  headers={"set-cookie": "X-Access-Token=; Domain=.test; Path=/; Max-Age=0"})
        return httpx.Response(404)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/t.db")
    monkeypatch.setenv("SEED_ON_STARTUP", "false")
    monkeypatch.setenv("AUTH_API_BASE_URL", AUTH)
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://reports.test")
    monkeypatch.setenv("AUTH_COOKIE_SECURE", "false")
    get_settings.cache_clear()
    import importlib

    import app.core.db as db
    import app.main as main

    import app.models.entities as entities
    import app.services.reports as reports

    importlib.reload(db)
    importlib.reload(entities)
    importlib.reload(reports)
    import app.api.auth_routes as ar
    import app.api.routes as r

    importlib.reload(r)
    importlib.reload(ar)
    importlib.reload(main)
    fake = FakeAuthService()
    monkeypatch.setattr(auth, "transport", httpx.MockTransport(fake))
    with TestClient(main.app, base_url="https://reports.test") as c:
        c.fake = fake
        yield c
    get_settings.cache_clear()


def login_option(key="staff", prefix=""):
    return auth.LoginOption(key, prefix).encode()


def test_session_without_cookies_is_anonymous(client):
    assert client.get("/api/auth/session").json() == {"enabled": True, "user": None, "hidden": ["custom", "schedule"]}


def test_providers_hide_local_login(client):
    assert [p["key"] for p in client.get("/api/auth/providers").json()] == ["staff"]


def test_login_start_redirects_and_remembers_option(client):
    res = client.get("/api/auth/iam/login", params={"key": "staff", "returnUrl": "/settings"}, follow_redirects=False)
    assert res.status_code == 303
    assert res.headers["location"].startswith("https://kc.test/")
    assert auth.LoginOption.decode(res.cookies.get("login_option")).key == "staff"


def test_login_start_sends_absolute_landing_url(client, monkeypatch):
    seen = {}
    real = auth.start_login

    async def spy(key, return_url, settings=None):
        seen["url"] = return_url
        return await real(key, return_url, settings)

    monkeypatch.setattr(auth, "start_login", spy)
    client.get("/api/auth/iam/login", params={"key": "staff", "returnUrl": "//evil.test"}, follow_redirects=False)
    assert seen["url"] == "https://reports.test/api/auth/iam/complete?returnUrl=/"


def test_unknown_option_goes_back_to_signin(client):
    res = client.get("/api/auth/iam/login", params={"key": "nope"}, follow_redirects=False)
    assert res.status_code == 303 and res.headers["location"].startswith("/signin?error=not_available")


def test_complete_lands_on_return_path(client):
    client.cookies.set("login_option", login_option())
    client.cookies.set("X-Access-Token", GOOD)
    res = client.get("/api/auth/iam/complete", params={"returnUrl": "/settings"})
    assert res.status_code == 200 and 'url=/settings"' in res.text


def test_complete_reports_oversized_token(client):
    client.cookies.set("login_option", login_option())
    client.cookies.set("X-ID-Token", "id")
    res = client.get("/api/auth/iam/complete", follow_redirects=False)
    assert "error=token_too_large" in res.headers["location"]


def test_session_returns_public_user_only(client):
    client.cookies.set("login_option", login_option())
    client.cookies.set("X-Access-Token", GOOD)
    user = client.get("/api/auth/session").json()["user"]
    assert user == {"id": "USR-1", "name": "Abebe Bikila", "email": "a@example.org", "roles": ["Report Viewer"]}


def test_expired_token_is_refreshed_and_cookie_relayed(client):
    client.cookies.set("login_option", login_option())
    client.cookies.set("X-Access-Token", jwt(-60))
    res = client.get("/api/auth/session")
    assert res.json()["user"]["id"] == "USR-1"
    assert "Domain=.test" in res.headers["set-cookie"]


def test_role_filter(client, monkeypatch):
    monkeypatch.setenv("AUTH_ALLOWED_ROLES", "Director")
    get_settings.cache_clear()
    client.cookies.set("login_option", login_option())
    client.cookies.set("X-Access-Token", GOOD)
    assert client.get("/api/auth/session").json() == {"enabled": True, "user": None, "error": "no_access", "hidden": ["custom", "schedule"]}
    assert client.get("/api/me/preferences").status_code == 403


def test_preferences_round_trip_per_user(client):
    assert client.get("/api/me/preferences").status_code == 401
    client.cookies.set("login_option", login_option())
    client.cookies.set("X-Access-Token", GOOD)
    prefs = {"theme": "ati", "language": "en", "calendar": "ethiopian"}
    assert client.get("/api/me/preferences").json() == prefs
    h = {"origin": "https://reports.test"}
    for change in ({"theme": "blue-nile"}, {"language": "am"}, {"calendar": "gregorian"}):
        prefs |= change
        assert client.put("/api/me/preferences", json=change, headers=h).json() == prefs
    assert client.get("/api/me/preferences").json() == prefs


def test_preferences_validation_and_csrf(client):
    client.cookies.set("login_option", login_option())
    client.cookies.set("X-Access-Token", GOOD)
    h = {"origin": "https://reports.test"}
    assert client.put("/api/me/preferences", json={"theme": "neon"}, headers=h).status_code == 400
    assert client.put("/api/me/preferences", json={"language": "om"}, headers=h).status_code == 400
    assert client.put("/api/me/preferences", json={"calendar": "julian"}, headers=h).status_code == 400
    assert client.put("/api/me/preferences", json={"theme": "ati"}, headers={"origin": "https://evil.test"}).status_code == 403


def test_logout_clears_option_and_relays_iam_cookies(client):
    client.cookies.set("login_option", login_option())
    client.cookies.set("X-Access-Token", GOOD)
    res = client.post("/api/auth/logout", headers={"origin": "https://reports.test"})
    assert res.json() == {"logged_out": True}
    cookies = res.headers.get_list("set-cookie")
    assert any(c.startswith("login_option=") for c in cookies)
    assert any("Domain=.test" in c for c in cookies)


def test_auth_service_down_is_503_not_logout(client, monkeypatch):
    def down(request):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(auth, "transport", httpx.MockTransport(down))
    client.cookies.set("login_option", login_option())
    client.cookies.set("X-Access-Token", GOOD)
    res = client.get("/api/auth/session")
    assert res.status_code == 503 and "login_option=" not in res.headers.get("set-cookie", "")


def test_safe_return_path():
    assert auth.safe_return_path("/reports/x?a=1") == "/reports/x?a=1"
    for bad in ("https://evil.test", "//evil.test", "/\\evil", "evil", ""):
        assert auth.safe_return_path(bad) == "/"


def test_report_api_needs_sign_in_when_enabled(client):
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/categories").status_code == 401
    client.cookies.set("login_option", login_option())
    client.cookies.set("X-Access-Token", GOOD)
    assert client.get("/api/categories").status_code == 200


def test_report_api_refuses_users_without_access(client, monkeypatch):
    monkeypatch.setenv("AUTH_ALLOWED_ROLES", "Report Admin")
    get_settings.cache_clear()
    client.cookies.set("login_option", login_option())
    client.cookies.set("X-Access-Token", GOOD)
    assert client.get("/api/categories").status_code == 403


def test_hidden_sections(client, monkeypatch):
    monkeypatch.setenv("HIDDEN_SECTIONS", "custom, schedule")
    get_settings.cache_clear()
    assert client.get("/api/auth/session").json()["hidden"] == ["custom", "schedule"]
