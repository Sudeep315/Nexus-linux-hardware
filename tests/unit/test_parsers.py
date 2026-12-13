"""Unit tests for structured Linux hardware output parsers."""

from __future__ import annotations

import json

from app.parsers.cpu_parser import parse_lscpu_json, parse_lscpu_text, parse_proc_cpuinfo
from app.parsers.dmi_parser import (
    parse_dmidecode_baseboard,
    parse_dmidecode_bios,
    parse_dmidecode_system,
    parse_os_release,
)
from app.parsers.gpu_parser import parse_lspci_nnk_drivers, parse_lspci_vmm, parse_nvidia_smi_csv
from app.parsers.memory_parser import parse_dmidecode_memory, parse_free_bytes, parse_proc_meminfo
from app.parsers.sensor_parser import classify_temp, parse_sensors_json
from app.parsers.storage_parser import parse_df_bytes, parse_lsblk_json


def test_parse_lscpu_json_and_text():
    sample_json = json.dumps(
        {
            "lscpu": [
                {"field": "Architecture:", "data": "x86_64"},
                {"field": "Vendor ID:", "data": "GenuineIntel"},
                {"field": "Model name:", "data": "13th Gen Intel(R) Core(TM) i7-1360P"},
                {"field": "CPU(s):", "data": "16"},
                {"field": "Thread(s) per core:", "data": "2"},
                {"field": "Core(s) per socket:", "data": "12"},
                {"field": "Socket(s):", "data": "1"},
                {"field": "CPU max MHz:", "data": "5000.0000"},
                {"field": "Virtualization:", "data": "VT-x"},
                {"field": "L3 cache:", "data": "18 MiB"},
                {"field": "Flags:", "data": "fpu vme de avx2 vmx"},
            ]
        }
    )
    parsed = parse_lscpu_json(sample_json)
    assert parsed["manufacturer"] == "Intel"
    assert "i7-1360P" in parsed["model"]
    assert parsed["architecture"] == "x86_64"
    assert parsed["physical_cores"] == 12
    assert parsed["logical_processors"] == 16
    assert parsed["max_frequency_mhz"] == 5000.0
    assert parsed["virtualization"] == "VT-x"
    assert "avx2" in parsed["flags"]

    text_parsed = parse_lscpu_text("Architecture: x86_64\nVendor ID: AuthenticAMD\nModel name: AMD Ryzen 7 7840U\nCPU(s): 16\nCore(s) per socket: 8\nSocket(s): 1\n")
    assert text_parsed["manufacturer"] == "AMD"
    assert text_parsed["physical_cores"] == 8


def test_parse_proc_cpuinfo_and_malformed():
    raw = """processor\t: 0
vendor_id\t: GenuineIntel
model name\t: Intel Core Ultra 7 155H
cpu MHz\t\t: 2400.12
cpu cores\t: 16
flags\t\t: lm avx2 vmx
"""
    parsed = parse_proc_cpuinfo(raw)
    assert parsed["manufacturer"] == "Intel"
    assert parsed["current_frequency_mhz"] == 2400.12
    assert parse_lscpu_text("") == {}


def test_parse_memory_free_meminfo_and_dmidecode():
    free_out = """               total        used        free      shared  buff/cache   available
Mem:     16777216000  6442450944  5368709120   536870912  4966055936  9663676416
Swap:     4294967296           0  4294967296
"""
    f_parsed = parse_free_bytes(free_out)
    assert f_parsed["usable_os_gb"] == 15.62
    assert f_parsed["available_gb"] == 9.0
    assert f_parsed["swap_total_gb"] == 4.0

    meminfo = "MemTotal:       16384000 kB\nMemFree:         4096000 kB\nMemAvailable:    8192000 kB\nSwapTotal:       2097152 kB\nSwapFree:        2097152 kB\n"
    m_parsed = parse_proc_meminfo(meminfo)
    assert m_parsed["usable_os_gb"] == 15.62
    assert m_parsed["available_gb"] == 7.81

    dmi_out = """Handle 0x0010, DMI type 16, 23 bytes
Physical Memory Array
\tLocation: System Board Or Motherboard
\tError Correction Type: None
\tMaximum Capacity: 64 GB
\tNumber Of Devices: 2

Handle 0x0011, DMI type 17, 92 bytes
Memory Device
\tSize: 16 GB
\tForm Factor: SODIMM
\tLocator: DIMM A
\tBank Locator: BANK 0
\tType: DDR5
\tSpeed: 5600 MT/s
\tConfigured Memory Speed: 5600 MT/s
\tManufacturer: Crucial
\tPart Number: CT16G56C46S5

Handle 0x0012, DMI type 17, 92 bytes
Memory Device
\tSize: No Module Installed
\tForm Factor: Unknown
\tLocator: DIMM B
\tBank Locator: BANK 1
\tType: Unknown
"""
    dmi = parse_dmidecode_memory(dmi_out)
    assert dmi["maximum_supported_gb"] == 64.0
    assert dmi["total_slots"] == 2
    assert dmi["populated_slots"] == 1
    assert dmi["empty_slots"] == 1
    assert dmi["installed_gb"] == 16.0
    assert dmi["slots"][0]["memory_type"] == "DDR5"
    assert dmi["slots"][1]["populated"] is False


