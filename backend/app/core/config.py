from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "OAN Reports Central API"
    app_env: str = "development"
    api_prefix: str = "/api"
    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173"

    # PostgreSQL — required for team/server. Example:
    # postgresql+psycopg2://oan:oan@localhost:5432/oan_reports
    database_url: str = "postgresql+psycopg2://oan:oan@localhost:5432/oan_reports"

    # Upstream chart services (Postman collections). Leave blank to return empty data.
    upstream_a2c_base_url: str = ""
    upstream_grievance_base_url: str = ""
    upstream_farmer_base_url: str = ""
    upstream_livestock_base_url: str = ""
    upstream_crop_base_url: str = ""
    # Optional gateway that accepts ?charts=a,b
    upstream_gateway_base_url: str = ""
    # DA Services, messaging and the DPI commons (partner management, consent manager, sandbox)
    upstream_da_base_url: str = ""
    upstream_messaging_base_url: str = ""
    upstream_partner_base_url: str = ""
    upstream_consent_base_url: str = ""
    upstream_sandbox_base_url: str = ""

    upstream_timeout_seconds: float = 20.0
    seed_on_startup: bool = True

    # How each upstream is logged in to. If a service account is configured (OIDC_TOKEN_URL,
    # OIDC_CLIENT_ID and OIDC_CLIENT_SECRET), the upstreams in UPSTREAM_AUTH_SERVICES get its Keycloak
    # client-credentials token. Without one, and with sign-in on, the signed-in user's own IAM access
    # token goes to the upstreams in UPSTREAM_VIEWER_TOKEN_SERVICES, so each service decides what that
    # user may see. A2C is left out of UPSTREAM_AUTH_SERVICES while its charts are open: its auth layer
    # rejects a bearer token it cannot match to a user, so it only ever gets the viewer's token.
    upstream_viewer_token_services: str = "a2c,farmer,livestock,crop,grievance,da,partner,consent"
    oidc_token_url: str = ""
    oidc_client_id: str = ""
    oidc_client_secret: str = ""
    upstream_auth_services: str = "farmer,livestock,crop,grievance,da,partner,consent"
    # Messaging takes its own stats-reader token; the sandbox takes an admin sign-in.
    upstream_messaging_token: str = ""
    upstream_sandbox_username: str = ""
    upstream_sandbox_password: str = ""

    # User sign-in through the staff IAM, as the OAN dashboards do (session cookies on the shared
    # parent domain). Leave IAM_URL blank to run without sign-in: preferences then stay in the browser.
    iam_url: str = ""
    iam_provider_id: str = ""
    # Only redirect to this identity-provider origin when set, e.g. https://keycloak.<domain>.
    iam_keycloak_origin: str = ""
    # Realm whose keys sign the access tokens; blank = the realm of OIDC_TOKEN_URL.
    iam_realm_url: str = ""
    # Sections this deployment leaves out (navigation, buttons and their API); blank shows them all.
    hidden_sections: str = "custom,schedule"
    # Roles allowed into the Report Center, from the verified access token: "role" (realm role) or
    # "client:role" (client role), comma-separated; blank = any signed-in user.
    auth_allowed_roles: str = ""
    # Public origin of the UI, e.g. https://reports.qa.oanstaging.com. Used to build the absolute
    # landing URL IAM redirects back to; blank = derived from the request (X-Forwarded-* aware).
    public_base_url: str = ""
    auth_cookie_secure: bool = True
    auth_timeout_seconds: float = 10.0

    @property
    def service_account_configured(self) -> bool:
        return bool(self.oidc_token_url and self.oidc_client_id and self.oidc_client_secret)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def auth_allowed_role_list(self) -> list[str]:
        return [r.strip() for r in self.auth_allowed_roles.split(",") if r.strip()]

    @property
    def hidden_section_list(self) -> list[str]:
        return [s.strip() for s in self.hidden_sections.split(",") if s.strip()]

    @property
    def upstream_viewer_token_service_list(self) -> list[str]:
        return [s.strip() for s in self.upstream_viewer_token_services.split(",") if s.strip()]

    @property
    def upstream_auth_service_list(self) -> list[str]:
        return [s.strip() for s in self.upstream_auth_services.split(",") if s.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
