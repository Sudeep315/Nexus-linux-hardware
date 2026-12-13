"""Strict 13-tool allowlisted hardware inspection registry for LLM function calling."""

from __future__ import annotations

import logging
import time
from typing import Any, Callable

from pydantic import BaseModel, ConfigDict

from app.core.cache import get_hardware_cache
from app.core.config import get_settings
from app.database.repository import NexusRepository
from app.hardware.aggregator import get_hardware_summary
from app.hardware.capabilities import detect_capabilities
from app.hardware.cpu_service import inspect_cpu
from app.hardware.dmi_service import inspect_bios, inspect_motherboard, inspect_system
from app.hardware.gpu_service import inspect_gpu
from app.hardware.memory_service import inspect_memory, inspect_memory_slots
from app.hardware.network_os_service import inspect_network_hardware, inspect_os
from app.hardware.sensor_service import inspect_battery, inspect_temperatures
from app.hardware.storage_service import inspect_storage
from app.schemas.tools import ToolResult, ToolSpec
from app.security.allowlist import SecurityViolationError, validate_no_shell_injection
from app.security.executor import SafeCommandExecutor

logger = logging.getLogger("nexus.tools.registry")


class BaseRefreshArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    refresh: bool = False


class MemoryInfoArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    include_slots: bool = True
    refresh: bool = False


class MemorySlotsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    include_empty_slots: bool = True
    refresh: bool = False


class StorageInfoArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    include_partitions: bool = True
    refresh: bool = False


class _RegisteredTool:
    def __init__(
        self,
        spec: ToolSpec,
        args_model: type[BaseModel],
        handler: Callable[[BaseModel, SafeCommandExecutor], BaseModel],
    ) -> None:
        self.spec = spec
        self.args_model = args_model
        self.handler = handler


