import React, { useEffect, useState } from "react";
import { Download, Play, ShieldAlert, ShieldCheck, Terminal } from "lucide-react";
import { StatusBadge } from "../components/StatusBadge";
import { api } from "../services/api";
import type { DiagnosticReport, ToolExecutionLog, ToolResult, ToolSpec } from "../types/nexus";

export const ToolsPage: React.FC = () => {
  const [tools, setTools] = useState<ToolSpec[]>([]);
  const [logs, setLogs] = useState<ToolExecutionLog[]>([]);
  const [diag, setDiag] = useState<DiagnosticReport | null>(null);
  const [lastResult, setLastResult] = useState<ToolResult | null>(null);
  const [runningTool, setRunningTool] = useState<string | null>(null);
  const [sandboxInput, setSandboxInput] = useState("dmidecode; rm -rf /");
  const [sandboxArgs, setSandboxArgs] = useState('{"refresh": false}');

  const loadAll = async () => {
    try {
      const [t, l, d] = await Promise.all([
        api.listTools(),
        api.listToolLogs(50),
        api.getDiagnosticReport(),
      ]);
      setTools(t);
      setLogs(l);
      setDiag(d);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    void loadAll();
  }, []);

  const handleRunTool = async (name: string) => {
    setRunningTool(name);
    try {
      const res = await api.executeTool(name, { refresh: true });
      setLastResult(res);
      await loadAll();
    } finally {
      setRunningTool(null);
    }
  };

  const handleSandboxTest = async (e: React.FormEvent) => {
    e.preventDefault();
    let parsedArgs: Record<string, unknown> = {};
    try {
      parsedArgs = JSON.parse(sandboxArgs || "{}");
    } catch {
      parsedArgs = { raw: sandboxArgs };
    }
    const res = await api.executeTool(sandboxInput, parsedArgs);
    setLastResult(res);
    await loadAll();
  };

  const handleExportDiagnostics = async () => {
    const report = await api.getDiagnosticReport();
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `nexus-diagnostics-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold tracking-tight text-nexus-text">
            Tool Execution Inspector &amp; Technical Observability
          </h1>
          <p className="text-xs text-nexus-muted">
            Strict 13-tool allowlist with <code className="text-cyan-400">shell=False</code>, fixed arguments, audit
            logs, and host utility diagnostics.
          </p>
        </div>
        <button
          onClick={handleExportDiagnostics}
          className="inline-flex items-center gap-1.5 rounded-md border border-nexus-border bg-nexus-surface px-3 py-1.5 text-xs font-medium text-nexus-text hover:border-cyan-500/40"
        >
          <Download className="h-3.5 w-3.5" />
          Export Diagnostics JSON
        </button>
      </div>

      {/* Security Gate Sandbox Tester */}
      <div className="rounded-lg border border-rose-500/30 bg-nexus-surface p-4">
        <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-nexus-text">
          <ShieldAlert className="h-4 w-4 text-rose-400" />
          Security Policy Verification Sandbox
        </div>
        <p className="mb-3 text-xs text-nexus-muted">
          Test NEXUS&apos;s command allowlist and shell-injection gate. Any unknown tool name or metacharacter payload
          is blocked before subprocess invocation and recorded in the audit log.
        </p>
        <form onSubmit={handleSandboxTest} className="grid grid-cols-1 gap-2 md:grid-cols-5">
          <input
            type="text"
            value={sandboxInput}
            onChange={(e) => setSandboxInput(e.target.value)}
            placeholder="Tool name or injection test"
            className="rounded border border-nexus-border bg-nexus-bg px-3 py-1.5 font-mono text-xs text-nexus-text md:col-span-2"
          />
          <input
            type="text"
            value={sandboxArgs}
            onChange={(e) => setSandboxArgs(e.target.value)}
            placeholder='{"refresh": false}'
            className="rounded border border-nexus-border bg-nexus-bg px-3 py-1.5 font-mono text-xs text-nexus-text md:col-span-2"
          />
          <button
            type="submit"
            className="rounded border border-rose-500/40 bg-rose-500/15 px-3 py-1.5 text-xs font-semibold text-rose-300 hover:bg-rose-500/25"
          >
            Test Security Gate
          </button>
        </form>
      </div>

      {/* Last Execution Result Inspector */}
      {lastResult && (
        <div className="rounded-lg border border-cyan-500/30 bg-nexus-surface p-4">
          <div className="mb-2 flex items-center justify-between">
            <span className="font-mono text-xs font-semibold text-cyan-400">
              Latest Result: {lastResult.tool_name} ({lastResult.duration_ms} ms)
            </span>
            <StatusBadge status={lastResult.status} />
          </div>
          {lastResult.error_message && (
            <p className="mb-2 rounded border border-rose-500/30 bg-rose-500/10 p-2 font-mono text-xs text-rose-300">
              {lastResult.error_message}
            </p>
          )}
          <pre className="max-h-60 overflow-auto rounded bg-nexus-bg p-3 font-mono text-[11px] text-nexus-muted">
            {JSON.stringify(lastResult.data, null, 2)}
          </pre>
        </div>
      )}

      {/* Allowlisted Tools Grid */}
      <div className="rounded-lg border border-nexus-border bg-nexus-surface p-4">
        <div className="mb-3 flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-emerald-400" />
          <h2 className="text-sm font-semibold">Predefined Allowlisted Tools ({tools.length})</h2>
        </div>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {tools.map((t) => (
            <div key={t.name} className="flex flex-col justify-between rounded-md border border-nexus-border bg-nexus-elevated p-3">
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs font-semibold text-cyan-400">{t.name}</span>
                  <span className="rounded border border-nexus-border bg-nexus-surface px-1.5 py-0.5 font-mono text-[10px] text-nexus-muted">
                    {t.permission_level}
                  </span>
                </div>
                <p className="mt-1 text-xs text-nexus-muted">{t.description}</p>
                <div className="mt-2 font-mono text-[10px] text-nexus-muted">
                  Exec: {t.executable || "sysfs"} {t.fixed_args.join(" ")}
                </div>
                {t.availability_note && (
                  <div className="mt-1 text-[11px] text-amber-400">{t.availability_note}</div>
                )}
              </div>
              <div className="mt-3 flex items-center justify-between border-t border-nexus-border/60 pt-2">
                <StatusBadge status={t.available_on_host ? "verified" : "partial"} label={t.available_on_host ? "Ready" : "Limited"} />
                <button
                  onClick={() => handleRunTool(t.name)}
                  disabled={runningTool === t.name}
                  className="inline-flex items-center gap-1 rounded border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-1 font-mono text-[11px] text-cyan-400 hover:bg-cyan-500/20 disabled:opacity-50"
                >
                  <Play className="h-3 w-3" />
                  {runningTool === t.name ? "Running..." : "Execute"}
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Audit Log & System Observability */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="rounded-lg border border-nexus-border bg-nexus-surface p-4 lg:col-span-2">
          <div className="mb-3 flex items-center gap-2">
            <Terminal className="h-4 w-4 text-cyan-400" />
            <h2 className="text-sm font-semibold">Tool Execution Audit Log</h2>
          </div>
          <div className="max-h-80 overflow-auto">
            <table className="w-full text-left font-mono text-[11px]">
              <thead className="border-b border-nexus-border text-nexus-muted">
                <tr>
                  <th className="py-1.5 pr-2">Time</th>
                  <th className="py-1.5 pr-2">Tool</th>
                  <th className="py-1.5 pr-2">Status</th>
                  <th className="py-1.5 pr-2">Source</th>
                  <th className="py-1.5 text-right">ms</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-nexus-border/50">
                {logs.map((l) => (
                  <tr key={l.id}>
                    <td className="py-1.5 pr-2 text-nexus-muted">{new Date(l.executed_at).toLocaleTimeString()}</td>
                    <td className="py-1.5 pr-2 text-nexus-text">{l.tool_name}</td>
                    <td className="py-1.5 pr-2"><StatusBadge status={l.status} /></td>
                    <td className="py-1.5 pr-2 text-nexus-muted">{l.source || l.error_message?.slice(0, 36) || "—"}</td>
                    <td className="py-1.5 text-right">{l.duration_ms}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="rounded-lg border border-nexus-border bg-nexus-surface p-4">
          <h2 className="mb-3 text-sm font-semibold">Host Observability</h2>
          {diag && (
            <div className="space-y-2.5 text-xs">
              <div className="flex justify-between">
                <span className="text-nexus-muted">App Health</span>
                <StatusBadge status={diag.health_status} />
              </div>
              <div className="flex justify-between">
                <span className="text-nexus-muted">Missing Utilities</span>
                <span className="font-mono text-nexus-text">{diag.capabilities.missing_tools.length}</span>
              </div>
              <div className="rounded bg-nexus-elevated p-2 font-mono text-[10px] text-nexus-muted">
                {diag.capabilities.missing_tools.join(", ") || "All core Linux tools found"}
              </div>
              <div className="text-nexus-muted">Database Counts:</div>
              <div className="grid grid-cols-2 gap-1 font-mono text-[11px]">
                {Object.entries(diag.database_stats).map(([k, v]) => (
                  <div key={k} className="flex justify-between rounded bg-nexus-elevated px-2 py-1">
                    <span className="truncate text-nexus-muted">{k}</span>
                    <span>{v}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
