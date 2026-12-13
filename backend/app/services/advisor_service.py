"""Hardware Upgrade Advisor and Workload Assessment engine grounded strictly in real evidence."""

from __future__ import annotations

from app.schemas.advisor import HardwareAdvisorReport, UpgradeRecommendation, WorkloadAssessment
from app.schemas.hardware import HardwareSummary


def build_advisor_report(summary: HardwareSummary) -> HardwareAdvisorReport:
    """Analyze verified hardware metrics and produce evidence-grounded upgrade & workload guidance."""
    upgrades: list[UpgradeRecommendation] = []
    workloads: list[WorkloadAssessment] = []

    mem = summary.memory
    slots = summary.memory_slots
    cpu = summary.cpu
    gpu = summary.gpu
    storage = summary.storage
    temp = summary.temperature

    # --- 1. RAM Upgrade Assessment ---
    ram_gb = mem.installed_gb or mem.usable_os_gb
    mem_evidence: list[str] = []
    mem_missing: list[str] = []
    mem_limits: list[str] = []

    if mem.installed_gb is not None:
        mem_evidence.append(f"Installed physical RAM: {mem.installed_gb} GB ({mem.metadata.source}).")
    elif mem.usable_os_gb is not None:
        mem_evidence.append(f"OS-usable RAM: {mem.usable_os_gb} GB ({mem.metadata.source}).")
        mem_missing.append("Physical DIMM module breakdown (dmidecode unavailable or unprivileged).")

    if slots.dmi_accessible and slots.total_slots is not None:
        mem_evidence.append(
            f"SMBIOS reports {slots.total_slots} total memory slot(s): "
            f"{slots.populated_slots} populated, {slots.empty_slots} empty."
        )
        if slots.maximum_supported_gb is not None:
            mem_evidence.append(f"SMBIOS Type 16 reported maximum capacity: {slots.maximum_supported_gb} GB.")
        else:
            mem_missing.append("Motherboard maximum supported RAM capacity was not reported by SMBIOS.")
    else:
        mem_missing.append("Physical DIMM slot count and empty slot status (dmidecode permissions required).")
        mem_missing.append("Motherboard maximum supported RAM capacity.")

    if slots.dmi_accessible and (slots.empty_slots or 0) > 0 and slots.maximum_supported_gb:
        headroom = max(0.0, round(slots.maximum_supported_gb - (ram_gb or 0), 1))
        potential_ram = (
            f"Up to {slots.maximum_supported_gb} GB total (~{headroom} GB additional headroom) "
            f"using {slots.empty_slots} empty slot(s) ({mem.memory_type or 'matching type'})."
        )
        ram_conf = "moderate"
        mem_limits.append(
            "Verify exact motherboard/laptop OEM datasheet; some laptops solder one channel or cap per-DIMM density."
        )
    elif slots.dmi_accessible and (slots.empty_slots == 0):
        potential_ram = (
            "All detected memory slots are currently occupied. Upgrading requires replacing existing DIMM(s) "
            "if modules are socketed (not soldered)."
        )
        ram_conf = "moderate"
        mem_limits.append("SMBIOS may report soldered LPDDR modules as occupied slots; confirm physical socketability.")
    else:
        potential_ram = "Cannot confirm upgrade headroom without SMBIOS slot topology and OEM memory limits."
        ram_conf = "low" if ram_gb is not None else "unknown"
        mem_limits.append("Run with scoped dmidecode permissions on Linux or check vendor specifications.")

    upgrades.append(
        UpgradeRecommendation(
            category="memory",
            title="System Memory (RAM) Expansion",
            current_configuration=(
                f"{ram_gb} GB ({mem.memory_type or 'type unverified'}"
                f"{f' @ {mem.speed_mt_s} MT/s' if mem.speed_mt_s else ''})"
                if ram_gb is not None
                else "Memory capacity unavailable"
            ),
            potential_upgrade=potential_ram,
            supporting_evidence=mem_evidence,
            compatibility_confidence=ram_conf,
            missing_information=mem_missing,
            limitations=mem_limits,
        )
    )

    # --- 2. Storage Upgrade Assessment ---
    st_evidence: list[str] = []
    st_missing: list[str] = []
    st_limits: list[str] = []
    if storage.devices:
        for d in storage.devices:
            st_evidence.append(
                f"Device {d.device_path or d.name}: {d.capacity_gb or '?'} GB, "
                f"media={d.media_type}, transport={d.transport or 'unknown'}."
            )
    if storage.hdd_count > 0 and storage.nvme_count == 0:
        st_potential = "Replacing rotational HDD with an SSD (NVMe if an M.2 PCIe slot exists, or 2.5\" SATA SSD) would yield major I/O latency and boot-time gains."
        st_conf = "moderate"
    elif storage.free_mounted_gb is not None and storage.total_mounted_gb:
        free_pct = (storage.free_mounted_gb / storage.total_mounted_gb) * 100.0
        if free_pct < 15.0:
            st_potential = f"Free storage is low ({storage.free_mounted_gb} GB free). Consider expanding capacity with a larger NVMe/SATA drive."
        else:
            st_potential = f"Storage interface is already modern ({storage.nvme_count} NVMe, {storage.sata_ssd_count} SATA SSD) with {storage.free_mounted_gb} GB free."
        st_conf = "moderate"
    else:
        st_potential = "Storage physical interface details are partial; verify physical M.2/SATA bay availability."
        st_conf = "low"

    st_missing.append("Physical open M.2 / 2.5-inch drive bay count cannot be probed via software alone.")
    st_limits.append("Check laptop service manual for spare M.2 PCIe lanes and physical form factor (2280 vs 2242).")

    upgrades.append(
        UpgradeRecommendation(
            category="storage",
            title="Storage & NVMe/SATA Assessment",
            current_configuration=(
                f"{len(storage.devices)} physical drive(s): {storage.nvme_count} NVMe, "
                f"{storage.sata_ssd_count} SATA SSD, {storage.hdd_count} HDD"
                if storage.devices
                else "No physical drive breakdown"
            ),
            potential_upgrade=st_potential,
            supporting_evidence=st_evidence,
            compatibility_confidence=st_conf,
            missing_information=st_missing,
            limitations=st_limits,
        )
    )

    # --- 3. Thermal Check ---
    if temp.sensors:
        t_ev = [f"Peak detected temperature: {temp.max_temp_c}°C (risk={temp.overheating_risk})."]
        t_pot = (
            "Elevated temperatures detected; clean cooling fans/vents, verify fan curves, or consider thermal paste maintenance."
            if temp.overheating_risk in ("elevated", "high")
            else "Thermal readings are within normal operating range."
        )
        t_conf = "high"
        t_miss: list[str] = []
    else:
        t_ev = []
        t_pot = "No thermal sensors exposed; thermal throttling cannot be assessed automatically."
        t_conf = "unknown"
        t_miss = ["Kernel hwmon / lm-sensors temperature telemetry unavailable."]

    upgrades.append(
        UpgradeRecommendation(
            category="thermal",
            title="Thermal & Cooling Headroom",
            current_configuration=f"Max sensor: {temp.max_temp_c}°C" if temp.max_temp_c is not None else "Sensors unavailable",
            potential_upgrade=t_pot,
            supporting_evidence=t_ev,
            compatibility_confidence=t_conf,
            missing_information=t_miss,
            limitations=["Idle readings do not guarantee thermal stability under sustained CPU/GPU load."],
        )
    )

    # --- 4. Workloads: Local LLMs, Machine Learning, Gaming ---
    discrete_vram_gb = max((round(g.vram_total_mb / 1024.0, 2) for g in gpu.gpus if g.vram_total_mb), default=0.0)
    has_nvidia = gpu.cuda_available_hint
    cores = cpu.physical_cores or 0
    usable_ram = mem.usable_os_gb or ram_gb or 0.0
    nominal_ram = ram_gb or usable_ram

    # Local LLMs
    llm_ev = [
        f"Usable RAM: {usable_ram} GB" if usable_ram else "RAM unknown",
        f"CPU cores: {cores} physical / {cpu.logical_processors or '?'} logical",
    ]
    if gpu.gpus:
        for g in gpu.gpus:
            llm_ev.append(
                f"GPU: {g.manufacturer or ''} {g.model or 'Unknown'} ({g.classification}, VRAM: {f'{g.vram_total_mb} MB' if g.vram_total_mb else 'unreported/shared'})"
            )
    else:
        llm_ev.append("No GPU details detected.")

    if has_nvidia and discrete_vram_gb >= 8.0 and nominal_ram >= 15.0:
        llm_suit = "suitable"
        llm_sum = f"Well suited for local 7B–14B quantized LLMs on GPU ({discrete_vram_gb} GB VRAM + {usable_ram} GB usable RAM)."
        llm_bneck = []
    elif nominal_ram >= 15.0 and cores >= 4:
        llm_suit = "limited"
        llm_sum = f"Can run small quantized local LLMs (3B–7B Q4) on CPU with {usable_ram} GB RAM, though token generation will be slower without high-VRAM CUDA acceleration."
        llm_bneck = ["Dedicated GPU VRAM" if discrete_vram_gb < 6.0 else "Memory bandwidth"]
    elif nominal_ram >= 7.5:
        llm_suit = "limited"
        llm_sum = f"Restricted to tiny quantized models (1B–3B) due to {usable_ram} GB system RAM."
        llm_bneck = ["System RAM capacity", "Lack of dedicated GPU VRAM"]
    else:
        llm_suit = "not_recommended" if usable_ram > 0 else "insufficient_data"
        llm_sum = "Insufficient RAM or missing hardware telemetry for comfortable local LLM inference."
        llm_bneck = ["System RAM capacity"]

    workloads.append(
        WorkloadAssessment(
            workload="Local LLM Inference (Ollama / llama.cpp)",
            suitability=llm_suit,
            summary=llm_sum,
            evidence=llm_ev,
            bottlenecks=llm_bneck,
            missing_data=["GPU VRAM unavailable" if not any(g.vram_total_mb for g in gpu.gpus) and gpu.gpus else ""][:1] if not any(g.vram_total_mb for g in gpu.gpus) and gpu.gpus else [],
        )
    )

    # Machine Learning / Training
    if has_nvidia and discrete_vram_gb >= 8.0 and nominal_ram >= 15.0:
        ml_suit = "suitable"
        ml_sum = f"Suitable for classical ML and small-to-medium CUDA deep learning workflows ({discrete_vram_gb} GB VRAM)."
        ml_bneck = []
    elif nominal_ram >= 15.0 and cores >= 4:
        ml_suit = "limited"
        ml_sum = "Suitable for scikit-learn, tabular ML, and CPU inference; deep learning training will be slow without a CUDA GPU with >= 8 GB VRAM."
        ml_bneck = ["Dedicated CUDA GPU VRAM"]
    else:
        ml_suit = "not_recommended" if usable_ram > 0 else "insufficient_data"
        ml_sum = "Limited to lightweight data preprocessing and small classical ML models."
        ml_bneck = ["RAM capacity", "Discrete GPU"]

    workloads.append(
        WorkloadAssessment(
            workload="Machine Learning & Data Science",
            suitability=ml_suit,
            summary=ml_sum,
            evidence=llm_ev,
            bottlenecks=ml_bneck,
        )
    )

    # Bottleneck identification
    bottlenecks: list[str] = []
    b_evidence: list[str] = []
    if storage.hdd_count > 0 and storage.nvme_count == 0 and storage.sata_ssd_count == 0:
        bottlenecks.append("Rotational HDD primary storage")
        b_evidence.append(f"Detected {storage.hdd_count} HDD(s) and no SSDs.")
    if usable_ram and usable_ram < 8.5:
        bottlenecks.append("Low system memory capacity")
        b_evidence.append(f"Usable RAM is {usable_ram} GB.")
    if not gpu.has_discrete_gpu:
        bottlenecks.append("No discrete GPU (integrated/virtual graphics only)")
        b_evidence.append(f"Detected GPUs: {', '.join(g.model or 'Unknown' for g in gpu.gpus) or 'None'}.")
    if temp.overheating_risk in ("elevated", "high"):
        bottlenecks.append("Thermal headroom")
        b_evidence.append(f"Peak temperature is {temp.max_temp_c}°C.")

    primary = bottlenecks[0] if bottlenecks else "Balanced baseline configuration (no severe hardware bottleneck detected in inspected metrics)"
    if not b_evidence:
        b_evidence.append(f"CPU: {cpu.model or 'Unknown'} ({cores} cores), RAM: {usable_ram} GB, Storage: {len(storage.devices)} device(s).")

    return HardwareAdvisorReport(
        primary_bottleneck=primary,
        bottleneck_evidence=b_evidence,
        upgrades=upgrades,
        workloads=workloads,
    )
