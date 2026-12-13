"""Immutable command allowlist and input security validation for NEXUS."""

from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Characters that indicate shell injection, chaining, or control-byte smuggling.
_FORBIDDEN_PATTERN = re.compile(r"[;&|`$><\n\r\x00\\]")
_SAFE_BLOCK_DEVICE_RE = re.compile(r"^[a-zA-Z0-9_-]{1,32}$")

_TRUSTED_BIN_DIRS = ("/usr/sbin", "/usr/bin", "/sbin", "/bin", "/usr/local/bin")


@dataclass(frozen=True)
class AllowlistedCommand:
    """Immutable specification of an allowlisted read-only Linux inspection command."""

    command_id: str
    binary_name: str
    preferred_paths: tuple[str, ...]
    fixed_args: tuple[str, ...]
    requires_root_or_sudo: bool = False
    description: str = ""
    timeout_sec: int = 5


# Strictly read-only, static command definitions. Never constructed from LLM or user text.
ALLOWLISTED_COMMANDS: dict[str, AllowlistedCommand] = {
    "lscpu_json": AllowlistedCommand(
        command_id="lscpu_json",
        binary_name="lscpu",
        preferred_paths=("/usr/bin/lscpu", "/bin/lscpu"),
        fixed_args=("-J",),
        description="Read CPU architecture and topology in JSON format",
    ),
    "lscpu_text": AllowlistedCommand(
        command_id="lscpu_text",
        binary_name="lscpu",
        preferred_paths=("/usr/bin/lscpu", "/bin/lscpu"),
        fixed_args=(),
        description="Read CPU architecture and topology in text format",
    ),
    "free_bytes": AllowlistedCommand(
        command_id="free_bytes",
        binary_name="free",
        preferred_paths=("/usr/bin/free", "/bin/free"),
        fixed_args=("-b",),
        description="Read memory and swap totals in bytes",
    ),
    "lsblk_json": AllowlistedCommand(
        command_id="lsblk_json",
        binary_name="lsblk",
        preferred_paths=("/usr/bin/lsblk", "/bin/lsblk"),
        fixed_args=(
            "-J",
            "-b",
            "-o",
            "NAME,KNAME,PATH,SIZE,TYPE,MOUNTPOINT,FSTYPE,MODEL,ROTA,TRAN,RM,VENDOR",
        ),
        description="Read block devices and partitions in JSON format",
    ),
    "df_bytes": AllowlistedCommand(
        command_id="df_bytes",
        binary_name="df",
        preferred_paths=("/usr/bin/df", "/bin/df"),
        fixed_args=("-B1", "-P"),
        description="Read mounted filesystem usage in bytes",
    ),
    "lspci_vmm": AllowlistedCommand(
        command_id="lspci_vmm",
        binary_name="lspci",
        preferred_paths=("/usr/bin/lspci", "/sbin/lspci", "/usr/sbin/lspci"),
        fixed_args=("-vmm", "-nn"),
        description="Read PCI devices in machine-readable format",
    ),
    "lspci_nnk": AllowlistedCommand(
        command_id="lspci_nnk",
        binary_name="lspci",
        preferred_paths=("/usr/bin/lspci", "/sbin/lspci", "/usr/sbin/lspci"),
        fixed_args=("-nnk",),
        description="Read PCI devices with kernel driver bindings",
    ),
    "nvidia_smi": AllowlistedCommand(
        command_id="nvidia_smi",
        binary_name="nvidia-smi",
        preferred_paths=("/usr/bin/nvidia-smi",),
        fixed_args=(
            "--query-gpu=index,name,driver_version,memory.total,memory.used,utilization.gpu,temperature.gpu",
            "--format=csv,noheader,nounits",
        ),
        description="Read NVIDIA GPU telemetry in read-only CSV format",
    ),
    "sensors_json": AllowlistedCommand(
        command_id="sensors_json",
        binary_name="sensors",
        preferred_paths=("/usr/bin/sensors",),
        fixed_args=("-j",),
        description="Read lm-sensors hardware temperatures in JSON format",
    ),
    "dmidecode_memory": AllowlistedCommand(
        command_id="dmidecode_memory",
        binary_name="dmidecode",
        preferred_paths=("/usr/sbin/dmidecode", "/sbin/dmidecode"),
        fixed_args=("-t", "memory"),
        requires_root_or_sudo=True,
        description="Read SMBIOS Type 16/17 physical memory array and DIMM slots",
    ),
    "dmidecode_baseboard": AllowlistedCommand(
        command_id="dmidecode_baseboard",
        binary_name="dmidecode",
        preferred_paths=("/usr/sbin/dmidecode", "/sbin/dmidecode"),
        fixed_args=("-t", "baseboard"),
        requires_root_or_sudo=True,
        description="Read SMBIOS Type 2 motherboard information",
    ),
    "dmidecode_bios": AllowlistedCommand(
        command_id="dmidecode_bios",
        binary_name="dmidecode",
        preferred_paths=("/usr/sbin/dmidecode", "/sbin/dmidecode"),
        fixed_args=("-t", "bios"),
        requires_root_or_sudo=True,
        description="Read SMBIOS Type 0 BIOS/UEFI information",
    ),
    "dmidecode_system": AllowlistedCommand(
        command_id="dmidecode_system",
        binary_name="dmidecode",
        preferred_paths=("/usr/sbin/dmidecode", "/sbin/dmidecode"),
        fixed_args=("-t", "system"),
        requires_root_or_sudo=True,
        description="Read SMBIOS Type 1 system chassis/vendor information",
    ),
}


class SecurityViolationError(ValueError):
    """Raised when a tool invocation violates the allowlist or input safety policy."""


def resolve_trusted_binary(cmd: AllowlistedCommand) -> str | None:
    """Resolve an allowlisted binary strictly from trusted FHS paths or PATH."""
    for candidate in cmd.preferred_paths:
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    found = shutil.which(cmd.binary_name)
    if found:
        resolved = str(Path(found).resolve())
        parent = str(Path(resolved).parent)
        # On Linux enforce trusted binary directories when possible
        if os.name == "posix" and not any(parent.startswith(d) for d in _TRUSTED_BIN_DIRS):
            return None
        return resolved
    return None


def validate_no_shell_injection(value: Any, field_name: str = "input") -> None:
    """Reject strings containing shell metacharacters or path traversal."""
    if isinstance(value, str):
        if _FORBIDDEN_PATTERN.search(value):
            raise SecurityViolationError(
                f"Rejected unsafe characters in '{field_name}': shell metacharacters are forbidden."
            )
        if ".." in value or value.startswith("/"):
            raise SecurityViolationError(
                f"Rejected path-like string in '{field_name}': filesystem paths are not allowed."
            )
    elif isinstance(value, dict):
        for k, v in value.items():
            validate_no_shell_injection(str(k), "argument_key")
            validate_no_shell_injection(v, str(k))
    elif isinstance(value, list):
        for idx, item in enumerate(value):
            validate_no_shell_injection(item, f"{field_name}[{idx}]")


def validate_block_device_name(device_name: str) -> str:
    """Validate a simple block device name such as 'nvme0n1' or 'sda'."""
    validate_no_shell_injection(device_name, "device_name")
    if not _SAFE_BLOCK_DEVICE_RE.match(device_name):
        raise SecurityViolationError(f"Invalid block device identifier: {device_name!r}")
    return device_name
