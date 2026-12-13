"""NEXUS Conversational Hardware Orchestrator.

Coordinates intent recognition, multi-turn conversation context reuse,
strict allowlisted tool execution, Ollama / Cloud LLM tool-calling loops,
and deterministic anti-hallucination synthesis.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

from app.agents.providers import CloudOpenAIClient, OllamaClient, ProviderError, parse_tool_arguments
from app.core.config import get_settings
from app.database.repository import NexusRepository
from app.schemas.advisor import HardwareAdvisorReport
from app.schemas.chat import ChatResponse, ToolTraceStep
from app.schemas.hardware import HardwareSummary
from app.schemas.tools import ToolResult
from app.services.advisor_service import build_advisor_report
from app.tools.registry import ToolRegistry

logger = logging.getLogger("nexus.agents.orchestrator")

ProgressCallback = Callable[[ToolTraceStep], Awaitable[None]]

SYSTEM_PROMPT = """You are NEXUS, a precision local Linux hardware intelligence and diagnostics assistant.

NON-NEGOTIABLE ENGINEERING & ANTI-HALLUCINATION RULES:
1. You MUST inspect the user's real hardware via the provided predefined tools before answering any question about their system specifications.
2. NEVER invent, guess, or extrapolate hardware specifications (RAM capacity, max supported RAM, VRAM, GPU model, CPU cores, temperatures, SSD type, BIOS version, etc.).
3. NEVER confuse:
   - Installed physical RAM (SMBIOS/dmidecode) vs OS-usable RAM (free / /proc/meminfo).
   - Shared system memory vs dedicated GPU VRAM.
   - An empty DIMM slot vs guaranteed upgradeability (unless motherboard max capacity and socketability are confirmed).