def _build_registry() -> dict[str, _RegisteredTool]:
    def _cpu(args: BaseRefreshArgs, runner: SafeCommandExecutor) -> BaseModel:
        return inspect_cpu(runner)

    def _mem(args: MemoryInfoArgs, runner: SafeCommandExecutor) -> BaseModel:
        return inspect_memory(runner, include_slots=args.include_slots)

    def _slots(args: MemorySlotsArgs, runner: SafeCommandExecutor) -> BaseModel:
        res = inspect_memory_slots(runner)
        if not args.include_empty_slots:
            res = res.model_copy(update={"slots": [s for s in res.slots if s.populated]})
        return res

    def _storage(args: StorageInfoArgs, runner: SafeCommandExecutor) -> BaseModel:
        return inspect_storage(runner, include_partitions=args.include_partitions)

    def _gpu(args: BaseRefreshArgs, runner: SafeCommandExecutor) -> BaseModel:
        return inspect_gpu(runner)

    def _mobo(args: BaseRefreshArgs, runner: SafeCommandExecutor) -> BaseModel:
        return inspect_motherboard(runner)

    def _bios(args: BaseRefreshArgs, runner: SafeCommandExecutor) -> BaseModel:
        return inspect_bios(runner)

    def _sys(args: BaseRefreshArgs, runner: SafeCommandExecutor) -> BaseModel:
        return inspect_system(runner)

    def _net(args: BaseRefreshArgs, runner: SafeCommandExecutor) -> BaseModel:
        return inspect_network_hardware(runner)

    def _temp(args: BaseRefreshArgs, runner: SafeCommandExecutor) -> BaseModel:
        return inspect_temperatures(runner)

    def _bat(args: BaseRefreshArgs, runner: SafeCommandExecutor) -> BaseModel:
        return inspect_battery()

    def _os(args: BaseRefreshArgs, runner: SafeCommandExecutor) -> BaseModel:
        return inspect_os()

    def _summary(args: BaseRefreshArgs, runner: SafeCommandExecutor) -> BaseModel:
        return get_hardware_summary(refresh=args.refresh)

    refresh_schema = {
        "type": "object",
        "properties": {
            "refresh": {"type": "boolean", "description": "Bypass short-lived cache and re-inspect hardware."}
        },
        "required": [],
    }

    specs = [
        _RegisteredTool(
            ToolSpec(
                name="get_cpu_info",
                description="Inspect CPU vendor, model, architecture, physical/logical cores, frequency, virtualization, cache, and utilization.",
                category="cpu",
                permission_level="unprivileged",
                executable="/usr/bin/lscpu",
                fixed_args=["-J"],
                execution_policy="Read-only lscpu, /proc/cpuinfo, and psutil CPU telemetry.",
                parameters_schema=refresh_schema,
            ),
            BaseRefreshArgs,
            _cpu,
        ),
        _RegisteredTool(
            ToolSpec(
                name="get_memory_info",
                description="Inspect installed RAM, OS-usable RAM, available/used/free memory, swap, memory type, and speed.",
                category="memory",
                permission_level="mixed",
                executable="/usr/bin/free",
                fixed_args=["-b"],
                execution_policy="Read-only free -b, /proc/meminfo, psutil, and optional dmidecode.",
                parameters_schema={
                    "type": "object",
                    "properties": {
                        "include_slots": {"type": "boolean", "description": "Also inspect physical DIMM slot topology if permitted."},
                        "refresh": {"type": "boolean", "description": "Bypass short-lived cache."},
                    },
                    "required": [],
                },
            ),
            MemoryInfoArgs,
            _mem,
        ),
        _RegisteredTool(
            ToolSpec(
                name="get_memory_slots",
                description="Inspect physical DIMM slots, populated vs empty slots, module sizes, speeds, and SMBIOS maximum supported RAM capacity.",
                category="memory",
                permission_level="optional_sudo",
                executable="/usr/sbin/dmidecode",
                fixed_args=["-t", "memory"],
                execution_policy="Read-only SMBIOS Type 16/17 via dmidecode (requires root or scoped NOPASSWD sudoers).",
                parameters_schema={
                    "type": "object",
                    "properties": {
                        "include_empty_slots": {"type": "boolean", "description": "Include empty DIMM slots in output."},
                        "refresh": {"type": "boolean", "description": "Bypass short-lived cache."},
                    },
                    "required": [],
                },
            ),
            MemorySlotsArgs,
            _slots,
        ),
        _RegisteredTool(
            ToolSpec(
                name="get_storage_info",
                description="Inspect physical storage drives, NVMe vs SATA vs HDD classification, capacity, filesystems, and mountpoint usage.",
                category="storage",
                permission_level="unprivileged",
                executable="/usr/bin/lsblk",
                fixed_args=["-J", "-b", "-o", "NAME,KNAME,PATH,SIZE,TYPE,MOUNTPOINT,FSTYPE,MODEL,ROTA,TRAN,RM,VENDOR"],
                execution_policy="Read-only lsblk -J, df -B1, and psutil disk partitions.",
                parameters_schema={
                    "type": "object",
                    "properties": {
                        "include_partitions": {"type": "boolean", "description": "Include partition details under each physical disk."},
                        "refresh": {"type": "boolean", "description": "Bypass short-lived cache."},
                    },
                    "required": [],
                },
            ),
            StorageInfoArgs,
            _storage,
        ),
        _RegisteredTool(
            ToolSpec(
                name="get_gpu_info",
                description="Inspect integrated and discrete GPUs, PCI devices, kernel drivers, dedicated VRAM, utilization, and GPU temperatures.",
                category="gpu",
                permission_level="unprivileged",
                executable="/usr/bin/lspci",
                fixed_args=["-vmm", "-nn"],
                execution_policy="Read-only lspci, /sys/class/drm, and optional nvidia-smi query.",
                parameters_schema=refresh_schema,
            ),
            BaseRefreshArgs,
            _gpu,
        ),
        _RegisteredTool(
            ToolSpec(
                name="get_motherboard_info",
                description="Inspect motherboard vendor, product name, and version with serial number redaction.",
                category="motherboard",
                permission_level="mixed",
                executable="/sys/class/dmi/id",
                fixed_args=[],
                execution_policy="Read-only /sys/class/dmi/id sysfs files with optional dmidecode -t baseboard fallback.",
                parameters_schema=refresh_schema,
            ),
            BaseRefreshArgs,
            _mobo,
        ),
        _RegisteredTool(
            ToolSpec(
                name="get_bios_info",
                description="Inspect BIOS/UEFI vendor, version, release date, and EFI boot status.",
                category="bios",
                permission_level="mixed",
                executable="/sys/class/dmi/id",
                fixed_args=[],
                execution_policy="Read-only /sys/class/dmi/id & /sys/firmware/efi with optional dmidecode -t bios fallback.",
                parameters_schema=refresh_schema,
            ),
            BaseRefreshArgs,
            _bios,
        ),
        _RegisteredTool(
            ToolSpec(
                name="get_system_info",
                description="Inspect system vendor, laptop/desktop model, uptime, boot time, and VM/hypervisor detection.",
                category="system",
                permission_level="unprivileged",
                executable="/sys/class/dmi/id",
                fixed_args=[],
                execution_policy="Read-only /sys/class/dmi/id and psutil boot/uptime metrics.",
                parameters_schema=refresh_schema,
            ),
            BaseRefreshArgs,
            _sys,
        ),
        _RegisteredTool(
            ToolSpec(
                name="get_network_hardware_info",
                description="Inspect Wi-Fi/Ethernet interfaces, link speed, driver bindings, and PCI network controllers.",
                category="network",
                permission_level="unprivileged",
                executable="/sys/class/net",
                fixed_args=[],
                execution_policy="Read-only psutil network interfaces, /sys/class/net, and lspci controllers.",
                parameters_schema=refresh_schema,
            ),
            BaseRefreshArgs,
            _net,
        ),
        _RegisteredTool(
            ToolSpec(
                name="get_temperature_info",
                description="Inspect CPU/system/NVMe thermal sensors and assess overheating risk.",
                category="temperature",
                permission_level="unprivileged",
                executable="/sys/class/thermal",
                fixed_args=[],
                execution_policy="Read-only hwmon/psutil sensors, /sys/class/thermal, and optional sensors -j.",
                parameters_schema=refresh_schema,
            ),
            BaseRefreshArgs,
            _temp,
        ),
        _RegisteredTool(
            ToolSpec(
                name="get_battery_info",
                description="Inspect laptop battery presence, charge percentage, AC status, design vs full capacity, health %, and cycle count.",
                category="battery",
                permission_level="unprivileged",
                executable="/sys/class/power_supply",
                fixed_args=[],
                execution_policy="Read-only /sys/class/power_supply/BAT* and psutil.sensors_battery.",
                parameters_schema=refresh_schema,
            ),
            BaseRefreshArgs,
            _bat,
        ),
        _RegisteredTool(
            ToolSpec(
                name="get_os_info",
                description="Inspect Linux distribution, version, kernel release, architecture, and host OS details.",
                category="os",
                permission_level="unprivileged",
                executable="/etc/os-release",
                fixed_args=[],
                execution_policy="Read-only /etc/os-release and Python platform module.",
                parameters_schema=refresh_schema,
            ),
            BaseRefreshArgs,
            _os,
        ),
        _RegisteredTool(
            ToolSpec(
                name="get_hardware_summary",
                description="Inspect comprehensive hardware inventory across CPU, RAM, slots, storage, GPU, motherboard, BIOS, network, thermals, battery, and OS.",
                category="summary",
                permission_level="mixed",
                executable="multi-source",
                fixed_args=[],
                execution_policy="Aggregates all allowlisted read-only hardware inspection services.",
                parameters_schema=refresh_schema,
            ),
            BaseRefreshArgs,
            _summary,
        ),
    ]
    return {t.spec.name: t for t in specs}


