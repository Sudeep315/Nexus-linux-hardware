"""Parsers for lscpu (JSON & text) and /proc/cpuinfo."""

from __future__ import annotations

import json
import re
from typing import Any


def _to_float(val: Any) -> float | None:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    match = re.search(r"([0-9]+(?:\.[0-9]+)?)", str(val).replace(",", ""))
    return float(match.group(1)) if match else None


def _to_int(val: Any) -> int | None:
    f = _to_float(val)
    return int(round(f)) if f is not None else None


def _normalize_vendor(raw: str | None) -> str | None:
    if not raw:
        return None
    lower = raw.lower()
    if "intel" in lower:
        return "Intel"
    if "amd" in lower or "authenticamd" in lower:
        return "AMD"
    if "arm" in lower:
        return "ARM"
    if "apple" in lower:
        return "Apple"
    return raw.strip()


def parse_lscpu_json(stdout: str) -> dict[str, Any]:
    """Parse `lscpu -J` output into normalized CPU fields."""
    if not stdout.strip():
        return {}
    payload = json.loads(stdout)
    entries = payload.get("lscpu", [])
    kv: dict[str, str] = {}
    for item in entries:
        field = str(item.get("field", "")).rstrip(":").strip().lower()
        data = str(item.get("data", "")).strip()
        if field:
            kv[field] = data
    return _map_lscpu_kv(kv)


def parse_lscpu_text(stdout: str) -> dict[str, Any]:
    """Parse plain-text `lscpu` output into normalized CPU fields."""
    if not stdout.strip():
        return {}
    kv: dict[str, str] = {}
    for line in stdout.splitlines():
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        kv[key.strip().lower()] = val.strip()
    return _map_lscpu_kv(kv)


def _map_lscpu_kv(kv: dict[str, str]) -> dict[str, Any]:
    if not kv:
        return {}
    cores_per_socket = _to_int(kv.get("core(s) per socket"))
    sockets = _to_int(kv.get("socket(s)")) or 1
    physical_cores = (cores_per_socket * sockets) if cores_per_socket else None
    logical = _to_int(kv.get("cpu(s)"))
    threads_per_core = _to_int(kv.get("thread(s) per core"))

    flags_raw = kv.get("flags", "")
    flags = [f for f in flags_raw.split() if f]

    return {
        "manufacturer": _normalize_vendor(kv.get("vendor id")),
        "model": kv.get("model name"),
        "architecture": kv.get("architecture"),
        "physical_cores": physical_cores,
        "logical_processors": logical,
        "threads_per_core": threads_per_core,
        "sockets": _to_int(kv.get("socket(s)")),
        "current_frequency_mhz": _to_float(kv.get("cpu mhz")),
        "min_frequency_mhz": _to_float(kv.get("cpu min mhz")),
        "max_frequency_mhz": _to_float(kv.get("cpu max mhz")),
        "virtualization": kv.get("virtualization"),
        "l1_cache": kv.get("l1d cache") or kv.get("l1d"),
        "l2_cache": kv.get("l2 cache") or kv.get("l2"),
        "l3_cache": kv.get("l3 cache") or kv.get("l3"),
        "flags": flags,
    }


def parse_proc_cpuinfo(content: str) -> dict[str, Any]:
    """Parse `/proc/cpuinfo` fallback for distro portability."""
    if not content.strip():
        return {}
    blocks = [b for b in content.strip().split("\n\n") if b.strip()]
    if not blocks:
        return {}

    first_kv: dict[str, str] = {}
    core_ids: set[tuple[str, str]] = set()
    freq_values: list[float] = []

    for block in blocks:
        bmap: dict[str, str] = {}
        for line in block.splitlines():
            if ":" not in line:
                continue
            k, v = line.split(":", 1)
            bmap[k.strip().lower()] = v.strip()
        if not first_kv:
            first_kv = bmap
        phys_id = bmap.get("physical id", "0")
        core_id = bmap.get("core id")
        if core_id is not None:
            core_ids.add((phys_id, core_id))
        mhz = _to_float(bmap.get("cpu mhz"))
        if mhz is not None:
            freq_values.append(mhz)

    logical = len(blocks)
    physical_cores = len(core_ids) if core_ids else _to_int(first_kv.get("cpu cores"))
    avg_mhz = round(sum(freq_values) / len(freq_values), 2) if freq_values else None
    flags = [f for f in first_kv.get("flags", "").split() if f]

    return {
        "manufacturer": _normalize_vendor(first_kv.get("vendor_id") or first_kv.get("cpu implementer")),
        "model": first_kv.get("model name") or first_kv.get("hardware") or first_kv.get("processor"),
        "physical_cores": physical_cores,
        "logical_processors": logical,
        "current_frequency_mhz": avg_mhz,
        "flags": flags,
    }
