"""Hardware inspection and Upgrade Advisor REST endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.hardware.aggregator import get_hardware_summary, get_live_telemetry
from app.hardware.cpu_service import inspect_cpu
from app.hardware.dmi_service import inspect_bios, inspect_motherboard, inspect_system
from app.hardware.gpu_service import inspect_gpu
from app.hardware.memory_service import inspect_memory, inspect_memory_slots
from app.hardware.network_os_service import inspect_network_hardware, inspect_os
from app.hardware.sensor_service import inspect_battery, inspect_temperatures
from app.hardware.storage_service import inspect_storage
from app.schemas.advisor import HardwareAdvisorReport
from app.schemas.hardware import (
    BIOSInfo,
    CPUInfo,
    GPUInfo,
    HardwareSummary,
    MemoryInfo,
    MemorySlotsInfo,
    MotherboardInfo,
    NetworkHardwareInfo,
    OSInfo,
    StorageInfo,
    SystemInfo,
    TemperatureInfo,
    BatteryInfo,
)
from app.services.advisor_service import build_advisor_report

router = APIRouter(prefix="/hardware")


@router.get("/summary", response_model=HardwareSummary)
def hardware_summary(refresh: bool = Query(default=False)) -> HardwareSummary:
    return get_hardware_summary(refresh=refresh)


@router.get("/live")
def hardware_live() -> dict:
    return get_live_telemetry()


@router.get("/cpu", response_model=CPUInfo)
def hardware_cpu() -> CPUInfo:
    return inspect_cpu()


@router.get("/memory", response_model=MemoryInfo)
def hardware_memory(include_slots: bool = Query(default=True)) -> MemoryInfo:
    return inspect_memory(include_slots=include_slots)


@router.get("/memory/slots", response_model=MemorySlotsInfo)
def hardware_memory_slots() -> MemorySlotsInfo:
    return inspect_memory_slots()


@router.get("/storage", response_model=StorageInfo)
def hardware_storage(include_partitions: bool = Query(default=True)) -> StorageInfo:
    return inspect_storage(include_partitions=include_partitions)


@router.get("/gpu", response_model=GPUInfo)
def hardware_gpu() -> GPUInfo:
    return inspect_gpu()


@router.get("/motherboard", response_model=MotherboardInfo)
def hardware_motherboard() -> MotherboardInfo:
    return inspect_motherboard()


@router.get("/bios", response_model=BIOSInfo)
def hardware_bios() -> BIOSInfo:
    return inspect_bios()


@router.get("/system", response_model=SystemInfo)
def hardware_system() -> SystemInfo:
    return inspect_system()


@router.get("/network", response_model=NetworkHardwareInfo)
def hardware_network() -> NetworkHardwareInfo:
    return inspect_network_hardware()


@router.get("/temperature", response_model=TemperatureInfo)
def hardware_temperature() -> TemperatureInfo:
    return inspect_temperatures()


@router.get("/battery", response_model=BatteryInfo)
def hardware_battery() -> BatteryInfo:
    return inspect_battery()


@router.get("/os", response_model=OSInfo)
def hardware_os() -> OSInfo:
    return inspect_os()


@router.get("/advisor", response_model=HardwareAdvisorReport)
def hardware_advisor(refresh: bool = Query(default=False)) -> HardwareAdvisorReport:
    summary = get_hardware_summary(refresh=refresh)
    return build_advisor_report(summary)
