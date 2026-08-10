from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent

# Committed to git, so it signs nothing outside local dev. Named here so the
# production check below can recognise it rather than re-typing the literal.
_DEV_JWT_SECRET = "dev-secret-change-me-32-bytes-minimum"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_BACKEND_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # `patentflow` (via docker-compose's POSTGRES_USER) is the cluster's
    # bootstrap superuser -- Postgres superusers bypass Row-Level Security
    # unconditionally, regardless of FORCE ROW LEVEL SECURITY (that flag only
    # affects the table *owner*, not superusers). If the app queried tenant
    # tables as `patentflow`, RLS would silently never apply. So:
    #   - `database_url` (app + Procrastinate task queries) connects as the
    #     restricted, non-superuser `patentflow_app` role -- RLS actually
    #     applies to it.
    #   - `migration_database_url` (Alembic only) stays on the superuser
    #     role, since migrations need to create that role and alter RLS
    #     policies in the first place.
    # See docs/adr/0004-tenant-isolation-row-level-security.md.
    database_url: str = (
        "postgresql+psycopg://patentflow_app:patentflow_app@localhost:5544/patentflow"
    )
    migration_database_url: str = "postgresql+psycopg://patentflow:patentflow@localhost:5544/patentflow"
    procrastinate_database_url: str = (
        "postgresql://patentflow:patentflow@localhost:5544/patentflow"
    )

    # Set ENVIRONMENT=production (run_prod.sh does) to turn on the fail-fast
    # checks below. Anything else is treated as development.
    environment: str = "dev"

    # >=32 bytes -- PyJWT warns below that for HS256. Override via .env for
    # anything beyond solo local dev.
    jwt_secret: str = _DEV_JWT_SECRET
    jwt_expire_minutes: int = 60 * 24

    storage_root: Path = _BACKEND_ROOT / "var" / "documents"

    # Built SPA served at /app (ADR-0006). Missing in a backend-only checkout
    # or before the first `pnpm build`; main.py skips the mount if so.
    frontend_dist: Path = _BACKEND_ROOT.parent / "frontend" / "dist"

    # Public marketing/landing page served at / (ADR-0006). Plain HTML/CSS, so
    # it is shipped as source -- no build step. main.py skips serving it if the
    # directory is missing (e.g. a backend-only checkout).
    landing_dir: Path = _BACKEND_ROOT.parent / "landing"

    max_upload_bytes: int = 20 * 1024 * 1024
    allowed_upload_content_types: set[str] = {
        "application/pdf",
        "image/png",
        "image/jpeg",
    }

    # CSV matter import (spec 015). Hundreds of rows is kilobytes; 2 MB is
    # thousands of rows, well past MVP scale, and bounds memory. Over this the
    # import returns 413 rather than reading an arbitrarily large file.
    max_csv_import_bytes: int = 2 * 1024 * 1024
    allowed_csv_content_types: set[str] = {
        "text/csv",
        "application/vnd.ms-excel",
        "application/csv",
    }
    # How long a preview session token remains valid before confirm (spec 015).
    csv_import_preview_ttl_minutes: int = 10

    openrouter_api_key: str | None = None
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_vision_model: str = "qwen/qwen3.5-9b"
    openrouter_text_model: str = "qwen/qwen3.5-9b"

    # ETEBS (Elektronik Tebligat) Web Service — spec 019.
    # The token is obtained manually from the ETEBS UI and is valid for
    # 24 hours. When unset, the ETEBS pull feature is disabled.
    etebs_base_url: str = "https://epats.turkpatent.gov.tr/service/TP"
    etebs_token: str | None = None

    # SMTP relay for outbound email (spec 020 / ADR-0009). When smtp_host
    # is unset, email tasks log a warning and mark the email as 'skipped'
    # — development runs without an SMTP server.
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "no-reply@patentflow.tr"
    smtp_use_tls: bool = True
    smtp_reply_to: str | None = None

    # Deadline reminder engine (spec 021). Comma-separated days before
    # due_date to send reminders. When reminder_recipient is None,
    # reminders go to every staff user in the firm.
    reminder_days: str = "30,14,7,1"
    reminder_recipient: str | None = None

    # SMS gateway (ADR-0016 / iletiMerkezi). Global fallback when per-firm
    # settings are absent. When sms_api_key is unset, SMS tasks mark as skipped.
    sms_api_key: str | None = None
    sms_api_hash: str | None = None
    sms_sender_id: str | None = None

    # Fernet key for encrypting per-firm SMTP passwords (ADR-0015).
    smtp_encryption_key: str | None = None

    # SMS reminder levels: which reminder levels also send SMS (ADR-0016).
    # Comma-separated. Default: "7,1" (7-day and 1-day get SMS; 30/14 email-only).
    sms_reminder_levels: str = "7,1"

    # Prior-art search (spec 033 / ADR-0017 + ADR-0018).
    # BigQuery: path to GCP service account JSON key. When unset, corpus
    # sync is disabled. Loaded from .env since google-cloud-bigquery reads
    # GOOGLE_APPLICATION_CREDENTIALS from os.environ, which pydantic-settings
    # does not populate.
    google_application_credentials: str | None = None
    bigquery_dataset: str = "patents-public-data.patents.publications"
    bigquery_corpus_country: str = "TR"
    # Embedding model via OpenRouter (ADR-0018). Uses the same API key.
    openrouter_embedding_model: str = "baai/bge-m3"

    # Fixed admin credentials for first-login on a fresh deploy. When both
    # are set, `app.core.provisioning.ensure_seed_admin` creates (or updates)
    # an admin user in an "Admin" firm on every deploy. When either is unset,
    # seeding is skipped and the first user registers through the UI.
    seed_admin_email: str | None = None
    seed_admin_password: str | None = None

    @model_validator(mode="after")
    def _reject_dev_defaults_in_production(self) -> "Settings":
        """Refuse to boot a production deployment on values that are only
        safe because nobody outside this machine has them. The JWT secret is
        the sharp one: it's in git, so a deployment still using it lets anyone
        forge a token for any firm -- which defeats the RLS scoping in
        ADR-0004 entirely, since the firm_id comes from the token."""
        if self.environment != "production":
            return self
        missing = [
            name
            for name, unset in (
                ("JWT_SECRET", self.jwt_secret == _DEV_JWT_SECRET),
                ("OPENROUTER_API_KEY", not self.openrouter_api_key),
                ("DATABASE_URL", "patentflow_app:patentflow_app@localhost" in self.database_url),
            )
            if unset
        ]
        if missing:
            raise ValueError(
                f"ENVIRONMENT=production but still on development defaults for: "
                f"{', '.join(missing)}. Set them in backend/.env or the environment."
            )
        return self


settings = Settings()
