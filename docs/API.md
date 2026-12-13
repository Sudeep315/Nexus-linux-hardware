# NEXUS REST, SSE, and WebSocket API Reference

## Health & Capabilities
- `GET /api/health` — Service status, host OS/arch, active AI mode, Ollama reachability, external transmission flag.
- `GET /api/capabilities` — Linux distro, `/proc`/`/sys`/`/sys/class/dmi/id` access, installed binaries, root/sudo status.

## Hardware Inspection & Advisor
- `GET /api/hardware/summary?refresh=false` — Full normalized `HardwareSummary` across all 12 subsystems.
- `GET /api/hardware/live` — Lightweight live CPU, per-core load, memory, thermal, battery, and uptime telemetry.
- `GET /api/hardware/{cpu|memory|memory/slots|storage|gpu|motherboard|bios|system|network|temperature|battery|os}` — Per-subsystem structured JSON.
- `GET /api/hardware/advisor?refresh=false` — Evidence-based `HardwareAdvisorReport` (primary bottleneck, upgrade recommendations, Local LLM & ML suitability).

## Secure Tool-Calling Engine
- `GET /api/tools` — Lists all 13 allowlisted `ToolSpec` definitions with permission level and host availability.
- `POST /api/tools/execute` — Validates `{ "tool_name": "...", "arguments": {...} }` against the allowlist and injection filters; returns `ToolResult`.
- `GET /api/tools/logs?limit=100` — SQLite audit log of tool invocations and blocked attempts.
- `GET /api/inspection/history?limit=50` — Historical hardware inspection timeline.

## AI Hardware Assistant & Conversations
- `POST /api/chat` — Single-request conversational turn (`{ conversation_id, message, refresh_hardware }`).
- `POST /api/chat/stream` — Server-Sent Events (`event: stage` for 6-stage pipeline traces, `event: done` for `ChatResponse`).
- `GET /api/conversations` — List saved sessions.
- `POST /api/conversations` — Create a new conversation.
- `GET /api/conversations/{id}` — Full message history, traces, and cached categories.
- `GET /api/conversations/{id}/export?fmt=markdown|json` — Export session transcript.
- `DELETE /api/conversations/{id}` / `DELETE /api/conversations` — Delete one or all conversations.

## Privacy Settings & Diagnostics
- `GET /api/settings/privacy` — Public privacy & AI configuration (API keys never echoed raw).
- `PUT /api/settings/privacy` — Update AI mode (`local` | `cloud` | `deterministic`), Ollama model, Cloud consent/key, and serial redaction.
- `GET /api/diagnostics/report` — Exportable sanitized `DiagnosticReport`.
- `WS /ws/telemetry` — Live 2-second WebSocket telemetry stream.
