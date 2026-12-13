"""GPU inspection service using lspci, /sys/class/drm, and nvidia-smi."""

from __future__ import annotations

import glob
import time
from pathlib import Path
from typing import Any

from app.hardware.capabilities import read_text_safe
from app.parsers.gpu_parser import parse_lspci_nnk_drivers, parse_lspci_vmm, parse_nvidia_smi_csv
from app.schemas.hardware import GPUDevice, GPUInfo, InspectionMetadata
from app.security.executor import SafeCommandExecutor


def _read_amd_sysfs_vram() -> dict[str, int]:
    """Read dedicated VRAM in MB from /sys/class/drm/card*/device/mem_info_vram_total if present."""
    vram_by_pci: dict[str, int] = {}
    for path_str in glob.glob("/sys/class/drm/card*/device/mem_info_vram_total"):
        raw = read_text_safe(path_str)
        if not raw or not raw.isdigit():
            continue
        uevent = read_text_safe(Path(path_str).parent / "uevent") or ""
        pci_slot = None
        for line in uevent.splitlines():
            if line.startswith("PCI_SLOT_NAME="):
                pci_slot = line.split("=", 1)[1].strip().removeprefix("0000:")
        if pci_slot:
            vram_by_pci[pci_slot] = int(int(raw) / (1024 * 1024))
    return vram_by_pci


def inspect_gpu(executor: SafeCommandExecutor | None = None) -> GPUInfo:
    """Inspect installed GPUs without confusing shared system RAM with dedicated VRAM."""
    start = time.perf_counter()
    runner = executor or SafeCommandExecutor()
    sources_checked: list[str] = []
    warnings: list[str] = []
    gpus_raw: list[dict[str, Any]] = []
    primary_source: str | None = None

    res_vmm = runner.run("lspci_vmm")
    sources_checked.append("lspci -vmm -nn")
    if res_vmm.status == "success":
        gpus_raw = parse_lspci_vmm(res_vmm.stdout)
        primary_source = "lspci"

        res_nnk = runner.run("lspci_nnk")
        sources_checked.append("lspci -nnk")
        if res_nnk.status == "success":
            drv_map = parse_lspci_nnk_drivers(res_nnk.stdout)
            for g in gpus_raw:
                slot = g.get("pci_slot")
                if slot and slot in drv_map and not g.get("driver"):
                    g["driver"] = drv_map[slot]
    elif res_vmm.error_message:
        warnings.append(res_vmm.error_message)

    # Enrich NVIDIA GPUs via nvidia-smi
    res_nv = runner.run("nvidia_smi")
    sources_checked.append("nvidia-smi")
    if res_nv.status == "success":
        nv_rows = parse_nvidia_smi_csv(res_nv.stdout)
        if nv_rows and not gpus_raw:
            primary_source = "nvidia-smi"
            for r in nv_rows:
                gpus_raw.append(
                    {
                        "index": r["index"],
                        "manufacturer": "NVIDIA",
                        "model": r["model"],
                        "classification": "discrete",
                        "driver": r["driver"],
                        "vram_total_mb": r["vram_total_mb"],
                        "vram_used_mb": r["vram_used_mb"],
                        "utilization_percent": r["utilization_percent"],
                        "temperature_c": r["temperature_c"],
                    }
                )
        elif nv_rows:
            nv_idx = 0
            for g in gpus_raw:
                if g.get("manufacturer") == "NVIDIA" and nv_idx < len(nv_rows):
                    row = nv_rows[nv_idx]
                    g["vram_total_mb"] = row["vram_total_mb"]
                    g["vram_used_mb"] = row["vram_used_mb"]
                    g["utilization_percent"] = row["utilization_percent"]
                    g["temperature_c"] = row["temperature_c"]
                    if row["driver"]:
                        g["driver"] = row["driver"]
                    nv_idx += 1
            primary_source = f"{primary_source}+nvidia-smi" if primary_source else "nvidia-smi"

    # Enrich AMD sysfs VRAM if available
    amd_vram = _read_amd_sysfs_vram()
    if amd_vram:
        sources_checked.append("/sys/class/drm")
        for g in gpus_raw:
            slot = g.get("pci_slot")
            if slot and slot in amd_vram and g.get("vram_total_mb") is None:
                g["vram_total_mb"] = amd_vram[slot]

    gpu_models: list[GPUDevice] = []
    for g in gpus_raw:
        if g.get("classification") == "integrated" and g.get("vram_total_mb") is None:
            g["vram_note"] = "Integrated GPU uses shared system RAM; dedicated VRAM is not applicable or not reported."
        elif g.get("vram_total_mb") is None:
            g["vram_note"] = "Dedicated VRAM not exposed by current read-only driver/PCI interfaces."
        gpu_models.append(GPUDevice(**g))

    has_discrete = any(g.classification == "discrete" for g in gpu_models)
    cuda_hint = any(g.manufacturer == "NVIDIA" and g.classification == "discrete" for g in gpu_models)

    if gpu_models:
        confidence = "verified" if any(g.vram_total_mb is not None or g.classification == "integrated" for g in gpu_models) else "partial"
        status = "verified" if confidence == "verified" else "partial"
    else:
        confidence = "unavailable"
        status = "unavailable"

    elapsed = round((time.perf_counter() - start) * 1000.0, 2)
    return GPUInfo(
        gpus=gpu_models,
        gpu_count=len(gpu_models),
        has_discrete_gpu=has_discrete,
        cuda_available_hint=cuda_hint,
        metadata=InspectionMetadata(
            source=primary_source,
            sources_checked=sources_checked,
            confidence=confidence,
            status=status,
            duration_ms=elapsed,
            warnings=warnings,
            unavailable_reason="No Linux GPU inspection interface (lspci / nvidia-smi / drm) produced GPU records." if not gpu_models else None,
        ),
    )
