"""Normalized hardware specification and telemetry Pydantic schemas."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field

ConfidenceLevel = Literal["verified", "partial", "unavailable"]
InspectionStatus = Literal["verified", "partial", "permission_denied", "unavailable", "error"]


class InspectionMetadata(BaseModel):
    """Provenance, verification status, and limitation metadata for every hardware report."""

    source: str | None = None
    sources_checked: list[str] = Field(default_factory=list)
    confidence: ConfidenceLevel = "unavailable"
    status: InspectionStatus = "unavailable"
    collected_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    duration_ms: float | None = None
    warnings: list[str] = Field(default_factory=list)
    missing_permissions: list[str] = Field(default_factory=list)
    unavailable_reason: str | None = None


class CPUInfo(BaseModel):
    manufacturer: str | None = None
    model: str | None = None
    architecture: str | None = None
    physical_cores: int | None = None
    logical_processors: int | None = None
    threads_per_core: int | None = None
    sockets: int | None = None
    current_frequency_mhz: float | None = None
    min_frequency_mhz: float | None = None
    max_frequency_mhz: float | None = None
    utilization_percent: float | None = None
    per_core_utilization: list[float] = Field(default_factory=list)
    virtualization: str | None = None
    l1_cache: str | None = None
    l2_cache: str | None = None
    l3_cache: str | None = None
    flags: list[str] = Field(default_factory=list)
    metadata: InspectionMetadata = Field(default_factory=InspectionMetadata)


class MemoryInfo(BaseModel):
    installed_bytes: int | None = None
    installed_gb: float | None = None
    usable_os_bytes: int | None = None
    usable_os_gb: float | None = None
    available_bytes: int | None = None
    available_gb: float | None = None
    used_bytes: int | None = None
    used_gb: float | None = None
    free_bytes: int | None = None
    free_gb: float | None = None
    utilization_percent: float | None = None
    swap_total_gb: float | None = None
    swap_used_gb: float | None = None
    swap_free_gb: float | None = None
    memory_type: str | None = None
    speed_mt_s: int | None = None
    memory_slots_total: int | None = None
    memory_slots_populated: int | None = None
    memory_slots_empty: int | None = None
    maximum_supported_gb: float | None = None
    maximum_capacity_source: str | None = None
    note_installed_vs_usable: str | None = None
    metadata: InspectionMetadata = Field(default_factory=InspectionMetadata)


class MemorySlot(BaseModel):
    locator: str
    bank_locator: str | None = None
    populated: bool = False
    size_gb: float | None = None
    memory_type: str | None = None
    form_factor: str | None = None
    speed_mt_s: int | None = None
    configured_speed_mt_s: int | None = None
    manufacturer: str | None = None
    part_number: str | None = None


class MemorySlotsInfo(BaseModel):
    total_slots: int | None = None
    populated_slots: int | None = None
    empty_slots: int | None = None
    maximum_supported_gb: float | None = None
    error_correction: str | None = None
    slots: list[MemorySlot] = Field(default_factory=list)
    dmi_accessible: bool = False
    permission_guidance: str | None = None
    metadata: InspectionMetadata = Field(default_factory=InspectionMetadata)


class StoragePartition(BaseModel):
    name: str
    device_path: str | None = None
    mountpoint: str | None = None
    filesystem: str | None = None
    size_gb: float | None = None
    used_gb: float | None = None
    free_gb: float | None = None
    utilization_percent: float | None = None


class StorageDevice(BaseModel):
    name: str
    device_path: str | None = None
    model: str | None = None
    vendor: str | None = None
    capacity_gb: float | None = None
    transport: str | None = None
    media_type: Literal["NVMe SSD", "SATA SSD", "SSD", "HDD", "Removable", "Unknown"] = "Unknown"
    rotational: bool | None = None
    removable: bool | None = None
    smart_health: str | None = None
    partitions: list[StoragePartition] = Field(default_factory=list)


class StorageInfo(BaseModel):
    devices: list[StorageDevice] = Field(default_factory=list)
    total_physical_gb: float | None = None
    total_mounted_gb: float | None = None
    used_mounted_gb: float | None = None
    free_mounted_gb: float | None = None
    nvme_count: int = 0
    sata_ssd_count: int = 0
    hdd_count: int = 0
    metadata: InspectionMetadata = Field(default_factory=InspectionMetadata)


class GPUDevice(BaseModel):
    index: int = 0
    manufacturer: str | None = None
    model: str | None = None
    pci_slot: str | None = None
    pci_device_id: str | None = None
    classification: Literal["integrated", "discrete", "virtual", "unknown"] = "unknown"
    driver: str | None = None
    vram_total_mb: int | None = None
    vram_used_mb: int | None = None
    vram_note: str | None = None
    utilization_percent: float | None = None
    temperature_c: float | None = None


class GPUInfo(BaseModel):
    gpus: list[GPUDevice] = Field(default_factory=list)
    gpu_count: int = 0
    has_discrete_gpu: bool = False
    cuda_available_hint: bool = False
    metadata: InspectionMetadata = Field(default_factory=InspectionMetadata)


class MotherboardInfo(BaseModel):
    manufacturer: str | None = None
    product_name: str | None = None
    version: str | None = None
    chassis_type: str | None = None
    serial_redacted: bool = True
    serial_available: bool = False
    metadata: InspectionMetadata = Field(default_factory=InspectionMetadata)


class BIOSInfo(BaseModel):
    vendor: str | None = None
    version: str | None = None
    release_date: str | None = None
    uefi_boot: bool | None = None
    secure_boot: str | None = None
    firmware_revision: str | None = None
    metadata: InspectionMetadata = Field(default_factory=InspectionMetadata)


class SystemInfo(BaseModel):
    hostname: str | None = None
    system_vendor: str | None = None
    product_name: str | None = None
    product_family: str | None = None
    sku_number: str | None = None
    uptime_seconds: int | None = None
    uptime_human: str | None = None
    boot_time: str | None = None
    is_virtual_machine: bool | None = None
    hypervisor: str | None = None
    metadata: InspectionMetadata = Field(default_factory=InspectionMetadata)


class NetworkInterfaceInfo(BaseModel):
    name: str
    is_up: bool | None = None
    speed_mbps: int | None = None
    mtu: int | None = None
    interface_type: Literal["ethernet", "wifi", "loopback", "virtual", "unknown"] = "unknown"
    driver: str | None = None
    pci_description: str | None = None
    ipv4_addresses: list[str] = Field(default_factory=list)


class NetworkHardwareInfo(BaseModel):
    interfaces: list[NetworkInterfaceInfo] = Field(default_factory=list)
    pci_controllers: list[str] = Field(default_factory=list)
    metadata: InspectionMetadata = Field(default_factory=InspectionMetadata)


class ThermalSensor(BaseModel):
    label: str
    source: str
    current_c: float | None = None
    high_c: float | None = None
    critical_c: float | None = None
    status: Literal["normal", "warm", "hot", "critical", "unavailable"] = "unavailable"


class TemperatureInfo(BaseModel):
    sensors: list[ThermalSensor] = Field(default_factory=list)
    max_temp_c: float | None = None
    overheating_risk: Literal["none", "elevated", "high", "unknown"] = "unknown"
    metadata: InspectionMetadata = Field(default_factory=InspectionMetadata)


class BatteryInfo(BaseModel):
    present: bool | None = None
    name: str | None = None
    manufacturer: str | None = None
    model_name: str | None = None
    status: str | None = None
    charge_percent: float | None = None
    plugged_in: bool | None = None
    design_capacity_wh: float | None = None
    full_charge_capacity_wh: float | None = None
    health_percent: float | None = None
    cycle_count: int | None = None
    time_remaining_minutes: int | None = None
    metadata: InspectionMetadata = Field(default_factory=InspectionMetadata)


class OSInfo(BaseModel):
    os_family: str | None = None
    distribution: str | None = None
    distribution_version: str | None = None
    kernel_release: str | None = None
    kernel_version: str | None = None
    architecture: str | None = None
    python_version: str | None = None
    is_linux: bool = False
    metadata: InspectionMetadata = Field(default_factory=InspectionMetadata)


class CapabilityReport(BaseModel):
    os_platform: str
    is_linux: bool
    distribution: str | None = None
    kernel_release: str | None = None
    architecture: str
    proc_accessible: bool
    sys_accessible: bool
    dmi_sysfs_accessible: bool
    is_root: bool
    sudo_dmidecode_allowed: bool
    available_tools: dict[str, str | None]
    missing_tools: list[str]
    notes: list[str] = Field(default_factory=list)


class HardwareSummary(BaseModel):
    os: OSInfo
    system: SystemInfo
    cpu: CPUInfo
    memory: MemoryInfo
    memory_slots: MemorySlotsInfo
    storage: StorageInfo
    gpu: GPUInfo
    motherboard: MotherboardInfo
    bios: BIOSInfo
    network: NetworkHardwareInfo
    temperature: TemperatureInfo
    battery: BatteryInfo
    capabilities: CapabilityReport
    generated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
