# NEXUS Linux Portability & Permissions Guide

## Supported Distributions
NEXUS is designed for modern Linux distributions:
- **Ubuntu / Debian / Linux Mint** (`apt`)
- **Fedora / RHEL** (`dnf`)
- **Arch Linux / Manjaro** (`pacman`)

## Data Source Hierarchy & Graceful Fallbacks

| Subsystem | Primary Source (Unprivileged) | Secondary / Privileged Source | Fallback Behavior |
|---|---|---|---|
| CPU | `lscpu -J` / `lscpu` | `/proc/cpuinfo` | `psutil` core count & frequency |
| RAM (Usable) | `free -b` | `/proc/meminfo` | `psutil.virtual_memory()` |
| RAM (Slots / Max) | — | `dmidecode -t memory` (Type 16/17) | Reports `partial` with permission guidance |
| Storage | `lsblk -J -b` + `df -B1 -P` | — | `psutil.disk_partitions()` |
| GPU | `lspci -vmm -nn` + `lspci -nnk` | `nvidia-smi`, `/sys/class/drm` | Reports `unavailable` if absent |
| Motherboard / BIOS | `/sys/class/dmi/id/*`, `/sys/firmware/efi` | `dmidecode -t baseboard/bios/system` | Marks unverified fields `null` |
| Thermals | `psutil.sensors_temperatures()`, `/sys/class/thermal` | `sensors -j` (`lm-sensors`) | Reports `unavailable` (never fakes °C) |
| Battery | `/sys/class/power_supply/BAT*` | `psutil.sensors_battery()` | Marks desktop/VM as absent |
| OS & Distro | `/etc/os-release` | `platform` | `platform` fallback |

## Non-Linux Development Hosts
When run on Windows or macOS for UI/API development, NEXUS automatically detects the non-POSIX host via `detect_capabilities()`, serves real `psutil` telemetry (CPU load, OS-usable RAM, mounted volumes, network interfaces, battery if present), and honestly marks Linux-only interfaces (`dmidecode`, `lscpu`, `lsblk`, `lspci`, `/sys`) as unavailable.

## Safe Privilege Setup on Linux
Never run the backend as root. Instead, configure scoped read-only `dmidecode` access:
```bash
sudo ./scripts/setup-sudoers.sh $USER
```
And set `NEXUS_ENABLE_SUDO_DMIDECODE=true` in `.env`.
