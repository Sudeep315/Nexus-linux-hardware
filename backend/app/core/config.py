"""NEXUS application configuration and settings management."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_prefix="NEXUS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: Literal["development", "production", "test"] = "development"
    host: str = "127.0.0.1"
    port: int = 8000
    log_level: str = "INFO"
    db_path: str = "./data/nexus.db"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Security & Hardware Inspection
    command_timeout_sec: int = Field(default=5, ge=1, le=30)
    max_output_bytes: int = Field(default=262_144, ge=4096, le=2_097_152)
    cache_ttl_sec: int = Field(default=30, ge=0, le=3600)
    enable_sudo_dmidecode: bool = False
    sudo_bin: str = "/usr/bin/sudo"
    dmidecode_bin: str = "/usr/sbin/dmidecode"
    privacy_redact_serials: bool = True

    # AI Orchestration & Privacy Mode
    ai_mode: Literal["local", "cloud", "deterministic"] = "local"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:7b-instruct"

    # Optional Cloud AI (requires explicit user consent)
    cloud_consent_granted: bool = False
    cloud_provider: str = "openai"
    cloud_base_url: str = "https://api.openai.com/v1"
    cloud_api_key: str = ""
    cloud_model: str = "gpt-4o-mini"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def resolved_db_path(self) -> Path:
        path = Path(self.db_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    """Return cached settings singleton."""
    return Settings()
