"""The two things that decide whether a deployment is actually releasable:
the SPA is reachable without shadowing the API's root paths (ADR-0006), and
a production deployment refuses to boot on the committed dev secrets."""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.settings import _DEV_JWT_SECRET, Settings
from app.main import app

client = TestClient(app)


class TestSpaServing:
    def test_root_serves_the_landing_page(self):
        # / is the public marketing page (ADR-0006), not a redirect to /app/.
        response = client.get("/")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/html")
        assert "PatentFlow" in response.text

    def test_landing_stylesheet_is_served(self):
        response = client.get("/styles.css")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/css")

    def test_landing_asset_is_served(self):
        response = client.get("/assets/patentflow-dashboard.png")
        assert response.status_code == 200
        assert response.headers["content-type"] == "image/png"

    @pytest.mark.parametrize("path", ["/app", "/app/", "/app/dashboard", "/app/login"])
    def test_client_routes_serve_the_spa(self, path):
        response = client.get(path)
        assert response.status_code == 200
        assert "<div id=\"root\"></div>" in response.text

    def test_deep_link_to_a_file_serves_the_spa_not_json(self):
        """The collision ADR-0006 exists to resolve: `/files/{id}` is an API
        route, and the SPA's file page is a different URL under /app."""
        response = client.get("/app/files/00000000-0000-0000-0000-000000000001")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/html")

    def test_api_root_paths_still_belong_to_the_api(self):
        # Unauthenticated, so 401 -- the point is that it is the API answering
        # with JSON, not the SPA's index.html shadowing it.
        response = client.get("/files")
        assert response.status_code == 401
        assert response.headers["content-type"].startswith("application/json")

    def test_missing_asset_404s_rather_than_returning_html(self):
        """A stale bundle reference must fail loudly. Returning index.html for
        a missing .js is what produces `unexpected token '<'` in the console."""
        response = client.get("/app/assets/does-not-exist.js")
        assert response.status_code == 404


class TestProductionGuard:
    def _prod(self, **overrides):
        return Settings(
            environment="production",
            **{
                "jwt_secret": "a-real-secret-that-is-at-least-32-bytes",
                "openrouter_api_key": "sk-real",
                "database_url": "postgresql+psycopg://app:pw@db.internal/patentflow",
                **overrides,
            },
        )

    def test_fully_configured_production_boots(self):
        assert self._prod().environment == "production"

    def test_dev_jwt_secret_is_rejected(self):
        with pytest.raises(ValidationError, match="JWT_SECRET"):
            self._prod(jwt_secret=_DEV_JWT_SECRET)

    def test_dev_database_credentials_are_rejected(self):
        with pytest.raises(ValidationError, match="DATABASE_URL"):
            self._prod(
                database_url="postgresql+psycopg://patentflow_app:patentflow_app@localhost:5544/patentflow"
            )

    def test_missing_openrouter_key_is_rejected(self):
        with pytest.raises(ValidationError, match="OPENROUTER_API_KEY"):
            self._prod(openrouter_api_key=None)

    def test_development_keeps_its_defaults(self):
        assert Settings(environment="dev").jwt_secret == _DEV_JWT_SECRET
