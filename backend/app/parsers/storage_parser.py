"""Parsers for lsblk -J and df -B1 storage outputs."""

from __future__ import annotations

import json
from typing import Any


def _bytes_to_gb(size_bytes: Any) -> float | None:
    if size_bytes is None:
        return None
    try:
        val = int(size_bytes)
        return round(val / (1024 ** 3), 2)
    except (ValueError, TypeError):
        return None


def _classify_media(name: str, tran: str | None, rota: Any, rm: Any) -> str:
    lower_name = name.lower()
    lower_tran = (tran or "").lower()
    is_rm = bool(rm in (True, 1, "1", "true", "True"))
    is_rota = rota in (True, 1, "1", "true", "True")

    if "nvme" in lower_name or lower_tran == "nvme":
        return "NVMe SSD"
    if is_rm and lower_tran == "usb":
        return "Removable"
    if lower_tran == "sata":
        return "HDD" if is_rota else "SATA SSD"
    if rota is not None:
        return "HDD" if is_rota else "SSD"
    return "Unknown"


def parse_df_bytes(stdout: str) -> dict[str, dict[str, Any]]:
    """Parse `df -B1 -P` into a map keyed by mountpoint."""
    mounts: dict[str, dict[str, Any]] = {}
    if not stdout.strip():
        return mounts
    lines = stdout.splitlines()
    for line in lines[1:]:
        parts = line.split()
        if len(parts) < 6:
            continue
        fs, size_s, used_s, avail_s, pct_s = parts[0], parts[1], parts[2], parts[3], parts[4]
        mountpoint = " ".join(parts[5:])
        try:
            total_b = int(size_s)
            used_b = int(used_s)
            avail_b = int(avail_s)
            pct = float(pct_s.rstrip("%"))
        except ValueError:
            continue
        mounts[mountpoint] = {
            "filesystem": fs,
            "size_gb": _bytes_to_gb(total_b),
            "used_gb": _bytes_to_gb(used_b),
            "free_gb": _bytes_to_gb(avail_b),
            "utilization_percent": pct,
        }
    return mounts


def parse_lsblk_json(stdout: str, df_mounts: dict[str, dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Parse `lsblk -J -b` output into physical devices with nested partitions."""
    if not stdout.strip():
        return []
    payload = json.loads(stdout)
    blockdevices = payload.get("blockdevices", [])
    df_map = df_mounts or {}
    devices: list[dict[str, Any]] = []

    def _collect_partitions(node: dict[str, Any]) -> list[dict[str, Any]]:
        parts: list[dict[str, Any]] = []
        for child in node.get("children", []) or []:
            ctype = str(child.get("type", "")).lower()
            if ctype in ("part", "lvm", "crypt"):
                mp = child.get("mountpoint")
                df_info = df_map.get(mp, {}) if mp else {}
                parts.append(
                    {
                        "name": child.get("name", ""),
                        "device_path": child.get("path") or f"/dev/{child.get('name', '')}",
                        "mountpoint": mp,
                        "filesystem": child.get("fstype"),
                        "size_gb": _bytes_to_gb(child.get("size")),
                        "used_gb": df_info.get("used_gb"),
                        "free_gb": df_info.get("free_gb"),
                        "utilization_percent": df_info.get("utilization_percent"),
                    }
                )
            parts.extend(_collect_partitions(child))
        return parts

    for dev in blockdevices:
        dtype = str(dev.get("type", "")).lower()
        name = str(dev.get("name", ""))
        if dtype != "disk" or name.startswith("loop") or name.startswith("zram"):
            continue
        rota_raw = dev.get("rota")
        rm_raw = dev.get("rm")
        rota_bool = None if rota_raw is None else bool(rota_raw in (True, 1, "1", "true", "True"))
        rm_bool = None if rm_raw is None else bool(rm_raw in (True, 1, "1", "true", "True"))
        tran = dev.get("tran")
        if not tran and name.startswith("nvme"):
            tran = "nvme"
        parts = _collect_partitions(dev)
        # Handle unpartitioned formatted disks mounted directly
        if not parts and dev.get("mountpoint"):
            mp = dev.get("mountpoint")
            df_info = df_map.get(mp, {})
            parts.append(
                {
                    "name": name,
                    "device_path": dev.get("path") or f"/dev/{name}",
                    "mountpoint": mp,
                    "filesystem": dev.get("fstype"),
                    "size_gb": _bytes_to_gb(dev.get("size")),
                    "used_gb": df_info.get("used_gb"),
                    "free_gb": df_info.get("free_gb"),
                    "utilization_percent": df_info.get("utilization_percent"),
                }
            )

        devices.append(
            {
                "name": name,
                "device_path": dev.get("path") or f"/dev/{name}",
                "model": (dev.get("model") or "").strip() or None,
                "vendor": (dev.get("vendor") or "").strip() or None,
                "capacity_gb": _bytes_to_gb(dev.get("size")),
                "transport": tran.upper() if isinstance(tran, str) and tran else None,
                "media_type": _classify_media(name, tran, rota_raw, rm_raw),
                "rotational": rota_bool,
                "removable": rm_bool,
                "partitions": parts,
            }
        )
    return devices
