# NEXUS Architecture & Security Model

## 1. System Overview
NEXUS is a local-first Linux hardware intelligence and diagnostics platform engineered around **strict separation between AI reasoning and OS inspection**.

```
React + TypeScript UI (6 Screens)
        │  REST (/api/*) + SSE (/api/chat/stream) + WebSocket (/ws/telemetry)
        ▼
FastAPI Backend (backend/app/main.py)
  ├── HardwareAssistantOrchestrator (agents/orchestrator.py)
  │     ├── Mode A: Local Ollama (/api/chat with tools) + Deterministic fallback
  │     ├── Mode B: Cloud OpenAI-compatible (explicit consent + API key gated)
  │     └── Mode C: Deterministic Grounded Engine (zero-LLM rule+tool router)
  │
  ├── ToolRegistry (tools/registry.py)  <-- Strict 13-tool allowlist
  │     ├── Input validation (Pydantic extra="forbid" + metacharacter rejection)
  │     ├── Short-lived HardwareCache (core/cache.py)
  │     └── SQLite Audit Logging (database/repository.py)
  │
  ├── SafeCommandExecutor (security/executor.py)
  │     ├── Static ALLOWLISTED_COMMANDS (security/allowlist.py)
  │     ├── subprocess.run(..., shell=False, timeout=5s, max_output_bytes=256KB)
  │     └── Scoped non-interactive sudo (-n) ONLY for dmidecode when enabled
  │
  └── Inspection Services & Parsers (hardware/* & parsers/*)
        ├── Unprivileged sysfs/procfs first (/proc/cpuinfo, /proc/meminfo, /sys/class/dmi/id, /sys/class/drm, /sys/class/thermal)
        ├── Structured Linux CLI tools (lscpu -J, lsblk -J, free -b, df -B1, lspci -vmm, sensors -j, nvidia-smi)
        └── Portable psutil telemetry fallback
```

## 2. Non-Negotiable Security Guarantees
1. **No arbitrary shell execution**: `SafeCommandExecutor` executes `subprocess.run(..., shell=False)` with a minimal sanitized environment (`PATH`, `LC_ALL=C`, `LANG=C`).
2. **Immutable allowlist**: Command IDs map to frozen `AllowlistedCommand` dataclasses with trusted FHS binary paths (`/usr/bin`, `/usr/sbin`, `/bin`, `/sbin`) and fixed argument arrays.
3. **Injection prevention**: `validate_no_shell_injection` blocks `;`, `&`, `|`, `` ` ``, `$`, `>`, `<`, `\n`, `\r`, `\x00`, `\`, `..`, and leading `/`.
4. **Least privilege**: The application never runs as `root`. Optional SMBIOS inspection (`dmidecode`) uses non-interactive `sudo -n` constrained by `/etc/sudoers.d/nexus-hardware`.
5. **Anti-hallucination**: Every hardware schema carries `InspectionMetadata(source, sources_checked, confidence, status, warnings, missing_permissions, unavailable_reason)`. Missing fields remain `null` and are explained transparently.