def test_parse_storage_lsblk_and_df():
    df_out = "Filesystem 1B-blocks Used Available Capacity Mounted on\n/dev/nvme0n1p2 500107862016 150000000000 350107862016 30% /\n"
    df_map = parse_df_bytes(df_out)
    assert "/" in df_map

    lsblk_out = json.dumps(
        {
            "blockdevices": [
                {
                    "name": "nvme0n1",
                    "path": "/dev/nvme0n1",
                    "size": 512110190592,
                    "type": "disk",
                    "model": "Samsung SSD 980 PRO",
                    "rota": False,
                    "tran": "nvme",
                    "rm": False,
                    "children": [
                        {
                            "name": "nvme0n1p2",
                            "path": "/dev/nvme0n1p2",
                            "size": 500107862016,
                            "type": "part",
                            "mountpoint": "/",
                            "fstype": "ext4",
                        }
                    ],
                },
                {
                    "name": "sda",
                    "path": "/dev/sda",
                    "size": 1000204886016,
                    "type": "disk",
                    "model": "WDC WD10EZEX",
                    "rota": True,
                    "tran": "sata",
                    "rm": False,
                    "children": [],
                },
            ]
        }
    )
    devs = parse_lsblk_json(lsblk_out, df_mounts=df_map)
    assert len(devs) == 2
    assert devs[0]["media_type"] == "NVMe SSD"
    assert devs[0]["partitions"][0]["mountpoint"] == "/"
    assert devs[1]["media_type"] == "HDD"
    assert devs[1]["rotational"] is True


def test_parse_gpu_lspci_and_nvidia_smi():
    vmm = """Slot:\t00:02.0
Class:\tVGA compatible controller [0300]
Vendor:\tIntel Corporation [8086]
Device:\tRaptor Lake-P [Iris Xe Graphics] [a7a0]

Slot:\t01:00.0
Class:\t3D controller [0302]
Vendor:\tNVIDIA Corporation [10de]
Device:\tGA107M [GeForce RTX 3050 Mobile] [25a2]
"""
    gpus = parse_lspci_vmm(vmm)
    assert len(gpus) == 2
    assert gpus[0]["manufacturer"] == "Intel"
    assert gpus[0]["classification"] == "integrated"
    assert gpus[1]["manufacturer"] == "NVIDIA"
    assert gpus[1]["classification"] == "discrete"

    nnk = "01:00.0 3D controller [0302]: NVIDIA Corporation\n\tKernel driver in use: nvidia\n"
    drv = parse_lspci_nnk_drivers(nnk)
    assert drv["01:00.0"] == "nvidia"

    nv = parse_nvidia_smi_csv("0, NVIDIA GeForce RTX 3050 Laptop GPU, 550.54.14, 4096, 512, 12, 49")
    assert nv[0]["vram_total_mb"] == 4096
    assert nv[0]["temperature_c"] == 49.0


def test_parse_dmi_os_and_sensors():
    board = parse_dmidecode_baseboard("Manufacturer: LENOVO\nProduct Name: 21HMCTO1WW\nVersion: SDK0T76461\nSerial Number: PF4XYZ\n")
    assert board["manufacturer"] == "LENOVO"
    assert board["serial_available"] is True

    bios = parse_dmidecode_bios("Vendor: LENOVO\nVersion: N3XET50W (1.25 )\nRelease Date: 01/15/2024\n\tUEFI is supported\n")
    assert bios["uefi_boot"] is True

    sys_dmi = parse_dmidecode_system("Manufacturer: QEMU\nProduct Name: Standard PC (Q35)\n")
    assert sys_dmi["is_virtual_machine"] is True
    assert sys_dmi["hypervisor"] == "QEMU"

    os_rel = parse_os_release('NAME="Ubuntu"\nVERSION="24.04.1 LTS"\nPRETTY_NAME="Ubuntu 24.04.1 LTS"\n')
    assert os_rel["pretty_name"] == "Ubuntu 24.04.1 LTS"

    sensors_raw = json.dumps({"coretemp-isa-0000": {"Package id 0": {"temp1_input": 58.5, "temp1_max": 85.0, "temp1_crit": 100.0}}})
    parsed_s = parse_sensors_json(sensors_raw)
    assert parsed_s[0]["current_c"] == 58.5
    assert classify_temp(90.0, 85.0, 100.0) == "hot"
