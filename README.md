# NEXUS — AI-Powered Local Linux Hardware Intelligence & Diagnostics Platform

NEXUS is a local-first Linux engineering platform that inspects real machine hardware through a **strictly allowlisted, read-only command execution engine**, normalizes raw Linux telemetry into validated Pydantic schemas, and answers natural-language hardware questions with strict factual grounding and multi-turn conversational memory.

## Key Engineering Highlights
- **Zero-Trust Tool Calling**: The LLM can never construct or run arbitrary shell commands. Only 13 predefined read-only tools are exposed, executed via `subprocess.run(..., shell=False)` with fixed binary paths, fixed argument arrays, input metacharacter rejection, 5-second timeouts, and 256 KB output caps.
- **Least-Privilege Elevation**: Never runs as `root`. Prefers unprivileged `/proc`, `/sys`, `lscpu`, `lsblk`, `free`, `lspci`, and `psutil`. Optional `dmidecode` access uses a tightly scoped non-interactive `sudo -n` rule (`/etc/sudoers.d/nexus-hardware`).
- **Anti-Hallucination Grounding**: Distinguishes installed physical RAM vs OS-usable RAM, dedicated GPU VRAM vs shared memory, and verified SMBIOS platform limits vs unverified OEM capacities. Missing metrics remain `null` and are explained transparently.
- **Privacy Modes**:
  - **Mode A (Local Ollama)**: On-device LLM tool calling (`qwen2.5:7b-instruct` or compatible) with zero external network transmission.
  - **Mode B (Cloud Opt-In)**: Optional OpenAI-compatible API strictly gated behind explicit user consent.
  - **Mode C (Deterministic Grounded Engine)**: Air-gapped rule + tool router that works even when no LLM daemon is running.
- **6-Screen Technical Dashboard**: System Intelligence Dashboard (live WebSocket + Recharts), AI Hardware Assistant (SSE 6-stage pipeline + expandable tool traces), Hardware Explorer, Tool Execution Inspector (with live Security Gate Sandbox), Hardware Upgrade Advisor, and Model & Privacy Settings.

## Project Structure
```text
nexus/
  backend/app/
    agents/        # Ollama & Cloud OpenAI tool-calling + multi-turn orchestrator
    api/           # FastAPI REST, SSE streaming, and WebSocket endpoints
    core/          # Settings, TTL hardware cache, secret-redacting logger
    database/      # SQLite persistence (conversations, tool logs, snapshots, prefs)
    hardware/      # Linux inspection services (CPU, RAM, storage, GPU, DMI, sensors)
    parsers/       # Deterministic parsers (lscpu, lsblk, free, dmidecode, lspci, sensors)
    schemas/       # Pydantic v2 normalized hardware, chat, tool, and advisor schemas
    security/      # Immutable allowlist, SafeCommandExecutor (shell=False), privilege checks
    services/      # Hardware Upgrade Advisor & Diagnostics service
    tools/         # 13-tool allowlisted ToolRegistry
    cli.py         # Terminal CLI (`inspect`, `capabilities`, `tools`, `ask`, `chat`)
    main.py        # FastAPI application entrypoint
  frontend/        # React + TypeScript + Vite + Tailwind + Recharts + Framer Motion
  tests/           # Unit, security, mocked Linux hardware, and integration test suites
  scripts/         # Native Linux installer, scoped sudoers setup, dev launcher
  deployment/      # Dockerfile, docker-compose.yml, systemd service unit
  docs/            # Architecture, API, and Linux compatibility documentation
```

## Quick Start (Linux)
```bash
# 1. Install system tools, Python dependencies, and build frontend
cd nexus
chmod +x scripts/*.sh
./scripts/install-linux.sh

# 2. (Optional) Enable non-interactive read-only dmidecode for DIMM slots & max RAM
sudo ./scripts/setup-sudoers.sh $USER
# Set NEXUS_ENABLE_SUDO_DMIDECODE=true in .env

# 3. (Optional) Set up local LLM via Ollama
ollama pull qwen2.5:7b-instruct

# 4. Launch backend + frontend
./scripts/run-dev.sh
```
Open `http://localhost:5173` (or `http://127.0.0.1:8000` in production static build).

## Terminal CLI Usage
```bash
PYTHONPATH=backend python backend/app/cli.py inspect
PYTHONPATH=backend python backend/app/cli.py capabilities
PYTHONPATH=backend python backend/app/cli.py ask "Can I upgrade my RAM, and how much?"
PYTHONPATH=backend python backend/app/cli.py chat
```

## Running Tests
```bash
python -m pytest -v
```

## Interview Demonstration Scenario
1. Open **AI Assistant** and ask: `"Can I upgrade my RAM, and how much?"`
2. Expand **Tool Pipeline** to inspect the 6-stage trace (`understanding` -> `selecting_tool` -> `inspecting` -> `parsing` -> `validating` -> `generating`) and verified JSON outputs.
3. Follow up with: `"What about the GPU?"` and `"What is the difference between installed RAM and usable RAM?"`
4. Open **Tool Inspector** and submit `dmidecode; rm -rf /` in the **Security Policy Verification Sandbox** to demonstrate immediate rejection and audit logging.
