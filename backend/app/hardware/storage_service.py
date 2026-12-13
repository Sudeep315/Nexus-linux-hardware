"""Storage inspection service combining lsblk, df, /sys/block, and psutil."""

from __future__ import annotations

import time
from typing import Any

import psutil

from app.parsers.storage_parser import parse_df_bytes, parse_lsblk_json
from app.schemas.hardware import InspectionMetadata, StorageDevice, StorageInfo, StoragePartition
from app.security.executor import SafeCommandExecutor


def inspect_storage(executor: SafeCommandExecutor | None = None, include_partitions: bool = True) -> StorageInfo:
    """Inspect physical storage devices, media types (NVMe/SATA/HDD), and mounted capacity."""
    start = time.perf_counter()
    runner = executor or SafeCommandExecutor()
    sources_checked: list[str] = []
    warnings: list[str] = []

    df_map: dict[str, dict[str, Any]] = {}
    res_df = runner.run("df_bytes")
    sources_checked.append("df -B1")
    if res_df.status == "success":
        df_map = parse_df_bytes(res_df.stdout)

    devices: list[StorageDevice] = []
    primary_source: str | None = None

    res_lsblk = runner.run("lsblk_json")
    sources_checked.append("lsblk -J")
    if res_lsblk.status == "success":
        try:
            raw_devs = parse_lsblk_json(res_lsblk.stdout, df_mounts=df_map)
            for d in raw_devs:
                if not include_partitions:
                    d["partitions"] = []
                devices.append(StorageDevice(**d))
            primary_source = "lsblk"
        except Exception as exc:
            warnings.append(f"Failed to parse lsblk JSON: {exc}")
    elif res_lsblk.error_message:
        warnings.append(res_lsblk.error_message)

    # Portable psutil mounted filesystem fallback if lsblk unavailable (e.g. non-Linux)
    sources_checked.append("psutil")
    ps_parts: list[StoragePartition] = []
    total_mounted = 0.0
    used_mounted = 0.0
    free_mounted = 0.0

    for part in psutil.disk_partitions(all=False):
        try:
            usage = psutil.disk_usage(part.mountpoint)
        except (OSError, PermissionError):
            continue
        sgb = round(usage.total / (1024 ** 3), 2)
        ugb = round(usage.used / (1024 ** 3), 2)
        fgb = round(usage.free / (1024 ** 3), 2)
        total_mounted += sgb
        used_mounted += ugb
        free_mounted += fgb
        ps_parts.append(
            StoragePartition(
                name=part.device,
                device_path=part.device,
                mountpoint=part.mountpoint,
                filesystem=part.fstype,
                size_gb=sgb,
                used_gb=ugb,
                free_gb=fgb,
                utilization_percent=round(float(usage.percent), 1),
            )
        )

    if not devices and ps_parts:
        primary_source = "psutil"
        warnings.append(
            "Physical bus/rotational/NVMe attributes from lsblk and /sys/block are unavailable; "
            "showing mounted logical volumes via psutil."
        )
        devices.append(
            StorageDevice(
                name="mounted-volumes",
                device_path=None,
                model=None,
                capacity_gb=round(total_mounted, 2),
                transport=None,
                media_type="Unknown",
                rotational=None,
                partitions=ps_parts if include_partitions else [],
            )
        )

    total_phys = round(sum(d.capacity_gb for d in devices if d.capacity_gb), 2) if devices and primary_source == "lsblk" else None
    nvme_count = sum(1 for d in devices if d.media_type == "NVMe SSD")
    sata_ssd_count = sum(1 for d in devices if d.media_type == "SATA SSD")
    hdd_count = sum(1 for d in devices if d.media_type == "HDD")

    confidence = "verified" if primary_source == "lsblk" else ("partial" if devices else "unavailable")
    status = "verified" if confidence == "verified" else ("partial" if devices else "unavailable")
    elapsed = round((time.perf_counter() - start) * 1000.0, 2)

    return StorageInfo(
        devices=devices,
        total_physical_gb=total_phys,
        total_mounted_gb=round(total_mounted, 2) if ps_parts else None,
        used_mounted_gb=round(used_mounted, 2) if ps_parts else None,
        free_mounted_gb=round(free_mounted, 2) if ps_parts else None,
        nvme_count=nvme_count,
        sata_ssd_count=sata_ssd_count,
        hdd_count=hdd_count,
        metadata=InspectionMetadata(
            source=primary_source,
            sources_checked=sources_checked,
            confidence=confidence,
            status=status,
            duration_ms=elapsed,
            warnings=warnings,
        ),
    )
