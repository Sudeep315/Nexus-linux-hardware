"""Motherboard, BIOS/UEFI, and System platform inspection via /sys/class/dmi/id and dmidecode."""

from __future__ import annotations

import os
import platform
import socket
import time
from datetime import datetime, timezone

import psutil

from app.core.config import get_settings
from app.hardware.capabilities import read_text_safe
from app.parsers.dmi_parser import parse_dmidecode_baseboard, parse_dmidecode_bios, parse_dmidecode_system
from app.schemas.hardware import BIOSInfo, InspectionMetadata, MotherboardInfo, SystemInfo
from app.security.executor import SafeCommandExecutor


def _read_sysfs_dmi(field: str) -> str | None:
    val = read_text_safe(f"/sys/class/dmi/id/{field}")
    if not val:
        return None
    if val.lower() in ("to be filled by o.e.m.", "not specified", "default string", "none", "unknown"):
        return None
    return val


def _use_sudo() -> bool:
    settings = get_settings()
    return bool(settings.enable_sudo_dmidecode and os.name == "posix" and (not hasattr(os, "geteuid") or os.geteuid() != 0))


def inspect_motherboard(executor: SafeCommandExecutor | None = None) -> MotherboardInfo:
    """Inspect motherboard manufacturer, product, and version with serial redaction."""
    start = time.perf_counter()
    runner = executor or SafeCommandExecutor()
    settings = get_settings()
    sources_checked = ["/sys/class/dmi/id"]
    warnings: list[str] = []
    missing_perms: list[str] = []

    vendor = _read_sysfs_dmi("board_vendor")
    product = _read_sysfs_dmi("board_name")
    version = _read_sysfs_dmi("board_version")
    chassis_type = _read_sysfs_dmi("chassis_type")
    serial_avail = _read_sysfs_dmi("board_serial") is not None
    source = "/sys/class/dmi/id" if (vendor or product) else None

    if not (vendor and product):
        sources_checked.append("dmidecode -t baseboard")
        res = runner.run("dmidecode_baseboard", use_sudo=_use_sudo())
        if res.status == "success":
            parsed = parse_dmidecode_baseboard(res.stdout)
            vendor = vendor or parsed.get("manufacturer")
            product = product or parsed.get("product_name")
            version = version or parsed.get("version")
            serial_avail = serial_avail or bool(parsed.get("serial_available"))
            source = f"{source}+dmidecode" if source else "dmidecode"
        elif res.status == "permission_denied":
            missing_perms.append("dmidecode requires root or scoped sudoers permission")
        elif res.error_message:
            warnings.append(res.error_message)

    confidence = "verified" if (vendor and product) else ("partial" if (vendor or product) else "unavailable")
    status = "verified" if confidence == "verified" else ("partial" if confidence == "partial" else ("permission_denied" if missing_perms else "unavailable"))
    elapsed = round((time.perf_counter() - start) * 1000.0, 2)

    return MotherboardInfo(
        manufacturer=vendor,
        product_name=product,
        version=version,
        chassis_type=chassis_type,
        serial_redacted=settings.privacy_redact_serials,
        serial_available=serial_avail,
        metadata=InspectionMetadata(
            source=source,
            sources_checked=sources_checked,
            confidence=confidence,
            status=status,
            duration_ms=elapsed,
            warnings=warnings,
            missing_permissions=missing_perms,
            unavailable_reason="Motherboard DMI attributes unavailable on this host." if confidence == "unavailable" else None,
        ),
    )


