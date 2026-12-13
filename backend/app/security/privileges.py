"""Privilege inspection and safe elevation guidance without running the app as root."""

from __future__ import annotations

import os
from dataclasses import dataclass

from app.core.config import get_settings
from app.security.allowlist import ALLOWLISTED_COMMANDS, resolve_trusted_binary
from app.security.executor import SafeCommandExecutor


@dataclass
class PrivilegeStatus:
    is_root: bool
    dmi_sysfs_readable: bool
    dmidecode_installed: bool
    sudo_dmidecode_enabled: bool
    sudo_dmidecode_works: bool
    guidance: str | None = None


def inspect_privileges(executor: SafeCommandExecutor | None = None) -> PrivilegeStatus:
    """Assess available privileges safely without prompting or silently elevating."""
    settings = get_settings()
    is_root = os.geteuid() == 0 if hasattr(os, "geteuid") else False

    dmi_path = "/sys/class/dmi/id/board_name"
    dmi_sysfs_readable = os.path.isfile(dmi_path) and os.access(dmi_path, os.R_OK)

    dmi_spec = ALLOWLISTED_COMMANDS["dmidecode_memory"]
    dmidecode_installed = os.name == "posix" and resolve_trusted_binary(dmi_spec) is not None

    sudo_works = False
    if is_root and dmidecode_installed:
        sudo_works = True
    elif settings.enable_sudo_dmidecode and dmidecode_installed and os.name == "posix":
        runner = executor or SafeCommandExecutor()
        res = runner.run("dmidecode_bios", use_sudo=True)
        sudo_works = res.status == "success"

    guidance = None
    if os.name == "posix" and not is_root and dmidecode_installed and not sudo_works:
        guidance = (
            "Detailed SMBIOS tables (DIMM slots, max RAM capacity) require read-only dmidecode access. "
            "NEXUS never runs as root. To enable non-interactive read-only access, add a scoped sudoers rule "
            "in /etc/sudoers.d/nexus-hardware (see scripts/setup-sudoers.sh) and set NEXUS_ENABLE_SUDO_DMIDECODE=true."
        )
    elif os.name != "posix":
        guidance = (
            "Running on a non-Linux host. Linux DMI/SMBIOS inspection (/sys/class/dmi/id, dmidecode) "
            "is unavailable on Windows."
        )

    return PrivilegeStatus(
        is_root=is_root,
        dmi_sysfs_readable=dmi_sysfs_readable,
        dmidecode_installed=dmidecode_installed,
        sudo_dmidecode_enabled=settings.enable_sudo_dmidecode,
        sudo_dmidecode_works=sudo_works,
        guidance=guidance,
    )
