"""Parsers for free -b, /proc/meminfo, and dmidecode -t memory."""

from __future__ import annotations

import re
from typing import Any


def _bytes_to_gb(val_bytes: int | None) -> float | None:
    if val_bytes is None:
        return None
    return round(val_bytes / (1024 ** 3), 2)


def _parse_size_to_gb(size_text: str) -> float | None:
    match = re.match(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*(B|KB|KiB|MB|MiB|GB|GiB|TB|TiB)\s*$", size_text, re.IGNORECASE)
    if not match:
        return None
    value = float(match.group(1))
    unit = match.group(2).upper()
    if unit in ("B",):
        return round(value / (1024 ** 3), 4)
    if unit in ("KB", "KIB"):
        return round(value / (1024 ** 2), 2)
    if unit in ("MB", "MIB"):
        return round(value / 1024.0, 2)
    if unit in ("GB", "GIB"):
        return round(value, 2)
    if unit in ("TB", "TIB"):
        return round(value * 1024.0, 2)
    return None


def parse_free_bytes(stdout: str) -> dict[str, Any]:
    """Parse `free -b` output into byte and GiB metrics."""
    if not stdout.strip():
        return {}
    result: dict[str, Any] = {}
    for line in stdout.splitlines():
        parts = line.split()
        if not parts:
            continue
        label = parts[0].rstrip(":").lower()
        if label == "mem" and len(parts) >= 4:
            total = int(parts[1])
            used = int(parts[2])
            free = int(parts[3])
            available = int(parts[6]) if len(parts) >= 7 else free
            result.update(
                {
                    "usable_os_bytes": total,
                    "usable_os_gb": _bytes_to_gb(total),
                    "used_bytes": used,
                    "used_gb": _bytes_to_gb(used),
                    "free_bytes": free,
                    "free_gb": _bytes_to_gb(free),
                    "available_bytes": available,
                    "available_gb": _bytes_to_gb(available),
                }
            )
        elif label == "swap" and len(parts) >= 4:
            swap_total = int(parts[1])
            swap_used = int(parts[2])
            swap_free = int(parts[3])
            result.update(
                {
                    "swap_total_gb": _bytes_to_gb(swap_total),
                    "swap_used_gb": _bytes_to_gb(swap_used),
                    "swap_free_gb": _bytes_to_gb(swap_free),
                }
            )
    return result


def parse_proc_meminfo(content: str) -> dict[str, Any]:
    """Parse `/proc/meminfo` (values in kB -> bytes/GiB)."""
    if not content.strip():
        return {}
    kb_map: dict[str, int] = {}
    for line in content.splitlines():
        match = re.match(r"^([^:]+):\s*([0-9]+)\s*kB", line)
        if match:
            kb_map[match.group(1).strip()] = int(match.group(2))

    if "MemTotal" not in kb_map:
        return {}

    total_b = kb_map["MemTotal"] * 1024
    free_b = kb_map.get("MemFree", 0) * 1024
    avail_b = kb_map.get("MemAvailable", kb_map.get("MemFree", 0)) * 1024
    used_b = max(0, total_b - avail_b)
    swap_total_b = kb_map.get("SwapTotal", 0) * 1024
    swap_free_b = kb_map.get("SwapFree", 0) * 1024
    swap_used_b = max(0, swap_total_b - swap_free_b)

    return {
        "usable_os_bytes": total_b,
        "usable_os_gb": _bytes_to_gb(total_b),
        "available_bytes": avail_b,
        "available_gb": _bytes_to_gb(avail_b),
        "used_bytes": used_b,
        "used_gb": _bytes_to_gb(used_b),
        "free_bytes": free_b,
        "free_gb": _bytes_to_gb(free_b),
        "swap_total_gb": _bytes_to_gb(swap_total_b),
        "swap_used_gb": _bytes_to_gb(swap_used_b),
        "swap_free_gb": _bytes_to_gb(swap_free_b),
    }


def parse_dmidecode_memory(stdout: str) -> dict[str, Any]:
    """Parse `dmidecode -t memory` SMBIOS Type 16 & Type 17 sections."""
    if not stdout.strip():
        return {}

    max_capacity_gb: float | None = None
    number_of_devices: int | None = None
    error_correction: str | None = None
    slots: list[dict[str, Any]] = []

    sections = re.split(r"\n(?=Handle 0x)", stdout.strip())
    for sec in sections:
        lines = sec.splitlines()
        if not lines:
            continue
        body = "\n".join(lines)
        if "Physical Memory Array" in body:
            m_cap = re.search(r"^\s*Maximum Capacity:\s*(.+)$", body, re.MULTILINE)
            if m_cap:
                max_capacity_gb = _parse_size_to_gb(m_cap.group(1).strip())
            m_dev = re.search(r"^\s*Number Of Devices:\s*([0-9]+)", body, re.MULTILINE)
            if m_dev:
                number_of_devices = int(m_dev.group(1))
            m_ecc = re.search(r"^\s*Error Correction Type:\s*(.+)$", body, re.MULTILINE)
            if m_ecc:
                error_correction = m_ecc.group(1).strip()

        elif "Memory Device" in body and "Mapped Address" not in body:
            kv: dict[str, str] = {}
            for line in lines[1:]:
                if ":" in line:
                    k, v = line.split(":", 1)
                    kv[k.strip()] = v.strip()

            size_str = kv.get("Size", "")
            populated = bool(
                size_str
                and "no module installed" not in size_str.lower()
                and "unknown" not in size_str.lower()
            )
            size_gb = _parse_size_to_gb(size_str) if populated else None

            def _speed_int(raw: str | None) -> int | None:
                if not raw or "unknown" in raw.lower():
                    return None
                m = re.search(r"([0-9]+)", raw)
                return int(m.group(1)) if m else None

            def _clean(raw: str | None) -> str | None:
                if not raw:
                    return None
                if raw.strip().lower() in ("unknown", "not specified", "no dimm", "none"):
                    return None
                return raw.strip()

            slots.append(
                {
                    "locator": kv.get("Locator") or f"Slot {len(slots) + 1}",
                    "bank_locator": _clean(kv.get("Bank Locator")),
                    "populated": populated,
                    "size_gb": size_gb,
                    "memory_type": _clean(kv.get("Type")),
                    "form_factor": _clean(kv.get("Form Factor")),
                    "speed_mt_s": _speed_int(kv.get("Speed")),
                    "configured_speed_mt_s": _speed_int(kv.get("Configured Memory Speed")),
                    "manufacturer": _clean(kv.get("Manufacturer")),
                    "part_number": _clean(kv.get("Part Number")),
                }
            )

    total_slots = len(slots) if slots else number_of_devices
    populated_slots = sum(1 for s in slots if s["populated"]) if slots else None
    empty_slots = (total_slots - populated_slots) if (total_slots is not None and populated_slots is not None) else None
    installed_gb = round(sum(s["size_gb"] for s in slots if s["size_gb"]), 2) if any(s["populated"] for s in slots) else None

    return {
        "installed_gb": installed_gb,
        "installed_bytes": int(installed_gb * (1024 ** 3)) if installed_gb is not None else None,
        "total_slots": total_slots,
        "populated_slots": populated_slots,
        "empty_slots": empty_slots,
        "maximum_supported_gb": max_capacity_gb,
        "error_correction": error_correction,
        "slots": slots,
    }
