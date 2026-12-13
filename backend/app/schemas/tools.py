"""Tool registry, execution, and audit log schemas."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field


class ToolParameterProperty(BaseModel):
    type: Literal["boolean", "string", "integer"]
    description: str
    default: Any = None
    enum: list[str] | None = None


class ToolSpec(BaseModel):
    name: str
    description: str
    category: str
    permission_level: Literal["unprivileged", "optional_sudo", "mixed"]
    executable: str | None = None
    fixed_args: list[str] = Field(default_factory=list)
    timeout_sec: int = 5
    execution_policy: str
    parameters_schema: dict[str, Any]
    available_on_host: bool = True
    availability_note: str | None = None


class ToolCallRequest(BaseModel):
    tool_name: str = Field(..., min_length=1, max_length=64)
    arguments: dict[str, Any] = Field(default_factory=dict)


class ToolExecutionRecord(BaseModel):
    id: int | None = None
    conversation_id: str | None = None
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    command_executed: str | None = None
    status: Literal["success", "partial", "permission_denied", "unavailable", "rejected", "error"]
    duration_ms: float = 0.0
    source: str | None = None
    error_message: str | None = None
    executed_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ToolResult(BaseModel):
    tool_name: str
    status: Literal["success", "partial", "permission_denied", "unavailable", "rejected", "error"]
    data: dict[str, Any] = Field(default_factory=dict)
    source: str | None = None
    duration_ms: float = 0.0
    warnings: list[str] = Field(default_factory=list)
    error_message: str | None = None
    executed_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
