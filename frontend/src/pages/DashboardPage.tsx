import React, { useMemo } from "react";
import {
  Activity,
  Battery,
  Cpu,
  HardDrive,
  MemoryStick,
  Monitor,
  RefreshCw,
  Server,
  Thermometer,
  Wifi,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { StatusBadge } from "../components/StatusBadge";
import type { HardwareSummary, LiveTelemetry } from "../types/nexus";

export interface TelemetryPoint {
  time: string;
  cpu: number;
  memory: number;
}

interface DashboardPageProps {
  summary: HardwareSummary | null;
  live: LiveTelemetry | null;
  history: TelemetryPoint[];
  loading: boolean;
  onRefresh: () => void;
  onAskAssistant: (q: string) => void;
}

const MetricCard: React.FC<{
  title: string;
  badge: string;
  icon: React.ReactNode;
  value: string;
  subtitle: string;
  footer?: string;
  status?: string;
}> = ({ title, badge, icon, value, subtitle, footer, status }) => (
  <div className="flex flex-col justify-between rounded-lg border border-nexus-border bg-nexus-surface p-4">
    <div className="flex items-start justify-between gap-2">
      <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-nexus-muted">
        {icon}
        <span>{title}</span>
      </div>
      <span className="rounded border border-nexus-border bg-nexus-elevated px-1.5 py-0.5 font-mono text-[10px] text-nexus-muted">
        {badge}
      </span>
    </div>
    <div className="my-3">
      <div className="font-mono text-2xl font-semibold tracking-tight text-nexus-text tabular-nums">{value}</div>
      <div className="mt-1 truncate text-xs text-nexus-muted">{subtitle}</div>
    </div>
    <div className="flex items-center justify-between gap-2 border-t border-nexus-border/70 pt-2.5 text-[11px] text-nexus-muted">
      <span className="truncate font-mono">{footer || "Source: verified"}</span>
      {status && <StatusBadge status={status} />}
    </div>
  </div>
);

export const DashboardPage: React.FC<DashboardPageProps> = ({
  summary,
  live,
  history,
  loading,
  onRefresh,
  onAskAssistant,
}) => {
  const cpuPct = live?.cpu_utilization_percent ?? summary?.cpu.utilization_percent ?? 0;
  const memPct = live?.memory_utilization_percent ?? summary?.memory.utilization_percent ?? 0;
  const ramTotal = summary?.memory.installed_gb ?? summary?.memory.usable_os_gb;
  const ramAvail = live?.memory_available_gb ?? summary?.memory.available_gb;
  const perCore = live?.cpu_per_core?.length ? live.cpu_per_core : summary?.cpu.per_core_utilization || [];

  const uptimeStr = useMemo(() => {
    const sec = live?.uptime_seconds ?? summary?.system.uptime_seconds;
    if (sec == null) return summary?.system.uptime_human || "Unavailable";
    const d = Math.floor(sec / 86400);
    const h = Math.floor((sec % 86400) / 3600);
    const m = Math.floor((sec % 3600) / 60);
    return `${d > 0 ? `${d}d ` : ""}${h}h ${m}m`;
  }, [live, summary]);

  if (!summary && loading) {
    return (
      <div className="flex h-64 items-center justify-center rounded-lg border border-nexus-border bg-nexus-surface">
        <span className="font-mono text-sm text-nexus-muted">Inspecting local hardware interfaces...</span>
      </div>
    );
  }

  if (!summary) return null;

  const primaryGpu = summary.gpu.gpus[0];
  const activeIfaces = summary.network.interfaces.filter((i) => i.interface_type !== "loopback" && i.is_up);

  return (
    <div className="space-y-5">
      {/* Header Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold tracking-tight text-nexus-text">System Intelligence Dashboard</h1>
          <p className="text-xs text-nexus-muted">
            Live host telemetry coupled with verified static specifications. Unavailable sensors are explicitly marked.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => onAskAssistant("Give me a complete summary of my hardware and any upgrade bottlenecks.")}
            className="rounded-md border border-cyan-500/30 bg-cyan-500/10 px-3 py-1.5 text-xs font-medium text-cyan-400 transition hover:bg-cyan-500/20"
          >
            Analyze with NEXUS AI
          </button>
          <button
            onClick={onRefresh}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-md border border-nexus-border bg-nexus-surface px-3 py-1.5 text-xs font-medium text-nexus-text transition hover:bg-nexus-elevated disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Re-inspect
          </button>
        </div>
      </div>

      {/* Top KPI Grid */}
      <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          title="Processor"
          badge="LIVE"
          icon={<Cpu className="h-3.5 w-3.5 text-cyan-400" />}
          value={`${cpuPct.toFixed(1)}%`}
          subtitle={summary.cpu.model || `${summary.cpu.physical_cores ?? "?"}C / ${summary.cpu.logical_processors ?? "?"}T (${summary.cpu.architecture})`}
          footer={`src: ${summary.cpu.metadata.source || "psutil"} · ${live?.cpu_frequency_mhz ?? summary.cpu.current_frequency_mhz ?? "—"} MHz`}
          status={summary.cpu.metadata.status}
        />
        <MetricCard
          title="System Memory"
          badge="LIVE"
          icon={<MemoryStick className="h-3.5 w-3.5 text-emerald-400" />}
          value={ramTotal != null ? `${ramTotal} GB` : "Unavailable"}
          subtitle={`${memPct.toFixed(1)}% used · ${ramAvail ?? "—"} GB available (${summary.memory.installed_gb != null ? "installed" : "OS-usable"})`}
          footer={`src: ${summary.memory.metadata.source || "psutil"}`}
          status={summary.memory.metadata.status}
        />
        <MetricCard
          title="Storage"
          badge="STATIC"
          icon={<HardDrive className="h-3.5 w-3.5 text-sky-400" />}
          value={summary.storage.total_mounted_gb != null ? `${summary.storage.free_mounted_gb} GB Free` : "Unavailable"}
          subtitle={`of ${summary.storage.total_mounted_gb ?? "—"} GB mounted · NVMe:${summary.storage.nvme_count} SATA:${summary.storage.sata_ssd_count} HDD:${summary.storage.hdd_count}`}
          footer={`src: ${summary.storage.metadata.source || "psutil"}`}
          status={summary.storage.metadata.status}
        />
        <MetricCard
          title="Thermal State"
          badge="LIVE"
          icon={<Thermometer className="h-3.5 w-3.5 text-amber-400" />}
          value={live?.max_temp_c != null ? `${live.max_temp_c}°C` : "Unavailable"}
          subtitle={
            live?.max_temp_c != null
              ? `Overheating risk: ${live.overheating_risk}`
              : summary.temperature.metadata.unavailable_reason || "No hwmon / lm-sensors exposed"
          }
          footer={`src: ${summary.temperature.metadata.source || "none"}`}
          status={summary.temperature.metadata.status}
        />
      </div>

      {/* Charts + Per-Core Load */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="rounded-lg border border-nexus-border bg-nexus-surface p-4 lg:col-span-2">
          <div className="mb-3 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Activity className="h-4 w-4 text-cyan-400" />
              <h2 className="text-sm font-semibold text-nexus-text">Real-Time CPU &amp; Memory Utilization</h2>
            </div>
            <span className="font-mono text-[11px] text-emerald-400">WS / 2s stream</span>
          </div>
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={history} margin={{ top: 6, right: 8, left: -20, bottom: 0 }}>
                <defs>
                  <linearGradient id="cpuGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#22d3ee" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#22d3ee" stopOpacity={0.0} />
                  </linearGradient>
                  <linearGradient id="memGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#34d399" stopOpacity={0.3} />
                    <stop offset="95%" stopColor="#34d399" stopOpacity={0.0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                <XAxis dataKey="time" tick={{ fontSize: 10, fill: "#8b9bb4" }} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 10, fill: "#8b9bb4" }} unit="%" />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#111824",
                    borderColor: "#233044",
                    borderRadius: "6px",
                    fontSize: "12px",
                  }}
                />
                <Area type="monotone" dataKey="cpu" name="CPU %" stroke="#22d3ee" fill="url(#cpuGrad)" strokeWidth={2} isAnimationActive={false} />
                <Area type="monotone" dataKey="memory" name="RAM %" stroke="#34d399" fill="url(#memGrad)" strokeWidth={2} isAnimationActive={false} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Per-Core Bars */}
        <div className="rounded-lg border border-nexus-border bg-nexus-surface p-4">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-nexus-text">Logical Core Load</h2>
            <span className="font-mono text-[11px] text-nexus-muted tabular-nums">
              {summary.cpu.physical_cores ?? "?"}P / {summary.cpu.logical_processors ?? "?"}L
            </span>
          </div>
          <div className="max-h-56 space-y-2 overflow-y-auto pr-1">
            {perCore.length > 0 ? (
              perCore.map((val, idx) => (
                <div key={idx} className="space-y-1">
                  <div className="flex justify-between font-mono text-[11px]">
                    <span className="text-nexus-muted">CPU{idx}</span>
                    <span className="text-nexus-text tabular-nums">{val.toFixed(0)}%</span>
                  </div>
                  <div className="h-1.5 w-full overflow-hidden rounded-full bg-nexus-elevated">
                    <div
                      className={`h-full transition-all ${val > 85 ? "bg-rose-400" : val > 60 ? "bg-amber-400" : "bg-cyan-400"}`}
                      style={{ width: `${Math.min(100, Math.max(2, val))}%` }}
                    />
                  </div>
                </div>
              ))
            ) : (
              <p className="text-xs text-nexus-muted">Per-core metrics unavailable.</p>
            )}
          </div>
        </div>
      </div>

      {/* Secondary Hardware Summary Grid */}
      <div className="grid grid-cols-1 gap-3.5 md:grid-cols-2 xl:grid-cols-4">
        <div className="rounded-lg border border-nexus-border bg-nexus-surface p-4">
          <div className="mb-2 flex items-center justify-between">
            <span className="flex items-center gap-1.5 text-xs font-medium uppercase tracking-wider text-nexus-muted">
              <Monitor className="h-3.5 w-3.5 text-violet-400" /> GPU
            </span>
            <StatusBadge status={summary.gpu.metadata.status} />
          </div>
          <p className="truncate text-sm font-semibold text-nexus-text">
            {primaryGpu ? `${primaryGpu.manufacturer || ""} ${primaryGpu.model || "GPU"}`.trim() : "Not Exposed"}
          </p>
          <p className="mt-1 text-xs text-nexus-muted">
            {primaryGpu
              ? `${primaryGpu.classification} · ${primaryGpu.vram_total_mb ? `${primaryGpu.vram_total_mb} MB VRAM` : "Shared / unreported VRAM"}`
              : summary.gpu.metadata.unavailable_reason}
          </p>
        </div>

        <div className="rounded-lg border border-nexus-border bg-nexus-surface p-4">
          <div className="mb-2 flex items-center justify-between">
            <span className="flex items-center gap-1.5 text-xs font-medium uppercase tracking-wider text-nexus-muted">
              <Server className="h-3.5 w-3.5 text-cyan-400" /> OS &amp; Platform
            </span>
            <StatusBadge status={summary.os.metadata.status} />
          </div>
          <p className="truncate text-sm font-semibold text-nexus-text">
            {summary.os.distribution || summary.os.os_family}
          </p>
          <p className="mt-1 font-mono text-xs text-nexus-muted">
            {summary.os.architecture} · kernel {summary.os.kernel_release} · up {uptimeStr}
          </p>
        </div>

        <div className="rounded-lg border border-nexus-border bg-nexus-surface p-4">
          <div className="mb-2 flex items-center justify-between">
            <span className="flex items-center gap-1.5 text-xs font-medium uppercase tracking-wider text-nexus-muted">
              <Battery className="h-3.5 w-3.5 text-emerald-400" /> Battery
            </span>
            <StatusBadge status={summary.battery.metadata.status} />
          </div>
          <p className="text-sm font-semibold text-nexus-text">
            {summary.battery.present
              ? `${summary.battery.charge_percent ?? "—"}% (${summary.battery.status || "Active"})`
              : "No Battery Detected"}
          </p>
          <p className="mt-1 text-xs text-nexus-muted">
            {summary.battery.present
              ? `AC: ${summary.battery.plugged_in ? "Plugged In" : "On Battery"} · Health: ${summary.battery.health_percent ?? "—"}%`
              : "Desktop, VM, or /sys/class/power_supply absent"}
          </p>
        </div>

        <div className="rounded-lg border border-nexus-border bg-nexus-surface p-4">
          <div className="mb-2 flex items-center justify-between">
            <span className="flex items-center gap-1.5 text-xs font-medium uppercase tracking-wider text-nexus-muted">
              <Wifi className="h-3.5 w-3.5 text-sky-400" /> Network
            </span>
            <StatusBadge status={summary.network.metadata.status} />
          </div>
          <p className="text-sm font-semibold text-nexus-text">
            {activeIfaces.length} Active Interface{activeIfaces.length === 1 ? "" : "s"}
          </p>
          <p className="mt-1 truncate font-mono text-xs text-nexus-muted">
            {activeIfaces.map((i) => `${i.name} (${i.interface_type})`).join(", ") || "No active interfaces"}
          </p>
        </div>
      </div>
    </div>
  );
};