class ToolRegistry:
    """Validates, executes, caches, and logs all allowlisted hardware inspection tools."""

    def __init__(self, repo: NexusRepository | None = None, executor: SafeCommandExecutor | None = None) -> None:
        self._tools = _build_registry()
        self._repo = repo or NexusRepository()
        self._executor = executor or SafeCommandExecutor()

    def list_specs(self) -> list[ToolSpec]:
        caps = detect_capabilities()
        specs: list[ToolSpec] = []
        for t in self._tools.values():
            s = t.spec.model_copy()
            if s.name == "get_memory_slots":
                if not caps.is_linux:
                    s.available_on_host = False
                    s.availability_note = "dmidecode is unavailable on non-Linux hosts."
                elif not (caps.is_root or caps.sudo_dmidecode_allowed):
                    s.available_on_host = False
                    s.availability_note = "Requires root or scoped NOPASSWD sudoers rule for dmidecode."
            specs.append(s)
        return specs

    def openai_tool_schemas(self) -> list[dict[str, Any]]:
        """Return tool definitions formatted for Ollama / OpenAI tool calling."""
        out: list[dict[str, Any]] = []
        for t in self._tools.values():
            out.append(
                {
                    "type": "function",
                    "function": {
                        "name": t.spec.name,
                        "description": t.spec.description,
                        "parameters": t.spec.parameters_schema,
                    },
                }
            )
        return out

    def execute_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
        conversation_id: str | None = None,
    ) -> ToolResult:
        """Validate and safely execute a predefined tool; reject anything outside the allowlist."""
        args_dict = arguments or {}
        start = time.perf_counter()

        try:
            validate_no_shell_injection(tool_name, "tool_name")
            validate_no_shell_injection(args_dict, "arguments")
        except SecurityViolationError as exc:
            self._repo.log_tool_execution(
                tool_name=str(tool_name)[:64],
                arguments=args_dict if isinstance(args_dict, dict) else {},
                status="rejected",
                duration_ms=0.0,
                error_message=str(exc),
                conversation_id=conversation_id,
            )
            return ToolResult(tool_name=str(tool_name), status="rejected", error_message=str(exc))

        if tool_name not in self._tools:
            msg = f"Tool '{tool_name}' is not in the NEXUS predefined tool allowlist."
            logger.warning("Rejected unknown tool call: %s", tool_name)
            self._repo.log_tool_execution(
                tool_name=str(tool_name)[:64],
                arguments=args_dict,
                status="rejected",
                duration_ms=0.0,
                error_message=msg,
                conversation_id=conversation_id,
            )
            return ToolResult(tool_name=tool_name, status="rejected", error_message=msg)

        reg = self._tools[tool_name]
        try:
            parsed_args = reg.args_model(**args_dict)
        except Exception as exc:
            msg = f"Invalid arguments for '{tool_name}': {exc}"
            self._repo.log_tool_execution(
                tool_name=tool_name,
                arguments=args_dict,
                status="rejected",
                duration_ms=0.0,
                error_message=msg,
                conversation_id=conversation_id,
            )
            return ToolResult(tool_name=tool_name, status="rejected", error_message=msg)

        cache = get_hardware_cache()
        settings = get_settings()
        cache_key = f"tool:{tool_name}:{parsed_args.model_dump_json()}"
        refresh = bool(getattr(parsed_args, "refresh", False))

        if not refresh:
            cached_payload = cache.get(cache_key)
            if cached_payload is not None:
                return ToolResult(**cached_payload)

        model_out = reg.handler(parsed_args, self._executor)
        data_dict = model_out.model_dump()
        elapsed = round((time.perf_counter() - start) * 1000.0, 2)

        meta = data_dict.get("metadata") or {}
        raw_status = meta.get("status", "verified")
        mapped_status = {
            "verified": "success",
            "partial": "partial",
            "permission_denied": "permission_denied",
            "unavailable": "unavailable",
            "error": "error",
        }.get(raw_status, "success")

        source = meta.get("source")
        warnings = meta.get("warnings", [])
        error_msg = meta.get("unavailable_reason")

        cmd_desc = f"{reg.spec.executable} {' '.join(reg.spec.fixed_args)}".strip() if reg.spec.executable else None
        self._repo.log_tool_execution(
            tool_name=tool_name,
            arguments=parsed_args.model_dump(),
            status=mapped_status,
            duration_ms=elapsed,
            source=source,
            command_executed=cmd_desc,
            error_message=error_msg,
            conversation_id=conversation_id,
        )
        self._repo.record_inspection_history(
            category=reg.spec.category,
            status=mapped_status,
            summary_text=f"{tool_name} -> {mapped_status} ({source or 'no-source'})",
            duration_ms=elapsed,
            payload=data_dict,
            source=source,
            confidence=meta.get("confidence"),
        )

        result = ToolResult(
            tool_name=tool_name,
            status=mapped_status,
            data=data_dict,
            source=source,
            duration_ms=elapsed,
            warnings=warnings,
            error_message=error_msg,
        )
        cache.set(cache_key, result.model_dump(), ttl_sec=settings.cache_ttl_sec)
        return result
