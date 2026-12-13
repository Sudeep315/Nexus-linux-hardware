import React, { useState } from "react";
import { Cpu, HardDrive, MemoryStick, Monitor, Server, Thermometer, Wifi } from "lucide-react";
import { StatusBadge } from "../components/StatusBadge";
import type { HardwareSummary, InspectionHistoryRecord } from "../types/nexus";

interface ExplorerPageProps {
  summary: HardwareSummary | null;
  inspectionHistory: InspectionHistoryRecord[];
}

const Row: React.FC<{ label: string; value: React.ReactNode }> = ({ label, value }) => (
  <div className="flex items-center justify-between gap-4 border-b border-nexus-border/50 py-2 text-xs last:border-0">
    <span className="text-nexus-muted">{label}</span>
    <span className="text-right font-mono text-nexus-text">{value ?? "Unavailable"}</span>
  </div>
);

export const ExplorerPage: React.FC<ExplorerPageProps> = ({ summary, inspectionHistory }) => {
  const [tab, setTab] = useState<
    "cpu" | "memory" | "storage" | "gpu" | "platform" | "sensors" | "history"
  >("memory");

  if (!summary) return null;

  const tabs = [
    { id: "memory" as const, label: "Memory & DIMM Slots", icon: MemoryStick },
    { id: "cpu" as const, label: "CPU Intelligence", icon: Cpu },
    { id: "storage" as const, label: "Storage Explorer", icon: HardDrive },
    { id: "gpu" as const, label: "GPU & VRAM", icon: Monitor },
    { id: "platform" as const, label: "Motherboard & BIOS", icon: Server },
    { id: "sensors" as const, label: "Thermals, Battery & Net", icon: Thermometer },
    { id: "history" as const, label: "Inspection History", icon: Wifi },
  ];

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-semibold tracking-tight text-nexus-text">Hardware Explorer</h1>
        <p className="text-xs text-nexus-muted">
          Component-level inventory parsed into verified schemas with explicit source attribution and confidence levels.
        </p>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-1.5 border-b border-nexus-border pb-3">
        {tabs.map((t) => {
          const Icon = t.icon;
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              onClick={() => setTab(t.id)}
              className={`inline-flex items-center gap-1.5 rounded-md border px-3 py-1.5 text-xs font-medium transition ${
                active
                  ? "border-cyan-500/40 bg-cyan-500/10 text-cyan-400"
                  : "border-nexus-border bg-nexus-surface text-nexus-muted hover:text-nexus-text"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {t.label}
            </button>
          );
        })}
      </div>

      {tab === "memory" && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <div className="rounded-lg border border-nexus-border bg-nexus-surface p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-semibold">Memory Utilization &amp; Installed vs. Usable</h2>
              <StatusBadge status={summary.memory.metadata.status} />
            </div>
            <Row label="Installed Physical RAM (SMBIOS)" value={summary.memory.installed_gb != null ? `${summary.memory.installed_gb} GB` : "Unverified (dmidecode needed)"} />
            <Row label="OS-Usable RAM" value={summary.memory.usable_os_gb != null ? `${summary.memory.usable_os_gb} GB` : "Unavailable"} />
            <Row label="Available RAM" value={summary.memory.available_gb != null ? `${summary.memory.available_gb} GB` : "Unavailable"} />
            <Row label="Used / Free" value={`${summary.memory.used_gb ?? "?"} GB / ${summary.memory.free_gb ?? "?"} GB`} />
            <Row label="Swap (Total / Used)" value={`${summary.memory.swap_total_gb ?? 0} GB / ${summary.memory.swap_used_gb ?? 0} GB`} />
            <Row label="Type & Speed" value={`${summary.memory.memory_type || "Unverified"}${summary.memory.speed_mt_s ? ` @ ${summary.memory.speed_mt_s} MT/s` : ""}`} />
            <Row label="Max Supported (SMBIOS)" value={summary.memory.maximum_supported_gb != null ? `${summary.memory.maximum_supported_gb} GB` : "Unverified"} />
            <p className="mt-3 rounded border border-nexus-border bg-nexus-elevated p-2.5 text-[11px] text-nexus-muted">
              {summary.memory.note_installed_vs_usable}
            </p>
          </div>

          <div className="rounded-lg border border-nexus-border bg-nexus-surface p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-semibold">Physical DIMM Slots (SMBIOS Type 16/17)</h2>
              <StatusBadge status={summary.memory_slots.metadata.status} />
            </div>
            {summary.memory_slots.dmi_accessible && summary.memory_slots.slots.length > 0 ? (
              <div className="space-y-2">
                {summary.memory_slots.slots.map((slot, i) => (
                  <div key={i} className="rounded border border-nexus-border bg-nexus-elevated p-2.5 text-xs">
                    <div className="flex items-center justify-between font-mono">
                      <span className="font-semibold text-nexus-text">{slot.locator}</span>
                      <StatusBadge status={slot.populated ? "verified" : "unavailable"} label={slot.populated ? `${slot.size_gb} GB` : "Empty Slot"} />
                    </div>
                    {slot.populated && (
                      <div className="mt-1 font-mono text-[11px] text-nexus-muted">
                        {slot.memory_type || "Unknown"} · {slot.speed_mt_s || "?"} MT/s · {slot.manufacturer || "Vendor N/A"}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            ) : (
              <div className="rounded border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-300">
                {summary.memory_slots.permission_guidance || "DIMM slot topology unavailable on this host."}
              </div>
            )}
          </div>
        </div>
      )}

      {tab === "cpu" && (
        <div className="rounded-lg border border-nexus-border bg-nexus-surface p-4">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold">CPU Specifications &amp; Architecture</h2>
            <StatusBadge status={summary.cpu.metadata.status} />
          </div>
          <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
            <div>
              <Row label="Manufacturer" value={summary.cpu.manufacturer} />
              <Row label="Model" value={summary.cpu.model} />
              <Row label="Architecture" value={summary.cpu.architecture} />
              <Row label="Physical Cores" value={summary.cpu.physical_cores} />
              <Row label="Logical Processors" value={summary.cpu.logical_processors} />
            </div>
            <div>
              <Row label="Current / Max Clock" value={`${summary.cpu.current_frequency_mhz ?? "—"} / ${summary.cpu.max_frequency_mhz ?? "—"} MHz`} />
              <Row label="Virtualization" value={summary.cpu.virtualization} />
              <Row label="L1 / L2 / L3 Cache" value={`${summary.cpu.l1_cache || "—"} / ${summary.cpu.l2_cache || "—"} / ${summary.cpu.l3_cache || "—"}`} />
              <Row label="Source" value={summary.cpu.metadata.source} />
            </div>
          </div>
          {summary.cpu.flags.length > 0 && (
            <div className="mt-4">
              <div className="mb-1.5 text-xs font-medium text-nexus-muted">Verified CPU Instruction Flags</div>
              <div className="flex flex-wrap gap-1">
                {summary.cpu.flags.slice(0, 32).map((f) => (
                  <span key={f} className="rounded bg-nexus-elevated px-1.5 py-0.5 font-mono text-[10px] text-nexus-muted">
                    {f}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {tab === "storage" && (
        <div className="space-y-3">
          {summary.storage.devices.map((d, idx) => (
            <div key={idx} className="rounded-lg border border-nexus-border bg-nexus-surface p-4">
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="font-mono text-sm font-semibold text-nexus-text">{d.device_path || d.name}</span>
                  <span className="ml-2 text-xs text-nexus-muted">{d.model || "Physical bus details limited"}</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="rounded border border-cyan-500/30 bg-cyan-500/10 px-2 py-0.5 font-mono text-[11px] text-cyan-400">
                    {d.media_type}
                  </span>
                  <span className="font-mono text-xs text-nexus-text">{d.capacity_gb ?? "—"} GB</span>
                </div>
              </div>
              {d.partitions.length > 0 && (
                <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
                  {d.partitions.map((p, pidx) => (
                    <div key={pidx} className="rounded border border-nexus-border bg-nexus-elevated p-2.5 text-xs">
                      <div className="flex justify-between font-mono font-medium">
                        <span>{p.mountpoint || p.name}</span>
                        <span>{p.filesystem || "?"}</span>
                      </div>
                      <div className="mt-1 font-mono text-[11px] text-nexus-muted">
                        Used {p.used_gb ?? "?"} GB / {p.size_gb ?? "?"} GB ({p.utilization_percent ?? "?"}%)
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {tab === "gpu" && (
        <div className="rounded-lg border border-nexus-border bg-nexus-surface p-4">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold">GPU Devices &amp; Dedicated VRAM</h2>
            <StatusBadge status={summary.gpu.metadata.status} />
          </div>
          {summary.gpu.gpus.length > 0 ? (
            <div className="space-y-3">
              {summary.gpu.gpus.map((g, i) => (
                <div key={i} className="rounded border border-nexus-border bg-nexus-elevated p-3 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-nexus-text">
                      {g.manufacturer} {g.model}
                    </span>
                    <StatusBadge status={g.classification === "discrete" ? "verified" : "partial"} label={g.classification} />
                  </div>
                  <div className="mt-2 grid grid-cols-2 gap-2 font-mono text-[11px] text-nexus-muted sm:grid-cols-4">
                    <div>Driver: {g.driver || "Unknown"}</div>
                    <div>VRAM: {g.vram_total_mb ? `${g.vram_total_mb} MB` : "N/A"}</div>
                    <div>Temp: {g.temperature_c != null ? `${g.temperature_c}°C` : "N/A"}</div>
                    <div>Util: {g.utilization_percent != null ? `${g.utilization_percent}%` : "N/A"}</div>
                  </div>
                  {g.vram_note && <p className="mt-2 text-[11px] text-nexus-muted">{g.vram_note}</p>}
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-nexus-muted">{summary.gpu.metadata.unavailable_reason}</p>
          )}
        </div>
      )}

      {tab === "platform" && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <div className="rounded-lg border border-nexus-border bg-nexus-surface p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-semibold">Motherboard &amp; System</h2>
              <StatusBadge status={summary.motherboard.metadata.status} />
            </div>
            <Row label="System Vendor" value={summary.system.system_vendor} />
            <Row label="System Model" value={summary.system.product_name} />
            <Row label="Motherboard Vendor" value={summary.motherboard.manufacturer} />
            <Row label="Board Name" value={summary.motherboard.product_name} />
            <Row label="Serial Protection" value={summary.motherboard.serial_redacted ? "Redacted (Privacy ON)" : "Exposed"} />
            <Row label="Virtual Machine" value={summary.system.is_virtual_machine == null ? "Unknown" : summary.system.is_virtual_machine ? `Yes (${summary.system.hypervisor})` : "Bare Metal / No"} />
          </div>
          <div className="rounded-lg border border-nexus-border bg-nexus-surface p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-semibold">BIOS, Firmware &amp; Linux Capabilities</h2>
              <StatusBadge status={summary.bios.metadata.status} />
            </div>
            <Row label="BIOS Vendor" value={summary.bios.vendor} />
            <Row label="BIOS Version" value={summary.bios.version} />
            <Row label="Release Date" value={summary.bios.release_date} />
            <Row label="UEFI Boot" value={summary.bios.uefi_boot == null ? "Unavailable" : summary.bios.uefi_boot ? "Enabled" : "Legacy BIOS"} />
            <Row label="Distro / OS" value={summary.capabilities.distribution || summary.capabilities.os_platform} />
            <Row label="Available CLI Tools" value={Object.entries(summary.capabilities.available_tools).filter(([, v]) => v).map(([k]) => k).join(", ") || "psutil only"} />
          </div>
        </div>
      )}

      {tab === "sensors" && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <div className="rounded-lg border border-nexus-border bg-nexus-surface p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-semibold">Thermal Sensors</h2>
              <StatusBadge status={summary.temperature.metadata.status} />
            </div>
            {summary.temperature.sensors.length > 0 ? (
              summary.temperature.sensors.map((s, i) => (
                <Row key={i} label={`${s.label} (${s.source})`} value={`${s.current_c}°C [${s.status}]`} />
              ))
            ) : (
              <p className="text-xs text-nexus-muted">{summary.temperature.metadata.unavailable_reason}</p>
            )}
          </div>
          <div className="rounded-lg border border-nexus-border bg-nexus-surface p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-semibold">Battery &amp; Network Controllers</h2>
              <StatusBadge status={summary.battery.metadata.status} />
            </div>
            <Row label="Battery Present" value={summary.battery.present ? "Yes" : "No"} />
            <Row label="Charge / Status" value={summary.battery.present ? `${summary.battery.charge_percent}% (${summary.battery.status})` : "N/A"} />
            <Row label="Battery Health / Cycles" value={summary.battery.present ? `${summary.battery.health_percent ?? "—"}% / ${summary.battery.cycle_count ?? "—"}` : "N/A"} />
            <Row label="PCI Network Controllers" value={summary.network.pci_controllers.join(", ") || "None / Non-Linux"} />
          </div>
        </div>
      )}

      {tab === "history" && (
        <div className="rounded-lg border border-nexus-border bg-nexus-surface p-4">
          <h2 className="mb-3 text-sm font-semibold">Hardware Inspection History</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-nexus-border font-mono text-[11px] text-nexus-muted">
                <tr>
                  <th className="py-2 pr-3">Timestamp</th>
                  <th className="py-2 pr-3">Category</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Summary</th>
                  <th className="py-2 text-right">Duration</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-nexus-border/50 font-mono text-[11px]">
                {inspectionHistory.map((h) => (
                  <tr key={h.id}>
                    <td className="py-2 pr-3 text-nexus-muted">{new Date(h.created_at).toLocaleTimeString()}</td>
                    <td className="py-2 pr-3 text-nexus-text">{h.category}</td>
                    <td className="py-2 pr-3"><StatusBadge status={h.status} /></td>
                    <td className="py-2 pr-3 text-nexus-muted">{h.summary_text}</td>
                    <td className="py-2 text-right text-nexus-text">{h.duration_ms} ms</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
