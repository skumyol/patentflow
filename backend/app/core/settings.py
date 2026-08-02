from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_BACKEND_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://patentflow:patentflow@localhost:5544/patentflow"
    procrastinate_database_url: str = (
        "postgresql://patentflow:patentflow@localhost:5544/patentflow"
    )

    jwt_secret: str = "dev-secret-change-me"
    jwt_expire_minutes: int = 60 * 24

    storage_root: Path = _BACKEND_ROOT / "var" / "documents"

    max_upload_bytes: int = 20 * 1024 * 1024
    allowed_upload_content_types: set[str] = {
        "application/pdf",
        "image/png",
        "image/jpeg",
    }

    openrouter_api_key: str | None = None
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_vision_model: str = "qwen/qwen3.5-9b"
    openrouter_text_model: str = "qwen/qwen3.5-9b"


settings = Settings()
