"""Allowlisted tool registry, safe execution, and audit log endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.database.repository import NexusRepository
from app.schemas.tools import ToolCallRequest, ToolResult, ToolSpec
from app.tools.registry import ToolRegistry

router = APIRouter()


@router.get("/tools", response_model=list[ToolSpec])
def list_tools() -> list[ToolSpec]:
    registry = ToolRegistry()
    return registry.list_specs()


@router.post("/tools/execute", response_model=ToolResult)
def execute_tool(req: ToolCallRequest) -> ToolResult:
    registry = ToolRegistry()
    return registry.execute_tool(tool_name=req.tool_name, arguments=req.arguments)


@router.get("/tools/logs")
def list_tool_logs(limit: int = Query(default=100, ge=1, le=500)) -> list[dict]:
    repo = NexusRepository()
    return repo.list_tool_logs(limit=limit)


@router.get("/inspection/history")
def list_inspection_history(limit: int = Query(default=50, ge=1, le=200)) -> list[dict]:
    repo = NexusRepository()
    return repo.list_inspection_history(limit=limit)
