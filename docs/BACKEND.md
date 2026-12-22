# Backend guide (dev team)

## What this is

PostgreSQL-backed FastAPI service for **OpenAgriNet Report Center**.

- **Out-of-the-box reports** — the 43 Figma Report Library reports are seeded as `is_system=true` rows (definitions + widget layouts + Postman chart keys). No fabricated KPI numbers are stored.
- **Live data** — chart payloads are fetched from upstream services configured via `UPSTREAM_*_BASE_URL` (contracts in `/postman`).
- **Dynamic reports** — `POST /api/reports` creates custom reports; `PATCH /api/reports/{id}` edits **system or custom** reports (widgets, field mapping, endpoints). `POST /api/reports/{id}/reset` restores a system report to its seed snapshot.

## Quick start (Docker)

```bash
cp .env.example .env
# set UPSTREAM_* when services are ready
docker compose up --build
```

API: http://localhost:8000/api/health  
OpenAPI: http://localhost:8000/docs

## Quick start (local Python + existing Postgres)

```bash
cp .env.example .env
# DATABASE_URL=postgresql+psycopg2://USER:PASS@HOST:5432/oan_reports
cd backend
pip install -r requirements.txt
set PYTHONPATH=.
uvicorn app.main:app --reload --port 8000
```

On first boot the API creates tables and seeds the Figma catalog.

## Key endpoints

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/health` | Liveness + which upstreams are configured |
| GET | `/api/categories` | Category list + report counts |
| GET | `/api/categories/{id}/summary` | Library KPI strip (from upstream KPI chart) |
| GET | `/api/reports` | Catalog (`?category=&q=`) |
| GET | `/api/reports/{id}` | One report definition |
| GET | `/api/reports/{id}/data` | Definition + widget specs built from upstream data |
| POST | `/api/reports` | Create custom report |
| PATCH | `/api/reports/{id}` | Edit system or custom report |
| DELETE | `/api/reports/{id}` | Delete custom / soft-hide system |
| POST | `/api/reports/{id}/reset` | Restore system report seed |
| GET/PUT | `/api/settings` | UI + map settings |
| GET/PUT | `/api/schedules` | Delivery schedules |
| GET | `/api/v1/charts/{key}?service=` | Direct upstream chart proxy |
| GET | `/api/auth/session` | `{enabled, user}` for the SPA (user is id, name, email, roles) |
| GET | `/api/auth/providers` | Sign-in options from oan_auth_service (`local` hidden) |
| GET | `/api/auth/iam/login?key=&returnUrl=` | Starts an IAM login, 303 to the identity provider |
| GET | `/api/auth/iam/complete?returnUrl=` | Landing page after IAM; checks `/me`, then continues to the app |
| POST | `/api/auth/logout` | Ends the session (relays IAM's cookie changes) |
| GET/PUT | `/api/me/preferences` | Signed-in user's theme (`ati`, `harvest-light`, `blue-nile`) and language (`en`, `am`) |

## Sign-in

Off by default. Set `AUTH_API_BASE_URL` (oan_auth_service, e.g. `https://auth.development.oanstaging.com`) to turn it on; then every report endpoint except `/api/health` needs a signed-in user, and the SPA sends people to `/signin`.

The flow follows oan_auth_service `docs/IAM_LOGIN_UI_INTEGRATION_PLAN.md`, the same way as oan_a2c_ui and oan_grievance_ui:

- The API never talks to Keycloak. oan_auth_service starts the login; IAM keeps the session in HttpOnly cookies (`<prefix>X-Access-Token`, `X-ID-Token`, `X-Session-Id`) on the shared parent domain.
- The API stores only which login option was used (`login_option` cookie) and sends the access token to `/api/v1/auth/me` as a Bearer token. Tokens never reach page JavaScript.
- Access is decided from `/me` roles: `AUTH_ALLOWED_ROLES` (comma-separated) or any role when empty.
- An expired access token is refreshed once through `/refresh`; IAM's `Set-Cookie` headers are relayed unchanged. A 5xx from oan_auth_service is a 503 and never signs the user out.

| Setting | Purpose |
|---------|---------|
| `AUTH_API_BASE_URL` | oan_auth_service base URL; empty = sign-in off |
| `AUTH_ALLOWED_ROLES` | Roles that may use the Report Center; empty = any signed-in user |
| `PUBLIC_BASE_URL` | Public origin of the Report Center (builds the IAM return address); must be in oan_auth_service's `return_origins` |
| `AUTH_COOKIE_SECURE` | `true` (default) outside local HTTP development |
| `AUTH_TIMEOUT_SECONDS` | Timeout for calls to oan_auth_service (default 10) |
| `UPSTREAM_VIEWER_TOKEN_SERVICES` | Upstreams that get the signed-in user's own access token when no service account covers them (default `a2c,farmer,livestock,crop,grievance,da,partner,consent`) |

Each upstream is logged in to one of two ways. If a service account is configured (`OIDC_TOKEN_URL`, `OIDC_CLIENT_ID` and `OIDC_CLIENT_SECRET` all set), the upstreams in `UPSTREAM_AUTH_SERVICES` get its client-credentials token, signed in or not. Otherwise, with sign-in on, a report call forwards the signed-in user's access token to the upstreams in `UPSTREAM_VIEWER_TOKEN_SERVICES` as `Authorization: Bearer`, so each service decides what that user may see; a 401 or 403 from one shows as "You do not have access to the <service> service." on that report. An upstream in neither list (A2C is left out of `UPSTREAM_AUTH_SERVICES`) only ever gets the viewer's token. With a service account, who may open the Report Center is set by `AUTH_ALLOWED_ROLES`.

The Report Center must be served on a sub-domain of the IAM cookie domain (e.g. `reports.development.oanstaging.com`), with the API on the same origin as the SPA (the default nginx `/api` proxy).

## Hiding sections

`HIDDEN_SECTIONS` (comma-separated `custom`, `schedule`; default `custom,schedule`) takes those sections out of a deployment: their sidebar entries and the Schedule / Customise / New Custom Report buttons go, their routes send people back to the library, and their API (`POST/PATCH/DELETE /api/reports…`, `/api/schedules`) answers 404. The list is served with `/api/auth/session`. Set it to blank to bring both sections back.

## Upstream wiring

Match Postman bases:

- `UPSTREAM_A2C_BASE_URL` → A2C Dashboard Service  
- `UPSTREAM_GRIEVANCE_BASE_URL` → Grievance Dashboard Service  
- `UPSTREAM_FARMER_BASE_URL` / `LIVESTOCK` / `CROP` → Registry Dashboard APIs  
- `UPSTREAM_GATEWAY_BASE_URL` → OAN Dashboards gateway (`/api/charts?charts=`)

Until these are set, report data endpoints return empty specs with an `upstream.error` message — intentional so the UI can be reviewed without fake numbers.

## Editing out-of-the-box reports

1. `GET /api/reports/grievance-summary`
2. Change `widgets` / `field_mapping` / `api_endpoint`
3. `PATCH /api/reports/grievance-summary` with the body  
4. `is_customized` becomes `true`; use `/reset` to restore seed

## Frappe note

`oan_reports_central/` remains the Frappe app shell for later Desk install. This FastAPI service is the runnable reports API for server deployment and local UI development today.
