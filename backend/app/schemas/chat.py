"""Conversational AI assistant, settings, and diagnostic schemas."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field


class ToolTraceStep(BaseModel):
    stage: Literal[
        "understanding",
        "selecting_tool",
        "inspecting",
        "parsing",
        "validating",
        "generating",
        "rejected",
    ]
    label: str
    tool_name: str | None = None
    status: Literal["completed", "partial", "failed", "blocked"] = "completed"
    duration_ms: float | None = None
    detail: str | None = None
    source: str | None = None
    parsed_data: dict[str, Any] | None = None


class ChatRequest(BaseModel):
    conversation_id: str | None = None
    message: str = Field(..., min_length=1, max_length=4000)
    refresh_hardware: bool = False


class ChatResponse(BaseModel):
    conversation_id: str
    message_id: str
    answer: str
    ai_mode: Literal["local", "cloud", "deterministic"]
    model_used: str
    data_transmitted_externally: bool = False
    tool_traces: list[ToolTraceStep] = Field(default_factory=list)
    tools_invoked: list[str] = Field(default_factory=list)
    sources_used: list[str] = Field(default_factory=list)
    follow_up_suggestions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class MessageRecord(BaseModel):
    id: str
    conversation_id: str
    role: Literal["user", "assistant", "system"]
    content: str
    ai_mode: str | None = None
    model_used: str | None = None
    tool_traces: list[ToolTraceStep] = Field(default_factory=list)
    sources_used: list[str] = Field(default_factory=list)
    follow_up_suggestions: list[str] = Field(default_factory=list)
    created_at: str


class ConversationSummary(BaseModel):
    id: str
    title: str
    ai_mode: str
    message_count: int = 0
    cached_categories: list[str] = Field(default_factory=list)
    created_at: str
    updated_at: str


class ConversationDetail(BaseModel):
    id: str
    title: str
    ai_mode: str
    cached_categories: list[str] = Field(default_factory=list)
    last_inspection_at: str | None = None
    messages: list[MessageRecord] = Field(default_factory=list)
    created_at: str
    updated_at: str


class PrivacySettingsUpdate(BaseModel):
    ai_mode: Literal["local", "cloud", "deterministic"] | None = None
    ollama_base_url: str | None = None
    ollama_model: str | None = None
    cloud_consent_granted: bool | None = None
    cloud_provider: str | None = None
    cloud_base_url: str | None = None
    cloud_api_key: str | None = None
    cloud_model: str | None = None
    privacy_redact_serials: bool | None = None


class PrivacySettingsPublic(BaseModel):
    ai_mode: Literal["local", "cloud", "deterministic"]
    ollama_base_url: str
    ollama_model: str
    ollama_reachable: bool = False
    ollama_models: list[str] = Field(default_factory=list)
    cloud_consent_granted: bool
    cloud_provider: str
    cloud_base_url: str
    cloud_api_key_configured: bool
    cloud_model: str
    privacy_redact_serials: bool
    external_transmission_active: bool


class DiagnosticReport(BaseModel):
    generated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    app_version: str = "1.0.0"
    health_status: Literal["healthy", "degraded"]
    privacy_mode: PrivacySettingsPublic
    capabilities: dict[str, Any]
    recent_tool_executions: list[dict[str, Any]]
    recent_logs: list[dict[str, Any]]
    cache_keys: list[dict[str, Any]]
    database_stats: dict[str, int]
