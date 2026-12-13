"""CPU hardware inspection service."""

from __future__ import annotations

import platform
import time

import psutil

from app.hardware.capabilities import read_text_safe
from app.parsers.cpu_parser import parse_lscpu_json, parse_lscpu_text, parse_proc_cpuinfo
from app.schemas.hardware import CPUInfo, InspectionMetadata
from app.security.executor import SafeCommandExecutor


def inspect_cpu(executor: SafeCommandExecutor | None = None) -> CPUInfo:
    """Inspect CPU specifications and live utilization using lscpu, /proc/cpuinfo, and psutil."""
    start = time.perf_counter()
    runner = executor or SafeCommandExecutor()
    sources_checked: list[str] = []
    warnings: list[str] = []
    merged: dict = {}
    primary_source: str | None = None

    # 1. Try lscpu -J
    res_json = runner.run("lscpu_json")
    sources_checked.append("lscpu -J")
    if res_json.status == "success":
        try:
            merged = parse_lscpu_json(res_json.stdout)
            primary_source = "lscpu"
        except Exception as exc:
            warnings.append(f"Failed to parse lscpu -J: {exc}")
    else:
        # 2. Try plain lscpu
        res_txt = runner.run("lscpu_text")
        sources_checked.append("lscpu")
        if res_txt.status == "success":
            merged = parse_lscpu_text(res_txt.stdout)
            primary_source = "lscpu"
        elif res_json.error_message:
            warnings.append(res_json.error_message)

    # 3. Fallback / enrich from /proc/cpuinfo
    proc_cpu = read_text_safe("/proc/cpuinfo")
    if proc_cpu:
        sources_checked.append("/proc/cpuinfo")
        parsed_proc = parse_proc_cpuinfo(proc_cpu)
        for k, v in parsed_proc.items():
            if not merged.get(k) and v is not None:
                merged[k] = v
        if not primary_source and parsed_proc:
            primary_source = "/proc/cpuinfo"

    # 4. Portable psutil metrics (live utilization, frequency, fallback core counts)
    sources_checked.append("psutil")
    phys = psutil.cpu_count(logical=False)
    logi = psutil.cpu_count(logical=True)
    util = psutil.cpu_percent(interval=0.1)
    per_core = psutil.cpu_percent(interval=None, percpu=True)
    freq = None
    try:
        freq = psutil.cpu_freq()
    except Exception:
        freq = None

    if not merged.get("physical_cores") and phys:
        merged["physical_cores"] = phys
    if not merged.get("logical_processors") and logi:
        merged["logical_processors"] = logi
    if not merged.get("architecture"):
        merged["architecture"] = platform.machine() or None
    if freq:
        if not merged.get("current_frequency_mhz") and freq.current:
            merged["current_frequency_mhz"] = round(freq.current, 2)
        if not merged.get("min_frequency_mhz") and freq.min:
            merged["min_frequency_mhz"] = round(freq.min, 2)
        if not merged.get("max_frequency_mhz") and freq.max:
            merged["max_frequency_mhz"] = round(freq.max, 2)

    if not primary_source:
        primary_source = "psutil"
        if platform.system().lower() != "linux":
            warnings.append("Running on non-Linux host; CPU model/flags from lscpu and /proc/cpuinfo are unavailable.")
        else:
            warnings.append("lscpu and /proc/cpuinfo unavailable; using psutil core/frequency metrics only.")

    confidence = "verified" if merged.get("model") and merged.get("physical_cores") else "partial"
    status = "verified" if confidence == "verified" else "partial"
    elapsed = round((time.perf_counter() - start) * 1000.0, 2)

    return CPUInfo(
        manufacturer=merged.get("manufacturer"),
        model=merged.get("model"),
        architecture=merged.get("architecture"),
        physical_cores=merged.get("physical_cores"),
        logical_processors=merged.get("logical_processors"),
        threads_per_core=merged.get("threads_per_core"),
        sockets=merged.get("sockets"),
        current_frequency_mhz=merged.get("current_frequency_mhz"),
        min_frequency_mhz=merged.get("min_frequency_mhz"),
        max_frequency_mhz=merged.get("max_frequency_mhz"),
        utilization_percent=round(float(util), 1) if util is not None else None,
        per_core_utilization=[round(float(c), 1) for c in per_core] if per_core else [],
        virtualization=merged.get("virtualization"),
        l1_cache=merged.get("l1_cache"),
        l2_cache=merged.get("l2_cache"),
        l3_cache=merged.get("l3_cache"),
        flags=merged.get("flags", [])[:60],
        metadata=InspectionMetadata(
            source=primary_source,
            sources_checked=sources_checked,
            confidence=confidence,
            status=status,
            duration_ms=elapsed,
            warnings=warnings,
        ),
    )
