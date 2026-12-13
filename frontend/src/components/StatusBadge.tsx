import React from "react";
import { CheckCircle2, AlertTriangle, XCircle, ShieldAlert } from "lucide-react";

export const StatusBadge: React.FC<{
  status: string;
  label?: string;
}> = ({ status, label }) => {
  const s = status.toLowerCase();
  let cls = "border-nexus-border bg-nexus-elevated text-nexus-muted";
  let Icon = AlertTriangle;

  if (["verified", "success", "completed", "suitable", "healthy", "none", "high"].includes(s)) {
    cls = "border-emerald-500/30 bg-emerald-500/10 text-emerald-400";
    Icon = CheckCircle2;
  } else if (["partial", "limited", "moderate", "elevated", "warm"].includes(s)) {
    cls = "border-amber-500/30 bg-amber-500/10 text-amber-400";
    Icon = AlertTriangle;
  } else if (["rejected", "blocked", "permission_denied"].includes(s)) {
    cls = "border-rose-500/30 bg-rose-500/10 text-rose-400";
    Icon = ShieldAlert;
  } else if (["unavailable", "error", "failed", "not_recommended", "unknown", "insufficient_data"].includes(s)) {
    cls = "border-slate-500/30 bg-slate-500/10 text-slate-400";
    Icon = XCircle;
  }

  return (
    <span className={`inline-flex items-center gap-1.5 rounded border px-2 py-0.5 font-mono text-[11px] font-medium uppercase tracking-wide ${cls}`}>
      <Icon className="h-3 w-3 shrink-0" />
      {label || status}
    </span>
  );
};
