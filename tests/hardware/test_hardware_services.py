"""Mocked Linux hardware inspection service tests across distros, missing tools, and permission states."""

from __future__ import annotations

import json
from unittest.mock import MagicMock

from app.hardware.cpu_service import inspect_cpu
from app.hardware.dmi_service import inspect_bios, inspect_motherboard
from app.hardware.gpu_service import inspect_gpu
from app.hardware.memory_service import inspect_memory, inspect_memory_slots
from app.hardware.sensor_service import inspect_temperatures
from app.hardware.storage_service import inspect_storage
from app.schemas.hardware import (
    BIOSInfo,
    CPUInfo,
    CapabilityReport,
    GPUDevice,
    GPUInfo,
    HardwareSummary,
    InspectionMetadata,
    MemoryInfo,
    MemorySlot,
    MemorySlotsInfo,
    MotherboardInfo,
    NetworkHardwareInfo,
    OSInfo,
    StorageDevice,
    StorageInfo,
    SystemInfo,
    TemperatureInfo,
    BatteryInfo,
)
from app.security.executor import CommandExecutionResult
from app.services.advisor_service import build_advisor_report


def _fake_executor(responses: dict[str, CommandExecutionResult]) -> MagicMock:
    runner = MagicMock()
    runner.run.side_effect = lambda cmd_id, use_sudo=False: responses.get(
        cmd_id,
        CommandExecutionResult(command_id=cmd_id, argv=[], status="missing_binary", error_message="missing"),
    )
    return runner


def test_cpu_inspection_with_lscpu_fixture():
    lscpu_payload = json.dumps(
        {
            "lscpu": [
                {"field": "Architecture:", "data": "x86_64"},
                {"field": "Vendor ID:", "data": "GenuineIntel"},
                {"field": "Model name:", "data": "Intel(R) Core(TM) i7-1360P"},
                {"field": "CPU(s):", "data": "16"},
                {"field": "Core(s) per socket:", "data": "12"},
                {"field": "CPU max MHz:", "data": "5000.0"},
                {"field": "Virtualization:", "data": "VT-x"},
            ]
        }
    )
    runner = _fake_executor(
        {"lscpu_json": CommandExecutionResult(command_id="lscpu_json", argv=["lscpu", "-J"], status="success", stdout=lscpu_payload)}
    )
    cpu = inspect_cpu(runner)
    assert cpu.manufacturer == "Intel"
    assert "i7-1360P" in (cpu.model or "")
    assert cpu.physical_cores == 12
    assert cpu.metadata.confidence == "verified"


def test_memory_inspection_dmidecode_permission_denied_vs_permitted():
    free_out = "Mem: 16777216000 5000000000 5000000000 0 1000000000 10737418240\nSwap: 0 0 0\n"
    dmi_out = """Handle 0x0010, DMI type 16, 23 bytes
Physical Memory Array
\tMaximum Capacity: 64 GB
\tNumber Of Devices: 2

Handle 0x0011, DMI type 17, 92 bytes
Memory Device
\tSize: 16 GB
\tLocator: SODIMM0
\tType: DDR5
\tSpeed: 4800 MT/s

Handle 0x0012, DMI type 17, 92 bytes
Memory Device
\tSize: No Module Installed
\tLocator: SODIMM1
"""
    # Case 1: Permission denied for dmidecode
    runner_denied = _fake_executor(
        {
            "free_bytes": CommandExecutionResult(command_id="free_bytes", argv=["free", "-b"], status="success", stdout=free_out),
            "dmidecode_memory": CommandExecutionResult(
                command_id="dmidecode_memory",
                argv=["dmidecode", "-t", "memory"],
                status="permission_denied",
                error_message="Permission denied",
            ),
        }
    )
    mem_denied = inspect_memory(runner_denied, include_slots=True)
    assert mem_denied.usable_os_gb == 15.62
    assert mem_denied.installed_gb is None
    assert mem_denied.maximum_supported_gb is None
    assert mem_denied.metadata.confidence == "partial"

    slots_denied = inspect_memory_slots(runner_denied)
    assert slots_denied.dmi_accessible is False
    assert slots_denied.metadata.status == "permission_denied"
    assert slots_denied.permission_guidance is not None

    # Case 2: Permitted dmidecode
    runner_ok = _fake_executor(
        {
            "free_bytes": CommandExecutionResult(command_id="free_bytes", argv=["free", "-b"], status="success", stdout=free_out),
            "dmidecode_memory": CommandExecutionResult(
                command_id="dmidecode_memory",
                argv=["dmidecode", "-t", "memory"],
                status="success",
                stdout=dmi_out,
            ),
        }
    )
    mem_ok = inspect_memory(runner_ok, include_slots=True)
    assert mem_ok.installed_gb == 16.0
    assert mem_ok.usable_os_gb == 15.62
    assert mem_ok.memory_slots_total == 2
    assert mem_ok.memory_slots_empty == 1
    assert mem_ok.maximum_supported_gb == 64.0
    assert mem_ok.metadata.confidence == "verified"