def inspect_bios(executor: SafeCommandExecutor | None = None) -> BIOSInfo:
    """Inspect BIOS/UEFI vendor, version, release date, and EFI boot status."""
    start = time.perf_counter()
    runner = executor or SafeCommandExecutor()
    sources_checked = ["/sys/class/dmi/id", "/sys/firmware/efi"]
    warnings: list[str] = []
    missing_perms: list[str] = []

    vendor = _read_sysfs_dmi("bios_vendor")
    version = _read_sysfs_dmi("bios_version")
    release_date = _read_sysfs_dmi("bios_date")
    fw_rev = _read_sysfs_dmi("bios_release")
    uefi_boot = os.path.isdir("/sys/firmware/efi") if os.name == "posix" else None
    source = "/sys/class/dmi/id" if (vendor or version) else None

    if not (vendor and version):
        sources_checked.append("dmidecode -t bios")
        res = runner.run("dmidecode_bios", use_sudo=_use_sudo())
        if res.status == "success":
            parsed = parse_dmidecode_bios(res.stdout)
            vendor = vendor or parsed.get("vendor")
            version = version or parsed.get("version")
            release_date = release_date or parsed.get("release_date")
            fw_rev = fw_rev or parsed.get("firmware_revision")
            if uefi_boot is None:
                uefi_boot = parsed.get("uefi_boot")
            source = f"{source}+dmidecode" if source else "dmidecode"
        elif res.status == "permission_denied":
            missing_perms.append("dmidecode requires root or scoped sudoers permission")
        elif res.error_message:
            warnings.append(res.error_message)

    confidence = "verified" if (vendor and version) else ("partial" if (vendor or version or uefi_boot is not None) else "unavailable")
    status = "verified" if confidence == "verified" else ("partial" if confidence == "partial" else "unavailable")
    elapsed = round((time.perf_counter() - start) * 1000.0, 2)

    return BIOSInfo(
        vendor=vendor,
        version=version,
        release_date=release_date,
        uefi_boot=uefi_boot,
        firmware_revision=fw_rev,
        metadata=InspectionMetadata(
            source=source or ("/sys/firmware/efi" if uefi_boot is not None else None),
            sources_checked=sources_checked,
            confidence=confidence,
            status=status,
            duration_ms=elapsed,
            warnings=warnings,
            missing_permissions=missing_perms,
            unavailable_reason="BIOS/UEFI DMI attributes unavailable on this host." if confidence == "unavailable" else None,
        ),
    )


def _format_uptime(seconds: int) -> str:
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    mins, _ = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours or days:
        parts.append(f"{hours}h")
    parts.append(f"{mins}m")
    return " ".join(parts)


def inspect_system(executor: SafeCommandExecutor | None = None) -> SystemInfo:
    """Inspect system vendor, product model, uptime, and VM detection."""
    start = time.perf_counter()
    runner = executor or SafeCommandExecutor()
    sources_checked = ["/sys/class/dmi/id", "psutil"]
    warnings: list[str] = []

    vendor = _read_sysfs_dmi("sys_vendor")
    product = _read_sysfs_dmi("product_name")
    family = _read_sysfs_dmi("product_family")
    sku = _read_sysfs_dmi("product_sku")
    is_vm = None
    hypervisor = None
    source = "/sys/class/dmi/id" if (vendor or product) else "psutil"

    if not (vendor and product) and os.name == "posix":
        sources_checked.append("dmidecode -t system")
        res = runner.run("dmidecode_system", use_sudo=_use_sudo())
        if res.status == "success":
            parsed = parse_dmidecode_system(res.stdout)
            vendor = vendor or parsed.get("system_vendor")
            product = product or parsed.get("product_name")
            family = family or parsed.get("product_family")
            sku = sku or parsed.get("sku_number")
            is_vm = parsed.get("is_virtual_machine")
            hypervisor = parsed.get("hypervisor")
            source = "dmidecode"

    if is_vm is None and (vendor or product):
        combined = f"{vendor or ''} {product or ''}".lower()
        vm_markers = ("qemu", "kvm", "vmware", "virtualbox", "xen", "bochs", "hyper-v")
        is_vm = any(m in combined for m in vm_markers)
        hypervisor = next((m.upper() for m in vm_markers if m in combined), None) if is_vm else None

    boot_ts = psutil.boot_time()
    uptime_sec = max(0, int(time.time() - boot_ts))
    boot_iso = datetime.fromtimestamp(boot_ts, tz=timezone.utc).isoformat()

    elapsed = round((time.perf_counter() - start) * 1000.0, 2)
    confidence = "verified" if (vendor and product) else "partial"

    return SystemInfo(
        hostname=socket.gethostname(),
        system_vendor=vendor,
        product_name=product,
        product_family=family,
        sku_number=sku,
        uptime_seconds=uptime_sec,
        uptime_human=_format_uptime(uptime_sec),
        boot_time=boot_iso,
        is_virtual_machine=is_vm,
        hypervisor=hypervisor,
        metadata=InspectionMetadata(
            source=source,
            sources_checked=sources_checked,
            confidence=confidence,
            status=confidence,
            duration_ms=elapsed,
            warnings=warnings,
        ),
    )