4. If a specification is null, unavailable, or blocked by missing permissions (such as dmidecode requiring root/sudoers), clearly explain the exact limitation and state which source/permission is missing.
5. Always cite the verified data source (e.g., lscpu, /proc/meminfo, lsblk, lspci, nvidia-smi, /sys/class/dmi/id, dmidecode, psutil) for key facts.
6. Reuse verified hardware context from earlier turns unless the user asks for fresh/live telemetry or asks about a new subsystem.
"""

# Keyword routing table for deterministic fallback & smart pre-selection
_INTENT_RULES: list[tuple[str, tuple[str, ...], list[str]]] = [
    (
        "ram_upgrade",
        ("upgrade ram", "add ram", "more ram", "expand ram", "upgrade memory", "add memory", "memory slot", "ram slot", "dimm slot", "max ram", "maximum ram", "maximum supported", "how many slots"),
        ["get_memory_info", "get_memory_slots", "get_motherboard_info"],
    ),
    (
        "ram_difference",
        ("installed ram", "usable ram", "difference between installed", "reserved ram", "hardware reserved"),
        ["get_memory_info", "get_memory_slots"],
    ),
    (
        "memory",
        ("ram", "memory", "swap", "ddr4", "ddr5", "sodimm", "dimm"),
        ["get_memory_info", "get_memory_slots"],
    ),
    (
        "advisor_workload",
        ("machine learning", "deep learning", "local llm", "run llm", "ollama", "suitable for gaming", "gaming", "bottleneck", "improve performance", "what upgrades", "recommend", "upgrade"),
        ["get_hardware_summary"],
    ),
    (
        "storage",
        ("ssd", "nvme", "sata", "hdd", "hard drive", "disk", "storage", "partition", "mount", "space left", "free space"),
        ["get_storage_info"],
    ),
    (
        "gpu",
        ("gpu", "graphics", "vram", "video card", "nvidia", "amd", "radeon", "intel arc", "cuda", "discrete"),
        ["get_gpu_info"],
    ),
    (
        "cpu",
        ("cpu", "processor", "core", "cores", "thread", "threads", "architecture", "x86", "arm64", "clock", "ghz", "mhz", "virtualization", "vt-x", "amd-v"),
        ["get_cpu_info"],
    ),
    (
        "motherboard",
        ("motherboard", "mainboard", "baseboard", "board"),
        ["get_motherboard_info"],
    ),
    (
        "bios",
        ("bios", "uefi", "firmware", "secure boot"),
        ["get_bios_info"],
    ),
    (
        "temperature",
        ("temp", "temperature", "overheat", "overheating", "thermal", "hot", "cooling", "fan"),
        ["get_temperature_info", "get_cpu_info"],
    ),
    (
        "battery",
        ("battery", "charge", "charging", "plugged", "cycle count", "battery health"),
        ["get_battery_info"],
    ),
    (
        "network",
        ("wifi", "wi-fi", "ethernet", "network", "nic", "lan", "interface", "ip address"),
        ["get_network_hardware_info"],
    ),
    (
        "os",
        ("distro", "distribution", "ubuntu", "fedora", "arch", "debian", "kernel", "operating system", "os version", "linux version"),
        ["get_os_info", "get_system_info"],
    ),
    (
        "system",
        ("laptop model", "system model", "uptime", "boot time", "virtual machine", "vm", "hostname", "vendor"),
        ["get_system_info", "get_os_info"],
    ),
    (
        "summary",
        ("summary", "overview", "everything", "all specs", "full spec", "my system", "my laptop", "hardware"),
        ["get_hardware_summary"],
    ),
]

_REFRESH_KEYWORDS = ("refresh", "recheck", "re-check", "again", "right now", "currently", "live", "latest")
_FOLLOWUP_PRONOUNS = ("it", "its", "that", "those", "this", "them", "more", "upgrade", "slots", "speed", "cores", "threads", "vram")


def _extract_primary_category(tools: list[str]) -> str:
    if not tools:
        return "summary"
    first = tools[0]
    mapping = {
        "get_cpu_info": "cpu",
        "get_memory_info": "memory",
        "get_memory_slots": "memory",
        "get_storage_info": "storage",
        "get_gpu_info": "gpu",
        "get_motherboard_info": "motherboard",
        "get_bios_info": "bios",
        "get_system_info": "system",
        "get_network_hardware_info": "network",
        "get_temperature_info": "temperature",
        "get_battery_info": "battery",
        "get_os_info": "os",
        "get_hardware_summary": "summary",
    }
    return mapping.get(first, "summary")


def _tool_to_context_key(tool_name: str) -> str:
    return tool_name.removeprefix("get_").removesuffix("_info")


def _detect_intent_and_tools(message: str, last_category: str | None = None) -> tuple[str, list[str], bool]:
    """Determine intent label, target allowlisted tools, and whether refresh is requested."""
    lower = message.lower().strip()
    force_refresh = any(k in lower for k in _REFRESH_KEYWORDS)

    # Smart multi-word intent checks (handles "upgrade my RAM", "add more RAM", etc.)
    has_ram_noun = any(w in lower for w in ("ram", "memory", "dimm", "sodimm"))
    has_upgrade_verb = any(w in lower for w in ("upgrade", "add", "expand", "more", "slot", "slots", "max", "maximum"))
    if has_ram_noun and has_upgrade_verb:
        return "ram_upgrade", ["get_memory_info", "get_memory_slots", "get_motherboard_info"], force_refresh

    if has_ram_noun and any(w in lower for w in ("difference", "usable", "reserved", "vs")):
        return "ram_difference", ["get_memory_info", "get_memory_slots"], force_refresh

    # Direct match on explicit intent rules
    for intent, keywords, tools in _INTENT_RULES:
        if any(kw in lower for kw in keywords):
            return intent, tools, force_refresh

    # Follow-up resolution when user omits the hardware noun ("Can I upgrade it?", "How many cores?", "What about speed?")
    if last_category:
        if any(w in lower for w in ("upgrade", "expand", "add more", "how much")):
            if last_category in ("memory", "ram"):
                return "ram_upgrade", ["get_memory_info", "get_memory_slots", "get_motherboard_info"], force_refresh
            if last_category == "storage":
                return "storage", ["get_storage_info"], force_refresh
            return "advisor_workload", ["get_hardware_summary"], force_refresh
        if any(p in re.findall(r"[a-z0-9]+", lower) for p in _FOLLOWUP_PRONOUNS) or len(lower.split()) <= 6:
            cat_tools = {
                "cpu": ["get_cpu_info"],
                "memory": ["get_memory_info", "get_memory_slots"],
                "storage": ["get_storage_info"],
                "gpu": ["get_gpu_info"],
                "motherboard": ["get_motherboard_info"],
                "bios": ["get_bios_info"],
                "system": ["get_system_info"],
                "network": ["get_network_hardware_info"],
                "temperature": ["get_temperature_info"],
                "battery": ["get_battery_info"],
                "os": ["get_os_info"],
                "summary": ["get_hardware_summary"],
            }
            if last_category in cat_tools:
                return last_category, cat_tools[last_category], force_refresh

    # Default broad summary so we never answer blindly
    return "summary", ["get_hardware_summary"], force_refresh


def _summarize_parsed_payload(tool_name: str, data: dict[str, Any]) -> str:
    if tool_name == "get_cpu_info":
        return f"CPU: {data.get('model') or 'Unknown'} | {data.get('physical_cores')}C/{data.get('logical_processors')}T | {data.get('architecture')}"
    if tool_name == "get_memory_info":
        return f"RAM: installed={data.get('installed_gb')} GB, usable={data.get('usable_os_gb')} GB, avail={data.get('available_gb')} GB"
    if tool_name == "get_memory_slots":
        return f"Slots: {data.get('populated_slots')}/{data.get('total_slots')} populated, max={data.get('maximum_supported_gb')} GB"
    if tool_name == "get_storage_info":
        return f"Storage: {len(data.get('devices', []))} devices (NVMe={data.get('nvme_count')}, SATA SSD={data.get('sata_ssd_count')}, HDD={data.get('hdd_count')})"
    if tool_name == "get_gpu_info":
        return f"GPUs: {data.get('gpu_count', 0)} detected (discrete={data.get('has_discrete_gpu')})"
    if tool_name == "get_temperature_info":
        return f"Thermals: max={data.get('max_temp_c')}°C, risk={data.get('overheating_risk')}"
    if tool_name == "get_battery_info":
        return f"Battery: present={data.get('present')}, charge={data.get('charge_percent')}%"
    if tool_name == "get_motherboard_info":
        return f"Motherboard: {data.get('manufacturer') or 'Unknown'} {data.get('product_name') or ''}".strip()
    if tool_name == "get_bios_info":
        return f"BIOS: {data.get('vendor') or 'Unknown'} v{data.get('version') or '?'}"
    return f"Collected verified structured schema for {tool_name}"


class HardwareAssistantOrchestrator:
    """Orchestrates multi-turn hardware Q&A across Local Ollama, Cloud OpenAI, and Deterministic modes."""

    def __init__(
        self,
        repo: NexusRepository | None = None,
        registry: ToolRegistry | None = None,
    ) -> None:
        self.repo = repo or NexusRepository()
        self.registry = registry or ToolRegistry(repo=self.repo)

    def _effective_ai_config(self) -> dict[str, Any]:
        settings = get_settings()
        return {
            "ai_mode": self.repo.get_preference("ai_mode", settings.ai_mode),
            "ollama_base_url": self.repo.get_preference("ollama_base_url", settings.ollama_base_url),
            "ollama_model": self.repo.get_preference("ollama_model", settings.ollama_model),
            "cloud_consent_granted": bool(
                self.repo.get_preference("cloud_consent_granted", settings.cloud_consent_granted)
            ),
            "cloud_base_url": self.repo.get_preference("cloud_base_url", settings.cloud_base_url),
            "cloud_api_key": self.repo.get_preference("cloud_api_key", settings.cloud_api_key),
            "cloud_model": self.repo.get_preference("cloud_model", settings.cloud_model),
        }

    async def handle_message(
        self,
        message: str,
        conversation_id: str | None = None,
        refresh_hardware: bool = False,
        on_progress: ProgressCallback | None = None,
    ) -> ChatResponse:
        cfg = self._effective_ai_config()
        ai_mode = cfg["ai_mode"]

        if conversation_id:
            conv = self.repo.get_conversation_raw(conversation_id)
            if not conv:
                conversation_id = self.repo.create_conversation(title=message[:60], ai_mode=ai_mode)
                conv = self.repo.get_conversation_raw(conversation_id)
        else:
            conversation_id = self.repo.create_conversation(title=message[:60], ai_mode=ai_mode)
            conv = self.repo.get_conversation_raw(conversation_id)

        assert conv is not None
        hw_context: dict[str, Any] = json.loads(conv.get("hardware_context_json") or "{}")
        cached_categories: list[str] = json.loads(conv.get("cached_categories_json") or "[]")
        last_category: str | None = hw_context.get("_last_category")

        # Save user message immediately
        self.repo.add_message(conversation_id=conversation_id, role="user", content=message)

        traces: list[ToolTraceStep] = []
        warnings: list[str] = []
        sources_used: list[str] = []
        tools_invoked: list[str] = []
        data_transmitted_externally = False
        model_used = "nexus-deterministic-v1"

        async def _emit(step: ToolTraceStep) -> None:
            traces.append(step)
            if on_progress:
                await on_progress(step)

        intent, planned_tools, text_refresh = _detect_intent_and_tools(message, last_category=last_category)
        should_refresh = refresh_hardware or text_refresh or (intent == "temperature")
        active_category = _extract_primary_category(planned_tools)

        await _emit(
            ToolTraceStep(
                stage="understanding",
                label="Understanding question",
                detail=f"Intent='{intent}', category='{active_category}', follow_up_prev='{last_category or 'none'}'",
            )
        )

        # Build conversation history for LLM context
        conv_detail = self.repo.get_conversation_detail(conversation_id)
        history_msgs = [
            {"role": m.role, "content": m.content}
            for m in (conv_detail.messages[:-1] if conv_detail else [])[-8:]
            if m.role in ("user", "assistant")
        ]

        llm_answer: str | None = None

        if ai_mode == "cloud":
            if not cfg["cloud_consent_granted"]:
                warnings.append(
                    "Cloud AI mode is selected, but explicit user privacy consent has NOT been granted. "
                    "External transmission was blocked; answering locally via deterministic grounded engine."
                )
            elif not cfg["cloud_api_key"]:
                warnings.append(
                    "Cloud AI mode is selected, but no Cloud API key is configured. "
                    "Answering locally via deterministic grounded engine."
                )
            else:
                try:
                    llm_answer, tools_invoked, sources_used, data_transmitted_externally = await self._run_llm_tool_loop(
                        provider="cloud",
                        cfg=cfg,
                        user_message=message,
                        history=history_msgs,
                        hw_context=hw_context,
                        conversation_id=conversation_id,
                        should_refresh=should_refresh,
                        emit=_emit,
                        warnings=warnings,
                    )
                    model_used = f"cloud:{cfg['cloud_model']}"
                except ProviderError as exc:
                    warnings.append(f"{exc} Falling back to local deterministic grounded engine.")

        elif ai_mode == "local":
            client = OllamaClient(cfg["ollama_base_url"], cfg["ollama_model"])
            ok, avail_models = await client.check_status()
            if ok and avail_models:
                try:
                    llm_answer, tools_invoked, sources_used, _ = await self._run_llm_tool_loop(
                        provider="ollama",
                        cfg=cfg,
                        user_message=message,
                        history=history_msgs,
                        hw_context=hw_context,
                        conversation_id=conversation_id,
                        should_refresh=should_refresh,
                        emit=_emit,
                        warnings=warnings,
                    )
                    model_used = f"ollama:{cfg['ollama_model']}"
                except ProviderError as exc:
                    warnings.append(f"{exc} Falling back to NEXUS deterministic grounded engine.")
            else:
                warnings.append(
                    f"Local Ollama daemon not reachable or has no models at {cfg['ollama_base_url']}. "
                    "Using NEXUS local deterministic tool-grounded engine (zero external transmission)."
                )

        # Deterministic execution + grounded synthesis (always runs when ai_mode == 'deterministic' or LLM unavailable)
        if llm_answer is None:
            llm_answer, tools_invoked, sources_used = await self._run_deterministic_pipeline(
                intent=intent,
                planned_tools=planned_tools,
                user_message=message,
                hw_context=hw_context,
                conversation_id=conversation_id,
                should_refresh=should_refresh,
                emit=_emit,
                warnings=warnings,
            )

        # Persist updated conversation context
        hw_context["_last_category"] = active_category
        for t in tools_invoked:
            cat_key = _tool_to_context_key(t)
            if cat_key not in cached_categories:
                cached_categories.append(cat_key)

        now_iso = datetime.now(timezone.utc).isoformat()
        self.repo.update_conversation_context(
            conversation_id=conversation_id,
            title=(conv.get("title") if conv.get("title") != "New Hardware Session" else message[:60]),
            ai_mode=ai_mode,
            hardware_context=hw_context,
            cached_categories=cached_categories,
            last_inspection_at=now_iso,
        )

        follow_ups = self._build_follow_up_suggestions(active_category, intent)
        dedup_sources = list(dict.fromkeys(sources_used))
        dedup_warnings = list(dict.fromkeys(w for w in warnings if w))

        msg_id = self.repo.add_message(
            conversation_id=conversation_id,
            role="assistant",
            content=llm_answer,
            ai_mode=ai_mode,
            model_used=model_used,
            tool_traces=traces,
            sources_used=dedup_sources,
            follow_up_suggestions=follow_ups,
        )

        return ChatResponse(
            conversation_id=conversation_id,
            message_id=msg_id,
            answer=llm_answer,
            ai_mode=ai_mode,
            model_used=model_used,
            data_transmitted_externally=data_transmitted_externally,
            tool_traces=traces,
            tools_invoked=list(dict.fromkeys(tools_invoked)),
            sources_used=dedup_sources,
            follow_up_suggestions=follow_ups,
            warnings=dedup_warnings,
        )

    async def _run_llm_tool_loop(
        self,
        provider: str,
        cfg: dict[str, Any],
        user_message: str,
        history: list[dict[str, Any]],
        hw_context: dict[str, Any],
        conversation_id: str,
        should_refresh: bool,
        emit: ProgressCallback,
        warnings: list[str],
    ) -> tuple[str, list[str], list[str], bool]:
        """Execute a bounded tool-calling loop with Ollama or Cloud OpenAI."""
        tool_schemas = self.registry.openai_tool_schemas()
        cached_summary_hint = {k: v for k, v in hw_context.items() if not k.startswith("_")}
        context_note = (
            f"Previously inspected session context (JSON): {json.dumps(cached_summary_hint)[:4000]}"
            if cached_summary_hint and not should_refresh
            else "No prior cached hardware context for this session; call inspection tools as needed."
        )

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": f"{SYSTEM_PROMPT}\n\n{context_note}"},
            *history,
            {"role": "user", "content": user_message},
        ]

        tools_invoked: list[str] = []
        sources_used: list[str] = []
        transmitted = provider == "cloud"

        for _ in range(4):
            if provider == "ollama":
                client = OllamaClient(cfg["ollama_base_url"], cfg["ollama_model"])
                raw_resp = await client.chat_with_tools(messages, tool_schemas)
                msg = raw_resp.get("message", {})
                tool_calls = msg.get("tool_calls") or []
                content = (msg.get("content") or "").strip()
            else:
                cloud = CloudOpenAIClient(cfg["cloud_base_url"], cfg["cloud_api_key"], cfg["cloud_model"])
                raw_resp = await cloud.chat_with_tools(
                    messages,
                    tool_schemas,
                    consent_granted=bool(cfg["cloud_consent_granted"]),
                )
                choices = raw_resp.get("choices") or []
                if not choices:
                    raise ProviderError("Cloud LLM returned empty choices.")
                msg = choices[0].get("message", {})
                tool_calls = msg.get("tool_calls") or []
                content = (msg.get("content") or "").strip()

            if not tool_calls:
                if not content:
                    raise ProviderError(f"{provider} returned an empty response.")
                await emit(
                    ToolTraceStep(
                        stage="generating",
                        label="Generating verified answer",
                        detail=f"Synthesized grounded answer via {provider}.",
                    )
                )
                return content, tools_invoked, sources_used, transmitted

            messages.append(msg)
            for tc in tool_calls:
                fn = tc.get("function", {})
                t_name = str(fn.get("name", ""))
                t_args = parse_tool_arguments(fn.get("arguments"))
                if should_refresh and "refresh" not in t_args:
                    t_args["refresh"] = True

                await emit(
                    ToolTraceStep(
                        stage="selecting_tool",
                        label=f"Selecting tool: {t_name}",
                        tool_name=t_name,
                    )
                )
                await emit(
                    ToolTraceStep(
                        stage="inspecting",
                        label=f"Inspecting hardware via {t_name}",
                        tool_name=t_name,
                    )
                )
                result = self.registry.execute_tool(
                    tool_name=t_name,
                    arguments=t_args,
                    conversation_id=conversation_id,
                )

                if result.status == "rejected":
                    await emit(
                        ToolTraceStep(
                            stage="rejected",
                            label=f"Blocked unauthorized tool call: {t_name}",
                            tool_name=t_name,
                            status="blocked",
                            detail=result.error_message,
                        )
                    )
                else:
                    tools_invoked.append(t_name)
                    if result.source:
                        sources_used.append(result.source)
                    warnings.extend(result.warnings)
                    hw_context[_tool_to_context_key(t_name)] = result.data
                    await emit(
                        ToolTraceStep(
                            stage="parsing",
                            label=f"Parsed structured output from {t_name}",
                            tool_name=t_name,
                            status="completed" if result.status == "success" else "partial",
                            duration_ms=result.duration_ms,
                            source=result.source,
                            detail=_summarize_parsed_payload(t_name, result.data),
                            parsed_data=result.data,
                        )
                    )
                    await emit(
                        ToolTraceStep(
                            stage="validating",
                            label=f"Validated schema & evidence ({result.status})",
                            tool_name=t_name,
                            status="completed" if result.status == "success" else "partial",
                            source=result.source,
                        )
                    )

                tool_msg: dict[str, Any] = {
                    "role": "tool",
                    "content": json.dumps(result.model_dump(), default=str)[:14000],
                }
                if tc.get("id"):
                    tool_msg["tool_call_id"] = tc["id"]
                if provider == "ollama":
                    tool_msg["name"] = t_name
                messages.append(tool_msg)

        raise ProviderError(f"{provider} exceeded maximum tool-calling iterations without a final response.")

    async def _run_deterministic_pipeline(
        self,
        intent: str,
        planned_tools: list[str],
        user_message: str,
        hw_context: dict[str, Any],
        conversation_id: str,
        should_refresh: bool,
        emit: ProgressCallback,
        warnings: list[str],
    ) -> tuple[str, list[str], list[str]]:
        """Execute allowlisted tools (or reuse valid session cache) and synthesize strictly grounded prose."""
        tools_invoked: list[str] = []
        sources_used: list[str] = []
        results: dict[str, dict[str, Any]] = {}

        for t_name in planned_tools:
            ctx_key = _tool_to_context_key(t_name)
            await emit(
                ToolTraceStep(
                    stage="selecting_tool",
                    label=f"Selecting tool: {t_name}",
                    tool_name=t_name,
                )
            )

            cached_ctx = hw_context.get(ctx_key)
            if cached_ctx and not should_refresh:
                results[t_name] = cached_ctx
                meta = cached_ctx.get("metadata") or {}
                if meta.get("source"):
                    sources_used.append(meta["source"])
                await emit(
                    ToolTraceStep(
                        stage="validating",
                        label=f"Reused verified session context for {t_name}",
                        tool_name=t_name,
                        source=meta.get("source"),
                        detail=_summarize_parsed_payload(t_name, cached_ctx),
                        parsed_data=cached_ctx,
                    )
                )
                continue

            await emit(
                ToolTraceStep(
                    stage="inspecting",
                    label=f"Inspecting hardware via {t_name}",
                    tool_name=t_name,
                )
            )
            res: ToolResult = self.registry.execute_tool(
                tool_name=t_name,
                arguments={"refresh": should_refresh},
                conversation_id=conversation_id,
            )
            tools_invoked.append(t_name)
            if res.source:
                sources_used.append(res.source)
            warnings.extend(res.warnings)
            results[t_name] = res.data
            hw_context[ctx_key] = res.data

            await emit(
                ToolTraceStep(
                    stage="parsing",
                    label=f"Parsed structured output from {t_name}",
                    tool_name=t_name,
                    status="completed" if res.status == "success" else ("partial" if res.status == "partial" else "failed"),
                    duration_ms=res.duration_ms,
                    source=res.source,
                    detail=_summarize_parsed_payload(t_name, res.data),
                    parsed_data=res.data,
                )
            )
            await emit(
                ToolTraceStep(
                    stage="validating",
                    label=f"Validated schema & confidence ({res.status})",
                    tool_name=t_name,
                    status="completed" if res.status == "success" else "partial",
                    source=res.source,
                )
            )

        await emit(
            ToolTraceStep(
                stage="generating",
                label="Generating verified answer",
                detail="Synthesizing strictly grounded response from validated JSON.",
            )
        )

        answer = self._synthesize_grounded_answer(intent, user_message, results)
        return answer, tools_invoked, sources_used

    def _synthesize_grounded_answer(
        self,
        intent: str,
        user_message: str,
        results: dict[str, dict[str, Any]],
    ) -> str:
        lower = user_message.lower()

        if intent in ("ram_upgrade", "ram_difference", "memory"):
            mem = results.get("get_memory_info") or {}
            slots = results.get("get_memory_slots") or {}
            mobo = results.get("get_motherboard_info") or {}

            installed = mem.get("installed_gb")
            usable = mem.get("usable_os_gb")
            avail = mem.get("available_gb")
            used = mem.get("used_gb")
            mem_type = mem.get("memory_type")
            speed = mem.get("speed_mt_s")
            src = (mem.get("metadata") or {}).get("source") or "system memory probe"

            lines: list[str] = []
            if intent == "ram_difference":
                if installed is not None and usable is not None:
                    diff = round(max(0.0, installed - usable), 2)
                    lines.append(
                        f"**Installed vs. Usable RAM**: Your machine has **{installed} GB** of physical RAM installed (SMBIOS), "
                        f"of which **{usable} GB** is usable by the OS (`{src}`). The remaining ~**{diff} GB** is reserved by firmware, "
                        "integrated graphics apertures, or ACPI/MMIO regions."
                    )
                elif usable is not None:
                    lines.append(
                        f"**Installed vs. Usable RAM**: The OS reports **{usable} GB** of usable RAM (`{src}`), with **{avail} GB** currently available. "
                        "Physical DIMM installed capacity (SMBIOS) could not be read without `dmidecode` access, so the exact firmware-reserved delta cannot be computed."
                    )
                else:
                    lines.append("Memory figures are currently unavailable from the inspected interfaces.")
                lines.append(
                    "In general, **installed RAM** is the physical capacity of your DIMM/soldered modules, while **usable RAM** "
                    "is what remains addressable by the Linux kernel after hardware and firmware reservations."
                )
                return "\n\n".join(lines)

            if installed is not None:
                lines.append(
                    f"Your system has **{installed} GB** of installed physical RAM, with **{usable} GB** usable by the OS "
                    f"and **{avail} GB** currently available ({used} GB in use). Source: `{src}`."
                )
            elif usable is not None:
                lines.append(
                    f"Your operating system reports **{usable} GB** of usable RAM, with **{avail} GB** currently available "
                    f"({used} GB in use; swap total: {mem.get('swap_total_gb')} GB). Source: `{src}`."
                )

            if mem_type or speed:
                lines.append(
                    f"Detected memory module specification: **{mem_type or 'Type unknown'}**"
                    f"{f' running at **{speed} MT/s**' if speed else ''}."
                )

            dmi_ok = bool(slots.get("dmi_accessible"))
            total_slots = slots.get("total_slots")
            pop_slots = slots.get("populated_slots")
            empty_slots = slots.get("empty_slots")
            max_cap = slots.get("maximum_supported_gb")

            if dmi_ok and total_slots is not None:
                slot_line = (
                    f"SMBIOS (`dmidecode`) reports **{total_slots}** memory slot(s): "
                    f"**{pop_slots}** populated and **{empty_slots}** empty."
                )
                if max_cap is not None:
                    slot_line += f" The platform SMBIOS table reports a maximum capacity of **{max_cap} GB**."
                    if empty_slots and empty_slots > 0 and (installed or usable):
                        base = installed or usable or 0
                        headroom = max(0.0, round(max_cap - base, 1))
                        slot_line += (
                            f" With {empty_slots} open slot(s), you may have up to ~**{headroom} GB** of expansion headroom "
                            "(verify your OEM motherboard datasheet to confirm modules are socketed rather than soldered)."
                        )
                else:
                    slot_line += (
                        " However, the motherboard's **maximum supported capacity could not be independently verified** "
                        "from SMBIOS—check your manufacturer's documentation before purchasing an upgrade."
                    )
                lines.append(slot_line)
            else:
                board_label = " ".join(filter(None, [mobo.get("manufacturer"), mobo.get("product_name")]))
                board_note = f" on **{board_label}**" if board_label else ""
                lines.append(
                    f"**Upgrade & Slot Limitation**: Physical DIMM slot count, empty slots, and maximum supported RAM{board_note} "
                    "could not be verified because `dmidecode` is unavailable or lacks read permissions on this host. "
                    "I cannot confirm upgrade headroom without SMBIOS Type 16/17 access or the OEM datasheet."
                )
                if slots.get("permission_guidance"):
                    lines.append(f"_{slots['permission_guidance']}_")

            return "\n\n".join(lines)

        if intent == "cpu":
            cpu = results.get("get_cpu_info") or {}
            src = (cpu.get("metadata") or {}).get("source") or "CPU telemetry"
            model = cpu.get("model")
            vendor = cpu.get("manufacturer")
            arch = cpu.get("architecture")
            phys = cpu.get("physical_cores")
            logi = cpu.get("logical_processors")
            cur_mhz = cpu.get("current_frequency_mhz")
            max_mhz = cpu.get("max_frequency_mhz")
            virt = cpu.get("virtualization")
            util = cpu.get("utilization_percent")

            parts = []
            if model:
                parts.append(f"Your system is powered by a **{vendor or ''} {model}** processor (`{arch or 'unknown arch'}`).".replace("  ", " "))
            else:
                parts.append(
                    f"CPU topology reports **{phys or '?'} physical core(s)** and **{logi or '?'} logical processor(s)** "
                    f"on **{arch or 'unknown'}** architecture (exact processor model string was not exposed by `{src}`)."
                )
            parts.append(
                f"- **Cores / Threads**: {phys if phys is not None else 'Unavailable'} physical cores, "
                f"{logi if logi is not None else 'Unavailable'} logical processors\n"
                f"- **Clock Speed**: Current {f'{cur_mhz} MHz' if cur_mhz else 'Unavailable'}"
                f"{f' (Max boost/base: {max_mhz} MHz)' if max_mhz else ''}\n"
                f"- **Live Utilization**: {f'{util}%' if util is not None else 'Unavailable'}\n"
                f"- **Virtualization**: {virt or 'Not reported'}\n"
                f"- **Verified Source**: `{src}`"
            )
            return "\n\n".join(parts)

        if intent == "storage":
            st = results.get("get_storage_info") or {}
            src = (st.get("metadata") or {}).get("source") or "storage probe"
            devs = st.get("devices") or []
            if not devs:
                return f"No storage devices could be inspected (`{src}`)."
            lines = [
                f"Detected **{len(devs)}** storage device entry/entries "
                f"(NVMe SSDs: **{st.get('nvme_count', 0)}**, SATA SSDs: **{st.get('sata_ssd_count', 0)}**, "
                f"HDDs: **{st.get('hdd_count', 0)}**; mounted free space: **{st.get('free_mounted_gb')} GB** of **{st.get('total_mounted_gb')} GB**). "
                f"Source: `{src}`."
            ]
            for d in devs:
                lines.append(
                    f"- **{d.get('device_path') or d.get('name')}**: {d.get('model') or 'Model unavailable'} | "
                    f"Type: **{d.get('media_type')}** | Transport: `{d.get('transport') or 'unknown'}` | "
                    f"Capacity: {d.get('capacity_gb')} GB"
                )
                for p in d.get("partitions") or []:
                    lines.append(
                        f"  - Partition `{p.get('mountpoint') or p.get('name')}` ({p.get('filesystem') or '?'}): "
                        f"{p.get('used_gb') or '?'} / {p.get('size_gb') or '?'} GB used ({p.get('free_gb') or '?'} GB free)"
                    )
            if st.get("metadata", {}).get("warnings"):
                lines.append(f"_Note: {st['metadata']['warnings'][0]}_")
            return "\n\n".join(lines)

        if intent == "gpu":
            gpu = results.get("get_gpu_info") or {}
            src = (gpu.get("metadata") or {}).get("source") or "GPU probe"
            gpus = gpu.get("gpus") or []
            if not gpus:
                reason = (gpu.get("metadata") or {}).get("unavailable_reason") or "No Linux GPU inspection utility returned device records."
                return f"**GPU Unavailable**: {reason} Checked: {', '.join((gpu.get('metadata') or {}).get('sources_checked', []))}."
            lines = [f"Detected **{len(gpus)}** GPU(s) via `{src}`:"]
            for g in gpus:
                vram_txt = f"{g['vram_total_mb']} MB dedicated VRAM" if g.get("vram_total_mb") is not None else (g.get("vram_note") or "Dedicated VRAM unavailable")
                lines.append(
                    f"- **{g.get('manufacturer') or ''} {g.get('model') or 'Unknown GPU'}** (`{g.get('classification')}`)\n"
                    f"  - Driver: `{g.get('driver') or 'unknown'}` | VRAM: {vram_txt}"
                    + (f" | Temp: {g['temperature_c']}°C | Util: {g.get('utilization_percent')}%" if g.get("temperature_c") is not None else "")
                )
            return "\n\n".join(lines)

        if intent == "motherboard":
            mobo = results.get("get_motherboard_info") or {}
            src = (mobo.get("metadata") or {}).get("source") or "DMI"
            if mobo.get("manufacturer") or mobo.get("product_name"):
                return (
                    f"Motherboard: **{mobo.get('manufacturer') or 'Unknown'} {mobo.get('product_name') or ''}** "
                    f"(version: `{mobo.get('version') or 'N/A'}`, serial redacted for privacy: `{mobo.get('serial_redacted')}`). "
                    f"Source: `{src}`."
                )
            return (mobo.get("metadata") or {}).get("unavailable_reason") or "Motherboard DMI attributes are unavailable on this host."

        if intent == "bios":
            bios = results.get("get_bios_info") or {}
            src = (bios.get("metadata") or {}).get("source") or "DMI"
            if bios.get("vendor") or bios.get("version"):
                return (
                    f"BIOS / Firmware: **{bios.get('vendor') or 'Unknown'}** version **{bios.get('version') or 'Unknown'}** "
                    f"(release date: {bios.get('release_date') or 'unknown'}, UEFI boot: `{bios.get('uefi_boot')}`). "
                    f"Source: `{src}`."
                )
            return (bios.get("metadata") or {}).get("unavailable_reason") or "BIOS/UEFI DMI attributes are unavailable on this host."

        if intent == "temperature":
            temp = results.get("get_temperature_info") or {}
            sensors = temp.get("sensors") or []
            if not sensors:
                reason = (temp.get("metadata") or {}).get("unavailable_reason") or "No thermal sensors exposed."
                return f"**Thermal Sensors Unavailable**: {reason} NEXUS never fabricates temperature readings."
            max_t = temp.get("max_temp_c")
            risk = temp.get("overheating_risk")
            verdict = "System temperatures appear normal." if risk == "none" else f"Thermal risk is **{risk}** (peak {max_t}°C)."
            lines = [f"{verdict} Peak sensor reading: **{max_t}°C** (`{(temp.get('metadata') or {}).get('source')}`)."]
            for s in sensors[:8]:
                lines.append(f"- {s['label']}: **{s['current_c']}°C** (status: `{s['status']}`)")
            return "\n\n".join(lines)

        if intent == "battery":
            bat = results.get("get_battery_info") or {}
            if not bat.get("present"):
                return "No battery hardware was detected on this system (desktop, VM, or `/sys/class/power_supply` absent)."
            health_txt = f"{bat.get('health_percent')}%" if bat.get("health_percent") is not None else "Unavailable"
            cycle_txt = bat.get("cycle_count") if bat.get("cycle_count") is not None else "Unavailable"
            return (
                f"Battery **{bat.get('name') or 'Primary'}**: **{bat.get('charge_percent')}%** ({bat.get('status') or 'unknown'}, "
                f"AC plugged in: `{bat.get('plugged_in')}`). "
                f"Health: {health_txt}, "
                f"Cycle count: {cycle_txt}."
            )

        if intent == "network":
            net = results.get("get_network_hardware_info") or {}
            ifaces = [i for i in (net.get("interfaces") or []) if i.get("interface_type") != "loopback"]
            lines = [f"Detected **{len(ifaces)}** non-loopback network interface(s):"]
            for i in ifaces[:8]:
                speed_txt = f", {i['speed_mbps']} Mbps" if i.get("speed_mbps") else ""
                drv_txt = f", driver={i['driver']}" if i.get("driver") else ""
                lines.append(
                    f"- **{i['name']}** (`{i['interface_type']}`): {'UP' if i.get('is_up') else 'DOWN'}"
                    f"{speed_txt}{drv_txt}"
                )
            if net.get("pci_controllers"):
                lines.append("PCI controllers: " + ", ".join(net["pci_controllers"]))
            return "\n\n".join(lines)

        if intent in ("os", "system"):
            os_info = results.get("get_os_info") or {}
            sys_info = results.get("get_system_info") or {}
            parts = []
            if os_info:
                parts.append(
                    f"OS: **{os_info.get('distribution') or os_info.get('os_family')}** "
                    f"(kernel `{os_info.get('kernel_release')}`, arch `{os_info.get('architecture')}`)."
                )
            if sys_info:
                parts.append(
                    f"Host: **{sys_info.get('hostname')}** | Vendor/Model: "
                    f"**{sys_info.get('system_vendor') or 'Unknown'} {sys_info.get('product_name') or ''}** | "
                    f"Uptime: **{sys_info.get('uptime_human')}**"
                )
            return "\n\n".join(parts) or "System details collected."

        if intent == "advisor_workload" and "get_hardware_summary" in results:
            summary_obj = HardwareSummary(**results["get_hardware_summary"])
            report: HardwareAdvisorReport = build_advisor_report(summary_obj)
            lines = [f"**Primary Bottleneck**: {report.primary_bottleneck}"]
            if "llm" in lower or "ollama" in lower or "machine learning" in lower:
                for w in report.workloads:
                    lines.append(
                        f"### {w.workload} — `{w.suitability.upper()}`\n{w.summary}\n"
                        + "\n".join(f"- Evidence: {e}" for e in w.evidence)
                        + (("\n- Bottlenecks: " + ", ".join(w.bottlenecks)) if w.bottlenecks else "")
                    )
            else:
                for u in report.upgrades:
                    lines.append(
                        f"### {u.title} (Confidence: `{u.compatibility_confidence}`)\n"
                        f"- Current: {u.current_configuration}\n"
                        f"- Assessment: {u.potential_upgrade}"
                        + (f"\n- Missing info: {'; '.join(u.missing_information)}" if u.missing_information else "")
                    )
            lines.append(f"_{report.disclaimer}_")
            return "\n\n".join(lines)

        # Fallback: full summary synthesis
        raw_sum = results.get("get_hardware_summary") or {}
        os_d = raw_sum.get("os") or {}
        cpu_d = raw_sum.get("cpu") or {}
        mem_d = raw_sum.get("memory") or {}
        st_d = raw_sum.get("storage") or {}
        gpu_d = raw_sum.get("gpu") or {}
        temp_d = raw_sum.get("temperature") or {}

        temp_summary = (
            f"{temp_d.get('max_temp_c')}°C ({temp_d.get('overheating_risk')})"
            if temp_d.get("max_temp_c") is not None
            else "Sensors unavailable"
        )
        gpu_summary = ", ".join(g.get("model") or "Unknown" for g in (gpu_d.get("gpus") or [])) or "Unavailable on current host interfaces"
        mem_label = "installed" if mem_d.get("installed_gb") else "OS-usable"

        return (
            f"### Inspected System Hardware Summary\n"
            f"- **OS & Arch**: {os_d.get('distribution') or os_d.get('os_family')} (`{os_d.get('architecture')}`)\n"
            f"- **CPU**: {cpu_d.get('model') or 'Model unavailable'} ({cpu_d.get('physical_cores')} physical / {cpu_d.get('logical_processors')} logical cores)\n"
            f"- **Memory**: {mem_d.get('installed_gb') or mem_d.get('usable_os_gb')} GB "
            f"({mem_label}), {mem_d.get('available_gb')} GB available\n"
            f"- **Storage**: {len(st_d.get('devices') or [])} device(s), {st_d.get('free_mounted_gb')} GB free of {st_d.get('total_mounted_gb')} GB mounted\n"
            f"- **GPU**: {gpu_summary}\n"
            f"- **Thermals**: {temp_summary}"
        )

    def _build_follow_up_suggestions(self, category: str, intent: str) -> list[str]:
        suggestions = {
            "memory": [
                "Can I upgrade my RAM, and how much?",
                "What is the difference between installed RAM and usable RAM?",
                "What about the GPU?",
            ],
            "cpu": [
                "How many cores and threads does it have?",
                "Is my system overheating?",
                "Can I run local LLMs on this machine?",
            ],
            "storage": [
                "Can I upgrade my SSD?",
                "How much RAM do I have?",
                "What is my system bottleneck?",
            ],
            "gpu": [
                "Can I run local LLMs on this machine?",
                "Is my laptop suitable for machine learning?",
                "What hardware upgrades would improve performance?",
            ],
            "temperature": [
                "What processor do I have?",
                "How is my battery health?",
                "What is my system bottleneck?",
            ],
        }
        if intent == "ram_upgrade":
            return [
                "What is the difference between installed RAM and usable RAM?",
                "What about the GPU?",
                "Is my SSD NVMe or SATA?",
            ]
        return suggestions.get(
            category,
            [
                "Can I upgrade my RAM, and how much?",
                "Is my SSD NVMe or SATA?",
                "Can I run local LLMs on this machine?",
            ],
        )
