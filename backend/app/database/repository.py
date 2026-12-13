"""SQLite repository operations with data minimization."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from app.database.db import Database, get_database
from app.schemas.chat import ConversationDetail, ConversationSummary, MessageRecord, ToolTraceStep


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class NexusRepository:
    """Data access layer for conversations, tool logs, hardware snapshots, and preferences."""

    def __init__(self, db: Database | None = None) -> None:
        self.db = db or get_database()

    # --- Conversations & Messages ---

    def create_conversation(self, title: str = "New Hardware Session", ai_mode: str = "local") -> str:
        conv_id = str(uuid.uuid4())
        now = _now()
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO conversations (id, title, ai_mode, cached_categories_json, hardware_context_json, created_at, updated_at)
                VALUES (?, ?, ?, '[]', '{}', ?, ?)
                """,
                (conv_id, title[:120], ai_mode, now, now),
            )
        return conv_id

    def get_conversation_raw(self, conversation_id: str) -> dict[str, Any] | None:
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
            return dict(row) if row else None

    def list_conversations(self, limit: int = 50) -> list[ConversationSummary]:
        with self.db.connect() as conn:
            rows = conn.execute(
                """
                SELECT c.*, (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS msg_count
                FROM conversations c
                ORDER BY c.updated_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            ConversationSummary(
                id=r["id"],
                title=r["title"],
                ai_mode=r["ai_mode"],
                message_count=int(r["msg_count"]),
                cached_categories=json.loads(r["cached_categories_json"] or "[]"),
                created_at=r["created_at"],
                updated_at=r["updated_at"],
            )
            for r in rows
        ]

    def get_conversation_detail(self, conversation_id: str) -> ConversationDetail | None:
        raw = self.get_conversation_raw(conversation_id)
        if not raw:
            return None
        with self.db.connect() as conn:
            msgs = conn.execute(
                "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at ASC",
                (conversation_id,),
            ).fetchall()
        records = [
            MessageRecord(
                id=m["id"],
                conversation_id=m["conversation_id"],
                role=m["role"],
                content=m["content"],
                ai_mode=m["ai_mode"],
                model_used=m["model_used"],
                tool_traces=[ToolTraceStep(**t) for t in json.loads(m["tool_traces_json"] or "[]")],
                sources_used=json.loads(m["sources_used_json"] or "[]"),
                follow_up_suggestions=json.loads(m["follow_up_suggestions_json"] or "[]"),
                created_at=m["created_at"],
            )
            for m in msgs
        ]
        return ConversationDetail(
            id=raw["id"],
            title=raw["title"],
            ai_mode=raw["ai_mode"],
            cached_categories=json.loads(raw["cached_categories_json"] or "[]"),
            last_inspection_at=raw["last_inspection_at"],
            messages=records,
            created_at=raw["created_at"],
            updated_at=raw["updated_at"],
        )

    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        ai_mode: str | None = None,
        model_used: str | None = None,
        tool_traces: list[ToolTraceStep] | None = None,
        sources_used: list[str] | None = None,
        follow_up_suggestions: list[str] | None = None,
    ) -> str:
        msg_id = str(uuid.uuid4())
        now = _now()
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO messages (
                    id, conversation_id, role, content, ai_mode, model_used,
                    tool_traces_json, sources_used_json, follow_up_suggestions_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    msg_id,
                    conversation_id,
                    role,
                    content,
                    ai_mode,
                    model_used,
                    json.dumps([t.model_dump() for t in (tool_traces or [])]),
                    json.dumps(sources_used or []),
                    json.dumps(follow_up_suggestions or []),
                    now,
                ),
            )
            conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conversation_id))
        return msg_id

    def update_conversation_context(
        self,
        conversation_id: str,
        title: str | None = None,
        ai_mode: str | None = None,
        hardware_context: dict[str, Any] | None = None,
        cached_categories: list[str] | None = None,
        last_inspection_at: str | None = None,
    ) -> None:
        now = _now()
        sets = ["updated_at = ?"]
        params: list[Any] = [now]
        if title is not None:
            sets.append("title = ?")
            params.append(title[:120])
        if ai_mode is not None:
            sets.append("ai_mode = ?")
            params.append(ai_mode)
        if hardware_context is not None:
            sets.append("hardware_context_json = ?")
            params.append(json.dumps(hardware_context))
        if cached_categories is not None:
            sets.append("cached_categories_json = ?")
            params.append(json.dumps(cached_categories))
        if last_inspection_at is not None:
            sets.append("last_inspection_at = ?")
            params.append(last_inspection_at)
        params.append(conversation_id)
        with self.db.connect() as conn:
            conn.execute(f"UPDATE conversations SET {', '.join(sets)} WHERE id = ?", params)

    def delete_conversation(self, conversation_id: str) -> bool:
        with self.db.connect() as conn:
            cur = conn.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
            return cur.rowcount > 0

    def clear_all_conversations(self) -> int:
        with self.db.connect() as conn:
            cur = conn.execute("DELETE FROM conversations")
            return cur.rowcount

    # --- Tool Logs & Inspection History ---

    def log_tool_execution(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        status: str,
        duration_ms: float,
        source: str | None = None,
        command_executed: str | None = None,
        error_message: str | None = None,
        conversation_id: str | None = None,
    ) -> None:
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO tool_execution_logs (
                    conversation_id, tool_name, arguments_json, command_executed,
                    status, duration_ms, source, error_message, executed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    conversation_id,
                    tool_name,
                    json.dumps(arguments),
                    command_executed,
                    status,
                    duration_ms,
                    source,
                    error_message,
                    _now(),
                ),
            )

    def list_tool_logs(self, limit: int = 100) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM tool_execution_logs ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        out = []
        for r in rows:
            item = dict(r)
            item["arguments"] = json.loads(item.pop("arguments_json", "{}"))
            out.append(item)
        return out

    def record_inspection_history(
        self,
        category: str,
        status: str,
        summary_text: str,
        duration_ms: float,
        payload: dict[str, Any] | None = None,
        source: str | None = None,
        confidence: str | None = None,
    ) -> None:
        now = _now()
        with self.db.connect() as conn:
            conn.execute(
                "INSERT INTO inspection_history (category, status, summary_text, duration_ms, created_at) VALUES (?, ?, ?, ?, ?)",
                (category, status, summary_text, duration_ms, now),
            )
            if payload is not None:
                conn.execute(
                    "INSERT INTO hardware_snapshots (category, payload_json, source, confidence, created_at) VALUES (?, ?, ?, ?, ?)",
                    (category, json.dumps(payload), source, confidence, now),
                )

    def list_inspection_history(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM inspection_history ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    # --- Preferences & Diagnostics ---

    def set_preference(self, key: str, value: Any) -> None:
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO user_preferences (key, value_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at
                """,
                (key, json.dumps(value), _now()),
            )

    def get_preference(self, key: str, default: Any = None) -> Any:
        with self.db.connect() as conn:
            row = conn.execute("SELECT value_json FROM user_preferences WHERE key = ?", (key,)).fetchone()
        if not row:
            return default
        return json.loads(row["value_json"])

    def save_diagnostic_report(self, health_status: str, report: dict[str, Any]) -> None:
        with self.db.connect() as conn:
            conn.execute(
                "INSERT INTO diagnostic_reports (health_status, report_json, created_at) VALUES (?, ?, ?)",
                (health_status, json.dumps(report), _now()),
            )

    def get_stats(self) -> dict[str, int]:
        tables = ("conversations", "messages", "hardware_snapshots", "inspection_history", "tool_execution_logs", "diagnostic_reports")
        stats: dict[str, int] = {}
        with self.db.connect() as conn:
            for t in tables:
                row = conn.execute(f"SELECT COUNT(*) AS c FROM {t}").fetchone()
                stats[t] = int(row["c"]) if row else 0
        return stats
