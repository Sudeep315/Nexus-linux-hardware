"""Parsers for lspci (-vmm / -nnk) and nvidia-smi GPU inspection outputs."""

from __future__ import annotations

import re
from typing import Any

_GPU_CLASS_KEYWORDS = ("vga compatible controller", "3d controller", "display controller")


def _normalize_gpu_vendor(vendor: str | None) -> str | None:
    if not vendor:
        return None
    low = vendor.lower()
    if "nvidia" in low:
        return "NVIDIA"
    if "intel" in low:
        return "Intel"
    if "advanced micro devices" in low or re.search(r"\b(amd|ati)\b", low):
        return "AMD"
    if "vmware" in low or "red hat" in low or "virtio" in low or "qemu" in low:
        return "Virtual"
    return vendor.strip()


def _classify_gpu(vendor: str | None, model: str | None, class_name: str | None) -> str:
    combined = f"{vendor or ''} {model or ''} {class_name or ''}".lower()
    if any(v in combined for v in ("vmware", "virtio", "qxl", "bochs", "hyper-v", "microsoft basic")):
        return "virtual"
    if "3d controller" in combined or "nvidia" in combined or "radeon rx" in combined:
        return "discrete"
    if "intel" in combined and "arc" not in combined:
        return "integrated"
    if "amd" in combined and any(x in combined for x in ("vega", "raphael", "renoir", "cezanne", "phoenix", "rembrandt", "radeon graphics")):
        return "integrated"
    if "intel" in combined and "arc" in combined:
        return "discrete"
    return "unknown"


def parse_lspci_vmm(stdout: str) -> list[dict[str, Any]]:
    """Parse `lspci -vmm -nn` into GPU PCI device dicts."""
    if not stdout.strip():
        return []
    blocks = re.split(r"\n\s*\n", stdout.strip())
    gpus: list[dict[str, Any]] = []
    for idx, block in enumerate(blocks):
        kv: dict[str, str] = {}
        for line in block.splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                kv[k.strip().lower()] = v.strip()
        cls = kv.get("class", "")
        if not any(k in cls.lower() for k in _GPU_CLASS_KEYWORDS):
            continue
        vendor_raw = kv.get("vendor")
        device_raw = kv.get("device")
        # Strip trailing PCI ID bracket like [10de:25a0] if desired while keeping device_id
        pci_id_match = re.search(r"\[([0-9a-fA-F]{4})\]$", device_raw or "")
        vendor_id_match = re.search(r"\[([0-9a-fA-F]{4})\]$", vendor_raw or "")
        pci_device_id = None
        if vendor_id_match and pci_id_match:
            pci_device_id = f"{vendor_id_match.group(1)}:{pci_id_match.group(1)}"

        clean_vendor = re.sub(r"\s*\[[0-9a-fA-F]{4}\]$", "", vendor_raw or "").strip() or None
        clean_model = re.sub(r"\s*\[[0-9a-fA-F]{4}\]$", "", device_raw or "").strip() or None
        norm_vendor = _normalize_gpu_vendor(clean_vendor)

        gpus.append(
            {
                "index": len(gpus),
                "manufacturer": norm_vendor,
                "model": clean_model,
                "pci_slot": kv.get("slot"),
                "pci_device_id": pci_device_id,
                "classification": _classify_gpu(norm_vendor, clean_model, cls),
                "driver": kv.get("driver"),
            }
        )
    return gpus


def parse_lspci_nnk_drivers(stdout: str) -> dict[str, str]:
    """Extract PCI slot -> kernel driver in use from `lspci -nnk`."""
    drivers: dict[str, str] = {}
    if not stdout.strip():
        return drivers
    current_slot: str | None = None
    for line in stdout.splitlines():
        slot_match = re.match(r"^([0-9a-fA-F]{2}:[0-9a-fA-F]{2}\.[0-9a-fA-F])\s", line)
        if slot_match:
            current_slot = slot_match.group(1)
        elif current_slot and "Kernel driver in use:" in line:
            drivers[current_slot] = line.split(":", 1)[1].strip()
    return drivers


def parse_nvidia_smi_csv(stdout: str) -> list[dict[str, Any]]:
    """Parse `nvidia-smi --query-gpu=... --format=csv,noheader,nounits` output."""
    if not stdout.strip():
        return []
    rows: list[dict[str, Any]] = []
    for line in stdout.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 7:
            continue

        def _num(val: str) -> float | None:
            if not val or val.lower() in ("[n/a]", "n/a", "[not supported]"):
                return None
            try:
                return float(val)
            except ValueError:
                return None

        idx = int(_num(parts[0]) or len(rows))
        mem_total = _num(parts[3])
        mem_used = _num(parts[4])
        util = _num(parts[5])
        temp = _num(parts[6])
        rows.append(
            {
                "index": idx,
                "model": parts[1],
                "driver": parts[2],
                "vram_total_mb": int(mem_total) if mem_total is not None else None,
                "vram_used_mb": int(mem_used) if mem_used is not None else None,
                "utilization_percent": util,
                "temperature_c": temp,
            }
        )
    return rows