def test_storage_and_gpu_and_missing_commands():
    lsblk_out = json.dumps(
        {
            "blockdevices": [
                {
                    "name": "nvme0n1",
                    "path": "/dev/nvme0n1",
                    "size": 1024209543168,
                    "type": "disk",
                    "model": "WD Black SN850X",
                    "rota": False,
                    "tran": "nvme",
                    "rm": False,
                    "children": [],
                }
            ]
        }
    )
    lspci_vmm = "Slot:\t00:02.0\nClass:\tVGA compatible controller [0300]\nVendor:\tIntel Corporation [8086]\nDevice:\tIris Xe Graphics [a7a0]\n\nSlot:\t01:00.0\nClass:\t3D controller [0302]\nVendor:\tNVIDIA Corporation [10de]\nDevice:\tGeForce RTX 4060 Laptop GPU [28e0]\n"
    nv_csv = "0, NVIDIA GeForce RTX 4060 Laptop GPU, 550.54.14, 8192, 1024, 15, 52"

    runner = _fake_executor(
        {
            "lsblk_json": CommandExecutionResult(command_id="lsblk_json", argv=["lsblk"], status="success", stdout=lsblk_out),
            "df_bytes": CommandExecutionResult(command_id="df_bytes", argv=["df"], status="success", stdout="Filesystem 1B-blocks Used Available Capacity Mounted on\n"),
            "lspci_vmm": CommandExecutionResult(command_id="lspci_vmm", argv=["lspci"], status="success", stdout=lspci_vmm),
            "lspci_nnk": CommandExecutionResult(command_id="lspci_nnk", argv=["lspci"], status="success", stdout="01:00.0 3D controller: NVIDIA\n\tKernel driver in use: nvidia\n"),
            "nvidia_smi": CommandExecutionResult(command_id="nvidia_smi", argv=["nvidia-smi"], status="success", stdout=nv_csv),
        }
    )

    st = inspect_storage(runner)
    assert st.nvme_count == 1
    assert st.devices[0].media_type == "NVMe SSD"

    gpu = inspect_gpu(runner)
    assert gpu.gpu_count == 2
    assert gpu.has_discrete_gpu is True
    assert gpu.cuda_available_hint is True
    assert gpu.gpus[0].vram_total_mb is None  # Integrated GPU doesn't fake VRAM
    assert gpu.gpus[1].vram_total_mb == 8192

    # Missing all Linux commands gracefully
    empty_runner = _fake_executor({})
    mobo = inspect_motherboard(empty_runner)
    bios = inspect_bios(empty_runner)
    temps = inspect_temperatures(empty_runner)
    assert mobo.metadata.status in ("unavailable", "partial", "verified")
    assert bios.metadata.status in ("unavailable", "partial", "verified")
    assert temps.overheating_risk in ("none", "elevated", "high", "unknown")


def test_advisor_evidence_grounded_recommendations():
    summary = HardwareSummary(
        os=OSInfo(os_family="Linux", distribution="Ubuntu 24.04", is_linux=True),
        system=SystemInfo(hostname="thinkpad"),
        cpu=CPUInfo(manufacturer="Intel", model="Core i7-1360P", physical_cores=12, logical_processors=16),
        memory=MemoryInfo(installed_gb=16.0, usable_os_gb=15.6, available_gb=9.0, memory_type="DDR5", speed_mt_s=5200),
        memory_slots=MemorySlotsInfo(
            total_slots=2,
            populated_slots=1,
            empty_slots=1,
            maximum_supported_gb=64.0,
            dmi_accessible=True,
            slots=[MemorySlot(locator="DIMM A", populated=True, size_gb=16.0), MemorySlot(locator="DIMM B", populated=False)],
        ),
        storage=StorageInfo(
            devices=[StorageDevice(name="nvme0n1", capacity_gb=512.0, media_type="NVMe SSD", transport="NVME")],
            nvme_count=1,
            total_mounted_gb=500.0,
            free_mounted_gb=250.0,
        ),
        gpu=GPUInfo(
            gpus=[GPUDevice(manufacturer="NVIDIA", model="RTX 4060", classification="discrete", vram_total_mb=8192)],
            gpu_count=1,
            has_discrete_gpu=True,
            cuda_available_hint=True,
        ),
        motherboard=MotherboardInfo(manufacturer="LENOVO", product_name="21HM"),
        bios=BIOSInfo(vendor="LENOVO", version="1.25", uefi_boot=True),
        network=NetworkHardwareInfo(),
        temperature=TemperatureInfo(overheating_risk="none"),
        battery=BatteryInfo(present=True, charge_percent=85.0),
        capabilities=CapabilityReport(
            os_platform="Linux",
            is_linux=True,
            architecture="x86_64",
            proc_accessible=True,
            sys_accessible=True,
            dmi_sysfs_accessible=True,
            is_root=False,
            sudo_dmidecode_allowed=True,
            available_tools={},
            missing_tools=[],
        ),
    )
    report = build_advisor_report(summary)
    ram_rec = next(u for u in report.upgrades if u.category == "memory")
    assert ram_rec.compatibility_confidence == "moderate"
    assert "64.0 GB" in ram_rec.potential_upgrade
    llm_work = next(w for w in report.workloads if "Local LLM" in w.workload)
    assert llm_work.suitability == "suitable"
