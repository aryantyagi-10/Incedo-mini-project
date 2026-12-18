"""Application configuration loaded from environment variables via pydantic-settings."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized runtime settings for API, agent, RAG, security, and UI."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # App
    app_env: Literal["development", "test", "production"] = "development"
    app_version: str = "0.1.0"
    log_level: str = "INFO"

    # API & UI networking
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    ui_port: int = 8501
    api_base_url: str = "http://127.0.0.1:8000"
    cors_origins: str = "http://localhost:8501,http://127.0.0.1:8501"

    # Auth
    api_key_pepper: str = "dev-only-change-me-in-production-pepper"
    submitter_api_key: str = "acme-submitter-dev-key-change-me"
    approver_api_key: str = "acme-approver-dev-key-change-me"
    admin_api_key: str = "acme-admin-dev-key-change-me"

    # LLM
    llm_provider: Literal["gemini", "groq", "fake"] = "fake"
    llm_fallback_provider: Literal["gemini", "groq", "none"] = "none"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"
    groq_api_key: str = ""
    groq_model: str = "llama-3.1-8b-instant"
    llm_timeout_seconds: float = Field(default=20.0, gt=0.0, le=120.0)
    llm_max_tokens_per_request: int = Field(default=4096, ge=256, le=32768)

    # Agent & Verification Guardrails
    agent_max_steps: int = Field(default=8, ge=1, le=20)
    agent_global_timeout_seconds: float = Field(default=45.0, gt=1.0, le=300.0)
    retrieval_top_k: int = Field(default=4, ge=1, le=20)
    retrieval_similarity_threshold: float = Field(default=0.35, ge=0.0, le=1.0)
    confidence_threshold: float = Field(default=0.70, ge=0.0, le=1.0)
    approval_ttl_seconds: int = Field(default=3600, ge=60, le=86400)

    # Storage & Paths
    sqlite_db_path: Path = Path("data/db/acme.db")
    knowledge_dir: Path = Path("data/knowledge")
    vector_index_dir: Path = Path("data/index")
    eval_report_path: Path = Path("eval/reports/latest.json")

    # Security & Rate Limiting
    rate_limit_requests_per_minute: int = Field(default=30, ge=1, le=1000)
    max_request_bytes: int = Field(default=65536, ge=1024, le=1048576)
    http_tool_allowlist: str = "api.github.com,httpbin.org"

    @field_validator("log_level")
    @classmethod
    def _normalize_log_level(cls, value: str) -> str:
        upper = value.strip().upper()
        if upper not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError(f"Unsupported LOG_LEVEL: {value}")
        return upper

    @property
    def cors_origin_list(self) -> list[str]:
        """Return parsed list of allowed CORS origins."""
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def allowed_http_domains(self) -> set[str]:
        """Return lowercase set of allowlisted external domains."""
        return {d.strip().lower() for d in self.http_tool_allowlist.split(",") if d.strip()}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
