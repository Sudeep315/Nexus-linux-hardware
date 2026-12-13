"""Memory & DIMM slot inspection service with strict installed-vs-usable distinction."""

from __future__ import annotations

import os
import time
from typing import Any

import psutil

from app.core.config import get_settings
from app.hardware.capabilities import read_text_safe
from app.parsers.memory_parser import parse_dmidecode_memory, parse_free_bytes, parse_proc_meminfo
from app.schemas.hardware import InspectionMetadata, MemoryInfo, MemorySlot, MemorySlotsInfo
from app.security.executor import SafeCommandExecutor


def _query_dmidecode_memory(runner: SafeCommandExecutor) -> tuple[dict[str, Any], list[str], list[str], bool]:
    settings = get_settings()
    warnings: list[str] = []
    missing_perms: list[str] = []
    use_sudo = settings.enable_sudo_dmidecode and os.name == "posix" and (not hasattr(os, "geteuid") or os.geteuid() != 0)

    res = runner.run("dmidecode_memory", use_sudo=use_sudo)
    if res.status == "success":
        parsed = parse_dmidecode_memory(res.stdout)
        return parsed, warnings, missing_perms, True

    if res.status == "permission_denied":
        missing_perms.append("dmidecode requires root or scoped sudoers NOPASSWD permission")
        warnings.append(res.error_message or "Permission denied running dmidecode -t memory.")
    elif res.status == "missing_binary":
        warnings.append("dmidecode binary is not installed; DIMM slot topology unavailable.")
    elif res.error_message:
        warnings.append(res.error_message)

    return {}, warnings, missing_perms, False


def inspect_memory_slots(executor: SafeCommandExecutor | None = None) -> MemorySlotsInfo:
    """Inspect physical DIMM slots and reported motherboard maximum memory capacity."""
    start = time.perf_counter()
    runner = executor or SafeCommandExecutor()
    sources_checked = ["dmidecode -t memory"]

    parsed, warnings, missing_perms, dmi_ok = _query_dmidecode_memory(runner)
    elapsed = round((time.perf_counter() - start) * 1000.0, 2)

    slots = [MemorySlot(**s) for s in parsed.get("slots", [])] if parsed else []
    guidance = None
    if not dmi_ok:
        guidance = (
            "Physical slot count, populated vs empty slots, and SMBIOS maximum capacity could not be read "
            "because dmidecode is unavailable or lacks read permissions. Configure scoped sudoers for "
            "/usr/sbin/dmidecode or run scripts/setup-sudoers.sh on Linux."
        )

    status = "verified" if dmi_ok and slots else ("permission_denied" if missing_perms else "unavailable")
    confidence = "verified" if dmi_ok and slots else "unavailable"

    return MemorySlotsInfo(
        total_slots=parsed.get("total_slots"),
        populated_slots=parsed.get("populated_slots"),
        empty_slots=parsed.get("empty_slots"),
        maximum_supported_gb=parsed.get("maximum_supported_gb"),
        error_correction=parsed.get("error_correction"),
        slots=slots,
        dmi_accessible=dmi_ok,
        permission_guidance=guidance,
        metadata=InspectionMetadata(
            source="dmidecode" if dmi_ok else None,
            sources_checked=sources_checked,
            confidence=confidence,
            status=status,
            duration_ms=elapsed,
            warnings=warnings,
            missing_permissions=missing_perms,
            unavailable_reason=guidance if not dmi_ok else None,
        ),
    )


