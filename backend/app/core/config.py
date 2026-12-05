from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=(str(BACKEND_DIR / ".env"), str(ROOT_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # App
    app_name: str = "DocuMind"
    app_env: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"
    backend_cors_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173"
    )

    # Clerk Authentication
    clerk_secret_key: str = ""
    clerk_jwks_url: str = ""
    clerk_issuer: str = ""
    clerk_audience: str = ""
    allow_dev_auth_fallback: bool = False
    dev_user_id: str = "user_local_demo"
    dev_user_email: str = "demo@documind.local"

    # MongoDB
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db_name: str = "documind"

    # Qdrant
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str = ""
    qdrant_collection_name: str = "documind_chunks"
    qdrant_use_memory: bool = False

    # AI (LiteLLM)
    gemini_api_key: str = ""
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    primary_llm_model: str = "gemini/gemini-3.5-flash-lite"
    reasoning_llm_model: str = "gemini/gemini-3.1-pro-preview"
    embedding_model: str = "gemini/gemini-embedding-001"
    embedding_dimension: int = Field(default=768, ge=1, le=8192)

    # Storage & Processing
    storage_backend: Literal["local"] = "local"
    local_storage_path: Path = Field(default=Path("./storage"))
    max_upload_size_mb: int = Field(default=25, ge=1, le=500)
    allowed_extensions: str = "pdf,docx"
    chunk_size_tokens: int = Field(default=450, ge=50, le=10000)
    chunk_overlap_tokens: int = Field(default=80, ge=0, le=9999)
    enable_ocr: bool = True

    # Rate Limiting
    rate_limit_enabled: bool = True
    rate_limit_requests_per_minute: int = Field(default=90, ge=1, le=10000)
    rate_limit_ai_per_minute: int = Field(default=30, ge=1, le=5000)

    @field_validator("local_storage_path", mode="before")
    @classmethod
    def _ensure_path(cls, value: str | Path) -> Path:
        return Path(value)

    @field_validator("log_level")
    @classmethod
    def _validate_log_level(cls, value: str) -> str:
        normalized = value.strip().upper()
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}

        if normalized not in allowed:
            raise ValueError(
                f"log_level must be one of: {', '.join(sorted(allowed))}"
            )

        return normalized

    @field_validator("api_v1_prefix")
    @classmethod
    def _validate_api_prefix(cls, value: str) -> str:
        normalized = value.strip().rstrip("/")

        if not normalized.startswith("/") or normalized == "":
            raise ValueError("api_v1_prefix must start with '/'")

        return normalized

    @model_validator(mode="after")
    def _validate_settings(self) -> "Settings":
        if self.chunk_overlap_tokens >= self.chunk_size_tokens:
            raise ValueError(
                "chunk_overlap_tokens must be smaller than chunk_size_tokens"
            )

        if (
            self.app_env == "production"
            and "*" in self.cors_origins_list
        ):
            raise ValueError(
                "Wildcard CORS origins are not allowed in production"
            )

        return self

    @property
    def cors_origins_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.backend_cors_origins.split(",")
            if origin.strip()
        ]

    @property
    def allowed_extensions_set(self) -> set[str]:
        return {
            ext.strip().lower().lstrip(".")
            for ext in self.allowed_extensions.split(",")
            if ext.strip()
        }

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
