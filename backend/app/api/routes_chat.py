"""Conversational AI hardware assistant and conversation management endpoints."""

from __future__ import annotations

import asyncio
import json
from typing import AsyncIterator

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from app.agents.orchestrator import HardwareAssistantOrchestrator
from app.database.repository import NexusRepository
from app.schemas.chat import ChatRequest, ChatResponse, ConversationDetail, ConversationSummary, ToolTraceStep

router = APIRouter()


@router.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest) -> ChatResponse:
    orchestrator = HardwareAssistantOrchestrator()
    return await orchestrator.handle_message(
        message=req.message,
        conversation_id=req.conversation_id,
        refresh_hardware=req.refresh_hardware,
    )


@router.post("/chat/stream")
async def chat_stream(req: ChatRequest) -> StreamingResponse:
    """Stream tool execution progress steps and final grounded ChatResponse via SSE."""
    queue: asyncio.Queue[tuple[str, dict] | None] = asyncio.Queue()

    async def on_progress(step: ToolTraceStep) -> None:
        await queue.put(("stage", step.model_dump()))

    async def _worker() -> None:
        orchestrator = HardwareAssistantOrchestrator()
        try:
            resp = await orchestrator.handle_message(
                message=req.message,
                conversation_id=req.conversation_id,
                refresh_hardware=req.refresh_hardware,
                on_progress=on_progress,
            )
            await queue.put(("done", resp.model_dump()))
        except Exception as exc:
            await queue.put(("error", {"message": str(exc)}))
        finally:
            await queue.put(None)

    async def event_generator() -> AsyncIterator[str]:
        task = asyncio.create_task(_worker())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                ev_name, payload = item
                yield f"event: {ev_name}\ndata: {json.dumps(payload, default=str)}\n\n"
        finally:
            if not task.done():
                task.cancel()

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.get("/conversations", response_model=list[ConversationSummary])
def list_conversations(limit: int = Query(default=50, ge=1, le=200)) -> list[ConversationSummary]:
    repo = NexusRepository()
    return repo.list_conversations(limit=limit)


@router.post("/conversations")
def create_conversation(title: str = "New Hardware Session") -> dict:
    repo = NexusRepository()
    conv_id = repo.create_conversation(title=title)
    return {"id": conv_id, "title": title}


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(conversation_id: str) -> ConversationDetail:
    repo = NexusRepository()
    detail = repo.get_conversation_detail(conversation_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return detail


@router.get("/conversations/{conversation_id}/export")
def export_conversation(conversation_id: str, fmt: str = Query(default="markdown", pattern="^(markdown|json)$")) -> dict:
    repo = NexusRepository()
    detail = repo.get_conversation_detail(conversation_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if fmt == "json":
        return {"format": "json", "filename": f"nexus-chat-{conversation_id[:8]}.json", "content": detail.model_dump()}

    lines = [
        f"# NEXUS Hardware Session: {detail.title}",
        f"- Session ID: `{detail.id}`",
        f"- AI Mode: `{detail.ai_mode}`",
        f"- Cached Categories: {', '.join(detail.cached_categories) or 'None'}",
        f"- Updated: {detail.updated_at}",
        "",
    ]
    for m in detail.messages:
        role_hdr = "User" if m.role == "user" else f"NEXUS ({m.model_used or m.ai_mode or 'local'})"
        lines.append(f"## {role_hdr} — {m.created_at}")
        lines.append(m.content)
        if m.sources_used:
            lines.append(f"\n*Sources*: {', '.join(m.sources_used)}")
        lines.append("")
    return {
        "format": "markdown",
        "filename": f"nexus-chat-{conversation_id[:8]}.md",
        "content": "\n".join(lines),
    }


@router.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: str) -> dict:
    repo = NexusRepository()
    deleted = repo.delete_conversation(conversation_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"deleted": True, "id": conversation_id}


@router.delete("/conversations")
def clear_conversations() -> dict:
    repo = NexusRepository()
    count = repo.clear_all_conversations()
    return {"deleted_count": count}