def inspect_memory(executor: SafeCommandExecutor | None = None, include_slots: bool = True) -> MemoryInfo:
    """Inspect OS-visible RAM, swap, and optional DMI physical module details."""
    start = time.perf_counter()
    runner = executor or SafeCommandExecutor()
    sources_checked: list[str] = []
    warnings: list[str] = []
    missing_perms: list[str] = []
    mem_data: dict[str, Any] = {}
    primary_source: str | None = None

    # 1. Try `free -b`
    res_free = runner.run("free_bytes")
    sources_checked.append("free -b")
    if res_free.status == "success":
        mem_data.update(parse_free_bytes(res_free.stdout))
        primary_source = "free"

    # 2. Read `/proc/meminfo`
    proc_mem = read_text_safe("/proc/meminfo")
    if proc_mem:
        sources_checked.append("/proc/meminfo")
        parsed_proc = parse_proc_meminfo(proc_mem)
        for k, v in parsed_proc.items():
            if mem_data.get(k) is None and v is not None:
                mem_data[k] = v
        if not primary_source:
            primary_source = "/proc/meminfo"

    # 3. Portable psutil fallback
    sources_checked.append("psutil")
    vm = psutil.virtual_memory()
    sw = psutil.swap_memory()
    if mem_data.get("usable_os_bytes") is None:
        mem_data["usable_os_bytes"] = int(vm.total)
        mem_data["usable_os_gb"] = round(vm.total / (1024 ** 3), 2)
        mem_data["available_bytes"] = int(vm.available)
        mem_data["available_gb"] = round(vm.available / (1024 ** 3), 2)
        mem_data["used_bytes"] = int(vm.used)
        mem_data["used_gb"] = round(vm.used / (1024 ** 3), 2)
        mem_data["free_bytes"] = int(vm.free)
        mem_data["free_gb"] = round(vm.free / (1024 ** 3), 2)
    if mem_data.get("swap_total_gb") is None:
        mem_data["swap_total_gb"] = round(sw.total / (1024 ** 3), 2)
        mem_data["swap_used_gb"] = round(sw.used / (1024 ** 3), 2)
        mem_data["swap_free_gb"] = round(sw.free / (1024 ** 3), 2)
    if not primary_source:
        primary_source = "psutil"

    util_pct = round(float(vm.percent), 1)

    # 4. Physical module / slot info via dmidecode when permitted
    installed_bytes = None
    installed_gb = None
    mem_type = None
    speed_mt = None
    slots_total = None
    slots_pop = None
    slots_empty = None
    max_cap_gb = None
    max_cap_source = None

    if include_slots:
        slots_info = inspect_memory_slots(runner)
        sources_checked.extend(slots_info.metadata.sources_checked)
        warnings.extend(slots_info.metadata.warnings)
        missing_perms.extend(slots_info.metadata.missing_permissions)
        if slots_info.dmi_accessible:
            slots_total = slots_info.total_slots
            slots_pop = slots_info.populated_slots
            slots_empty = slots_info.empty_slots
            max_cap_gb = slots_info.maximum_supported_gb
            if max_cap_gb is not None:
                max_cap_source = "SMBIOS Type 16 (dmidecode)"
            pop_sizes = [s.size_gb for s in slots_info.slots if s.populated and s.size_gb]
            if pop_sizes:
                installed_gb = round(sum(pop_sizes), 2)
                installed_bytes = int(installed_gb * (1024 ** 3))
            types = [s.memory_type for s in slots_info.slots if s.populated and s.memory_type]
            speeds = [s.speed_mt_s for s in slots_info.slots if s.populated and s.speed_mt_s]
            if types:
                mem_type = types[0]
            if speeds:
                speed_mt = speeds[0]

    note = (
        "Installed physical RAM reflects physical DIMM modules reported by SMBIOS/DMI, while usable OS RAM "
        "reflects memory exposed to the kernel after firmware, integrated GPU, and hardware reservations."
    )

    confidence = "verified" if (installed_gb is not None and slots_total is not None) else "partial"
    status = "verified" if confidence == "verified" else "partial"
    elapsed = round((time.perf_counter() - start) * 1000.0, 2)

    return MemoryInfo(
        installed_bytes=installed_bytes,
        installed_gb=installed_gb,
        usable_os_bytes=mem_data.get("usable_os_bytes"),
        usable_os_gb=mem_data.get("usable_os_gb"),
        available_bytes=mem_data.get("available_bytes"),
        available_gb=mem_data.get("available_gb"),
        used_bytes=mem_data.get("used_bytes"),
        used_gb=mem_data.get("used_gb"),
        free_bytes=mem_data.get("free_bytes"),
        free_gb=mem_data.get("free_gb"),
        utilization_percent=util_pct,
        swap_total_gb=mem_data.get("swap_total_gb"),
        swap_used_gb=mem_data.get("swap_used_gb"),
        swap_free_gb=mem_data.get("swap_free_gb"),
        memory_type=mem_type,
        speed_mt_s=speed_mt,
        memory_slots_total=slots_total,
        memory_slots_populated=slots_pop,
        memory_slots_empty=slots_empty,
        maximum_supported_gb=max_cap_gb,
        maximum_capacity_source=max_cap_source,
        note_installed_vs_usable=note,
        metadata=InspectionMetadata(
            source=f"{primary_source}+dmidecode" if installed_gb is not None else primary_source,
            sources_checked=list(dict.fromkeys(sources_checked)),
            confidence=confidence,
            status=status,
            duration_ms=elapsed,
            warnings=warnings,
            missing_permissions=missing_perms,
        ),
    )
