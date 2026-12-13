"""Network hardware and Operating System inspection services."""

from __future__ import annotations

import os
import platform
import socket
import sys
import time
from pathlib import Path

import psutil

from app.hardware.capabilities import read_text_safe
from app.parsers.dmi_parser import parse_os_release
from app.schemas.hardware import (
    InspectionMetadata,
    NetworkHardwareInfo,
    NetworkInterfaceInfo,
    OSInfo,
)
from app.security.executor import SafeCommandExecutor


def inspect_network_hardware(executor: SafeCommandExecutor | None = None) -> NetworkHardwareInfo:
    """Inspect physical/virtual network interfaces and PCI network controllers."""
    start = time.perf_counter()
    runner = executor or SafeCommandExecutor()
    sources_checked = ["psutil.net_if_stats"]
    interfaces: list[NetworkInterfaceInfo] = []
    pci_controllers: list[str] = []

    stats = psutil.net_if_stats()
    addrs = psutil.net_if_addrs()

    if os.name == "posix":
        sources_checked.append("/sys/class/net")

    for name, st in stats.items():
        ipv4s = [a.address for a in addrs.get(name, []) if a.family == socket.AF_INET]
        lower = name.lower()
        iface_type = "unknown"
        driver = None

        if lower == "lo" or "loopback" in lower:
            iface_type = "loopback"
        elif os.path.isdir(f"/sys/class/net/{name}/wireless") or lower.startswith(("wl", "wi-fi", "wifi")):
            iface_type = "wifi"
        elif lower.startswith(("eth", "en", "ethernet")):
            iface_type = "ethernet"
        elif lower.startswith(("docker", "br-", "veth", "virbr", "tun", "tap")):
            iface_type = "virtual"

        if os.name == "posix":
            drv_link = Path(f"/sys/class/net/{name}/device/driver")
            if drv_link.is_symlink():
                try:
                    driver = drv_link.resolve().name
                except OSError:
                    driver = None

        interfaces.append(
            NetworkInterfaceInfo(
                name=name,
                is_up=bool(st.isup),
                speed_mbps=int(st.speed) if st.speed and st.speed > 0 else None,
                mtu=int(st.mtu) if st.mtu else None,
                interface_type=iface_type,
                driver=driver,
                ipv4_addresses=ipv4s,
            )
        )

    res_pci = runner.run("lspci_vmm")
    sources_checked.append("lspci -vmm")
    if res_pci.status == "success":
        for block in res_pci.stdout.strip().split("\n\n"):
            if "network controller" in block.lower() or "ethernet controller" in block.lower():
                kv = {}
                for line in block.splitlines():
                    if ":" in line:
                        k, v = line.split(":", 1)
                        kv[k.strip().lower()] = v.strip()
                desc = f"{kv.get('vendor', '')} {kv.get('device', '')}".strip()
                if desc:
                    pci_controllers.append(desc)

    elapsed = round((time.perf_counter() - start) * 1000.0, 2)
    return NetworkHardwareInfo(
        interfaces=interfaces,
        pci_controllers=pci_controllers,
        metadata=InspectionMetadata(
            source="psutil+/sys/class/net" if os.name == "posix" else "psutil",
            sources_checked=sources_checked,
            confidence="verified" if interfaces else "unavailable",
            status="verified" if interfaces else "unavailable",
            duration_ms=elapsed,
        ),
    )


def inspect_os() -> OSInfo:
    """Inspect OS distribution, kernel version, and architecture."""
    start = time.perf_counter()
    sys_name = platform.system()
    is_linux = sys_name.lower() == "linux"
    sources_checked = ["platform"]
    distro = sys_name
    distro_ver = platform.release()

    if is_linux:
        os_rel = read_text_safe("/etc/os-release")
        if os_rel:
            sources_checked.append("/etc/os-release")
            parsed = parse_os_release(os_rel)
            distro = parsed.get("pretty_name") or parsed.get("distribution") or distro
            distro_ver = parsed.get("distribution_version") or distro_ver

    elapsed = round((time.perf_counter() - start) * 1000.0, 2)
    return OSInfo(
        os_family=sys_name,
        distribution=distro,
        distribution_version=distro_ver,
        kernel_release=platform.release(),
        kernel_version=platform.version(),
        architecture=platform.machine(),
        python_version=sys.version.split()[0],
        is_linux=is_linux,
        metadata=InspectionMetadata(
            source="/etc/os-release+platform" if is_linux else "platform",
            sources_checked=sources_checked,
            confidence="verified",
            status="verified",
            duration_ms=elapsed,
        ),
    )
