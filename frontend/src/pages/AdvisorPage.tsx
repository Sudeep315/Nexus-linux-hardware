import React from "react";
import { AlertCircle, CheckCircle2, Cpu, Gauge, Wrench } from "lucide-react";
import { StatusBadge } from "../components/StatusBadge";
import type { HardwareAdvisorReport } from "../types/nexus";

interface AdvisorPageProps {
  report: HardwareAdvisorReport | null;
  onAskAssistant: (q: string) => void;
}

export const AdvisorPage: React.FC<AdvisorPageProps> = ({ report, onAskAssistant }) => {
  if (!report) {
    return (
      <div className="rounded-lg border border-nexus-border bg-nexus-surface p-6 text-center text-xs text-nexus-muted">
        Generating evidence-based upgrade assessment...
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold tracking-tight text-nexus-text">Hardware Upgrade Advisor</h1>
          <p className="text-xs text-nexus-muted">
            Evidence-grounded compatibility and workload suitability guidance. Never assumes unverified OEM limits.
          </p>
        </div>
        <button
          onClick={() => onAskAssistant("What hardware upgrades would improve my performance, and what are the limitations?")}
          className="rounded-md border border-cyan-500/30 bg-cyan-500/10 px-3 py-1.5 text-xs font-medium text-cyan-400 hover:bg-cyan-500/20"
        >
          Discuss Upgrades in Chat
        </button>
      </div>

      {/* Primary Bottleneck */}
      <div className="rounded-lg border border-cyan-500/30 bg-nexus-surface p-4">
        <div className="mb-1.5 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-cyan-400">
          <Gauge className="h-4 w-4" />
          Identified Primary Bottleneck
        </div>
        <p className="text-sm font-semibold text-nexus-text">{report.primary_bottleneck}</p>
        <ul className="mt-2 space-y-1 text-xs text-nexus-muted">
          {report.bottleneck_evidence.map((e, i) => (
            <li key={i} className="font-mono">
              • {e}
            </li>
          ))}
        </ul>
      </div>

      {/* Upgrade Cards */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {report.upgrades.map((u, idx) => (
          <div key={idx} className="flex flex-col justify-between rounded-lg border border-nexus-border bg-nexus-surface p-4">
            <div className="space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Wrench className="h-4 w-4 text-cyan-400" />
                  <h2 className="text-sm font-semibold text-nexus-text">{u.title}</h2>
                </div>
                <StatusBadge status={u.compatibility_confidence} label={`${u.compatibility_confidence} conf.`} />
              </div>

              <div className="rounded bg-nexus-elevated p-2.5 text-xs">
                <div className="font-mono text-[10px] uppercase text-nexus-muted">Current Configuration</div>
                <div className="mt-0.5 font-medium text-nexus-text">{u.current_configuration}</div>
              </div>

              <p className="text-xs leading-relaxed text-nexus-text/90">{u.potential_upgrade}</p>

              {u.supporting_evidence.length > 0 && (
                <div className="space-y-1">
                  <div className="text-[11px] font-semibold text-emerald-400">Supporting Evidence</div>
                  {u.supporting_evidence.map((ev, i) => (
                    <div key={i} className="flex items-start gap-1.5 text-[11px] text-nexus-muted">
                      <CheckCircle2 className="mt-0.5 h-3 w-3 shrink-0 text-emerald-400" />
                      <span>{ev}</span>
                    </div>
                  ))}
                </div>
              )}

              {u.missing_information.length > 0 && (
                <div className="space-y-1">
                  <div className="text-[11px] font-semibold text-amber-400">Missing Verification</div>
                  {u.missing_information.map((m, i) => (
                    <div key={i} className="flex items-start gap-1.5 text-[11px] text-nexus-muted">
                      <AlertCircle className="mt-0.5 h-3 w-3 shrink-0 text-amber-400" />
                      <span>{m}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {u.limitations.length > 0 && (
              <div className="mt-3 border-t border-nexus-border/70 pt-2 text-[11px] italic text-nexus-muted">
                {u.limitations[0]}
              </div>
            )}
          </div>
        ))}
      </div>

      {/* Workload Suitability */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {report.workloads.map((w, idx) => (
          <div key={idx} className="rounded-lg border border-nexus-border bg-nexus-surface p-4">
            <div className="mb-2 flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Cpu className="h-4 w-4 text-violet-400" />
                <h3 className="text-sm font-semibold text-nexus-text">{w.workload}</h3>
              </div>
              <StatusBadge status={w.suitability} />
            </div>
            <p className="text-xs leading-relaxed text-nexus-text/90">{w.summary}</p>
            <div className="mt-3 space-y-1 border-t border-nexus-border/60 pt-2 font-mono text-[11px] text-nexus-muted">
              {w.evidence.map((e, i) => (
                <div key={i}>• {e}</div>
              ))}
              {w.bottlenecks.length > 0 && (
                <div className="pt-1 text-amber-400">Bottlenecks: {w.bottlenecks.join(", ")}</div>
              )}
            </div>
          </div>
        ))}
      </div>

      <p className="rounded-md border border-nexus-border bg-nexus-elevated p-3 text-[11px] text-nexus-muted">
        {report.disclaimer}
      </p>
    </div>
  );
};
