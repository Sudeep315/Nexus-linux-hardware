"""System capability discovery and safe read-only sysfs/procfs helpers."""

from __future__ import annotations

import os
import platform
from pathlib import Path

from app.parsers.dmi_parser import parse_os_release
from app.schemas.hardware import CapabilityReport
from app.security.allowlist import ALLOWLISTED_COMMANDS, resolve_trusted_binary
from app.security.privileges import inspect_privileges


def read_text_safe(path: str | Path, max_bytes: int = 131072) -> str | None:
    """Safely read a small read-only virtual file (/proc, /sys, /etc/os-release)."""
    try:
        p = Path(path)
        if not p.exists() or not p.is_file():
            return None
        with p.open("rb") as fh:
            data = fh.read(max_bytes)
        return data.decode("utf-8", errors="replace").strip()
    except (OSError, PermissionError):
        return None


def detect_capabilities() -> CapabilityReport:
    """Discover OS, distro, virtual filesystems, installed tools, and privilege status."""
    is_linux = platform.system().lower() == "linux"
    proc_ok = os.path.isdir("/proc") and os.access("/proc", os.R_OK)
    sys_ok = os.path.isdir("/sys") and os.access("/sys", os.R_OK)

    distro = None
    if is_linux:
        os_rel = read_text_safe("/etc/os-release")
        if os_rel:
            parsed = parse_os_release(os_rel)
            distro = parsed.get("pretty_name") or parsed.get("distribution")

    priv = inspect_privileges()

    binaries_to_check = (
        "lscpu_json",
        "free_bytes",
        "lsblk_json",
        "df_bytes",
        "lspci_vmm",
        "dmidecode_memory",
        "nvidia_smi",
        "sensors_json",
    )
    available: dict[str, str | None] = {}
    missing: list[str] = []

    for cid in binaries_to_check:
        spec = ALLOWLISTED_COMMANDS[cid]
        path = resolve_trusted_binary(spec) if os.name == "posix" else None
        available[spec.binary_name] = path
        if path is None:
            missing.append(spec.binary_name)

    notes: list[str] = []
    if not is_linux:
        notes.append(
            f"Host OS is {platform.system()} ({platform.release()}). "
            "Linux-specific interfaces (/proc, /sys, lscpu, lsblk, lspci, dmidecode) are unavailable; "
            "portable telemetry uses psutil where supported and marks Linux-only specs as unavailable."
        )
    if priv.guidance:
        notes.append(priv.guidance)

    return CapabilityReport(
        os_platform=platform.system(),
        is_linux=is_linux,
        distribution=distro,
        kernel_release=platform.release() if is_linux else None,
        architecture=platform.machine(),
        proc_accessible=proc_ok,
        sys_accessible=sys_ok,
        dmi_sysfs_accessible=priv.dmi_sysfs_readable,
        is_root=priv.is_root,
        sudo_dmidecode_allowed=priv.sudo_dmidecode_works,
        available_tools=available,
        missing_tools=sorted(set(missing)),
        notes=notes,
    )
