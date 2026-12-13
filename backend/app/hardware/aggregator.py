"""Unified hardware aggregator with TTL caching and live telemetry snapshot."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import psutil

from app.core.cache import get_hardware_cache
from app.core.config import get_settings
from app.hardware.capabilities import detect_capabilities
from app.hardware.cpu_service import inspect_cpu
from app.hardware.dmi_service import inspect_bios, inspect_motherboard, inspect_system
from app.hardware.gpu_service import inspect_gpu
from app.hardware.memory_service import inspect_memory, inspect_memory_slots
from app.hardware.network_os_service import inspect_network_hardware, inspect_os
from app.hardware.sensor_service import inspect_battery, inspect_temperatures
from app.hardware.storage_service import inspect_storage
from app.schemas.hardware import HardwareSummary
from app.security.executor import SafeCommandExecutor


def get_hardware_summary(refresh: bool = False) -> HardwareSummary:
    """Collect or return cached full HardwareSummary across all subsystems."""
    cache = get_hardware_cache()
    settings = get_settings()
    if not refresh:
        cached = cache.get("hardware_summary")
        if cached is not None:
            return cached

    runner = SafeCommandExecutor()
    summary = HardwareSummary(
        os=inspect_os(),
        system=inspect_system(runner),
        cpu=inspect_cpu(runner),
        memory=inspect_memory(runner, include_slots=True),
        memory_slots=inspect_memory_slots(runner),
        storage=inspect_storage(runner, include_partitions=True),
        gpu=inspect_gpu(runner),
        motherboard=inspect_motherboard(runner),
        bios=inspect_bios(runner),
        network=inspect_network_hardware(runner),
        temperature=inspect_temperatures(runner),
        battery=inspect_battery(),
        capabilities=detect_capabilities(),
    )
    cache.set("hardware_summary", summary, ttl_sec=settings.cache_ttl_sec)
    return summary


def get_live_telemetry() -> dict[str, Any]:
    """Fast live telemetry payload for dashboard charts and WebSocket streaming."""
    cpu_pct = round(float(psutil.cpu_percent(interval=None)), 1)
    per_core = [round(float(c), 1) for c in psutil.cpu_percent(interval=None, percpu=True)]
    vm = psutil.virtual_memory()
    freq = None
    try:
        f = psutil.cpu_freq()
        freq = round(f.current, 1) if f and f.current else None
    except Exception:
        freq = None

    temps = inspect_temperatures()
    bat = inspect_battery()
    uptime_sec = max(0, int(datetime.now(timezone.utc).timestamp() - psutil.boot_time()))

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "cpu_utilization_percent": cpu_pct,
        "cpu_per_core": per_core,
        "cpu_frequency_mhz": freq,
        "memory_utilization_percent": round(float(vm.percent), 1),
        "memory_used_gb": round(vm.used / (1024 ** 3), 2),
        "memory_available_gb": round(vm.available / (1024 ** 3), 2),
        "max_temp_c": temps.max_temp_c,
        "overheating_risk": temps.overheating_risk,
        "battery_percent": bat.charge_percent,
        "battery_plugged_in": bat.plugged_in,
        "uptime_seconds": uptime_sec,
    }
