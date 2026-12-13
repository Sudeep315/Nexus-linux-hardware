"""Parsers for dmidecode baseboard, bios, and system SMBIOS tables."""

from __future__ import annotations

import re
from typing import Any


def _clean_dmi_val(val: str | None) -> str | None:
    if not val:
        return None
    low = val.strip().lower()
    if low in ("to be filled by o.e.m.", "not specified", "none", "default string", "unknown", ""):
        return None
    return val.strip()


def _parse_kv_section(stdout: str) -> dict[str, str]:
    kv: dict[str, str] = {}
    for line in stdout.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            kv[k.strip().lower()] = v.strip()
    return kv


def parse_dmidecode_baseboard(stdout: str) -> dict[str, Any]:
    if not stdout.strip():
        return {}
    kv = _parse_kv_section(stdout)
    serial = _clean_dmi_val(kv.get("serial number"))
    return {
        "manufacturer": _clean_dmi_val(kv.get("manufacturer")),
        "product_name": _clean_dmi_val(kv.get("product name")),
        "version": _clean_dmi_val(kv.get("version")),
        "serial_available": serial is not None,
    }


def parse_dmidecode_bios(stdout: str) -> dict[str, Any]:
    if not stdout.strip():
        return {}
    kv = _parse_kv_section(stdout)
    uefi_hint = "uefi is supported" in stdout.lower()
    return {
        "vendor": _clean_dmi_val(kv.get("vendor")),
        "version": _clean_dmi_val(kv.get("version")),
        "release_date": _clean_dmi_val(kv.get("release date")),
        "firmware_revision": _clean_dmi_val(kv.get("firmware revision") or kv.get("bios revision")),
        "uefi_boot": True if uefi_hint else None,
    }


def parse_dmidecode_system(stdout: str) -> dict[str, Any]:
    if not stdout.strip():
        return {}
    kv = _parse_kv_section(stdout)
    vendor = _clean_dmi_val(kv.get("manufacturer"))
    product = _clean_dmi_val(kv.get("product name"))
    vm_markers = ("qemu", "kvm", "vmware", "virtualbox", "xen", "bochs", "hyper-v", "microsoft corporation")
    combined = f"{vendor or ''} {product or ''}".lower()
    is_vm = any(m in combined for m in vm_markers) if combined.strip() else None
    hypervisor = next((m.upper() for m in vm_markers if m in combined), None) if is_vm else None
    return {
        "system_vendor": vendor,
        "product_name": product,
        "product_family": _clean_dmi_val(kv.get("family")),
        "sku_number": _clean_dmi_val(kv.get("sku number")),
        "is_virtual_machine": is_vm,
        "hypervisor": hypervisor,
    }


def parse_os_release(content: str) -> dict[str, str | None]:
    """Parse `/etc/os-release` key=value lines."""
    if not content.strip():
        return {}
    kv: dict[str, str] = {}
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        kv[k.strip()] = re.sub(r'^["\']|["\']$', "", v.strip())
    return {
        "distribution": kv.get("NAME") or kv.get("ID"),
        "distribution_version": kv.get("VERSION_ID") or kv.get("VERSION"),
        "pretty_name": kv.get("PRETTY_NAME"),
    }
