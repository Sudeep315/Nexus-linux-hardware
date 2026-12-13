import React, { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Cloud, Cpu, Lock, Save, Shield } from "lucide-react";
import { api } from "../services/api";
import type { PrivacySettingsPublic } from "../types/nexus";

interface SettingsPageProps {
  privacy: PrivacySettingsPublic | null;
  onUpdated: (p: PrivacySettingsPublic) => void;
}

export const SettingsPage: React.FC<SettingsPageProps> = ({ privacy, onUpdated }) => {
  const [aiMode, setAiMode] = useState<"local" | "cloud" | "deterministic">("local");
  const [ollamaUrl, setOllamaUrl] = useState("http://127.0.0.1:11434");
  const [ollamaModel, setOllamaModel] = useState("qwen2.5:7b-instruct");
  const [cloudConsent, setCloudConsent] = useState(false);
  const [cloudBaseUrl, setCloudBaseUrl] = useState("https://api.openai.com/v1");
  const [cloudModel, setCloudModel] = useState("gpt-4o-mini");
  const [cloudKey, setCloudKey] = useState("");
  const [redactSerials, setRedactSerials] = useState(true);
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!privacy) return;
    setAiMode(privacy.ai_mode);
    setOllamaUrl(privacy.ollama_base_url);
    setOllamaModel(privacy.ollama_model);
    setCloudConsent(privacy.cloud_consent_granted);
    setCloudBaseUrl(privacy.cloud_base_url);
    setCloudModel(privacy.cloud_model);
    setRedactSerials(privacy.privacy_redact_serials);
  }, [privacy]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSavedMsg(null);
    try {
      const payload: Record<string, unknown> = {
        ai_mode: aiMode,
        ollama_base_url: ollamaUrl,
        ollama_model: ollamaModel,
        cloud_consent_granted: cloudConsent,
        cloud_base_url: cloudBaseUrl,
        cloud_model: cloudModel,
        privacy_redact_serials: redactSerials,
      };
      if (cloudKey.trim()) {
        payload.cloud_api_key = cloudKey.trim();
      }
      const updated = await api.updatePrivacySettings(payload);
      setCloudKey("");
      onUpdated(updated);
      setSavedMsg("Privacy & AI configuration saved.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={handleSave} className="mx-auto max-w-4xl space-y-5">
      <div>
        <h1 className="text-lg font-semibold tracking-tight text-nexus-text">AI Model &amp; Privacy Settings</h1>
        <p className="text-xs text-nexus-muted">
          Control whether hardware telemetry stays strictly on-device via Ollama / Deterministic Engine or opts into an
          external OpenAI-compatible provider.
        </p>
      </div>

      {/* Mode Selection Cards */}
      <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
        <button
          type="button"
          onClick={() => setAiMode("local")}
          className={`rounded-lg border p-4 text-left transition ${
            aiMode === "local"
              ? "border-emerald-500/60 bg-emerald-500/10"
              : "border-nexus-border bg-nexus-surface hover:border-nexus-muted"
          }`}
        >
          <div className="mb-2 flex items-center justify-between">
            <Lock className="h-4 w-4 text-emerald-400" />
            <span className="font-mono text-[10px] text-emerald-400">MODE A · ZERO EGRESS</span>
          </div>
          <div className="text-sm font-semibold text-nexus-text">Fully Local (Ollama)</div>
          <p className="mt-1 text-xs text-nexus-muted">
            Runs locally via Ollama with automatic deterministic fallback. Zero data leaves this machine.
          </p>
        </button>

        <button
          type="button"
          onClick={() => setAiMode("deterministic")}
          className={`rounded-lg border p-4 text-left transition ${
            aiMode === "deterministic"
              ? "border-cyan-500/60 bg-cyan-500/10"
              : "border-nexus-border bg-nexus-surface hover:border-nexus-muted"
          }`}
        >
          <div className="mb-2 flex items-center justify-between">
            <Cpu className="h-4 w-4 text-cyan-400" />
            <span className="font-mono text-[10px] text-cyan-400">MODE C · AIR-GAPPED</span>
          </div>
          <div className="text-sm font-semibold text-nexus-text">Deterministic Local Engine</div>
          <p className="mt-1 text-xs text-nexus-muted">
            Pure rule-grounded tool routing and structured answer synthesis without an external LLM daemon.
          </p>
        </button>

        <button
          type="button"
          onClick={() => setAiMode("cloud")}
          className={`rounded-lg border p-4 text-left transition ${
            aiMode === "cloud"
              ? "border-amber-500/60 bg-amber-500/10"
              : "border-nexus-border bg-nexus-surface hover:border-nexus-muted"
          }`}
        >
          <div className="mb-2 flex items-center justify-between">
            <Cloud className="h-4 w-4 text-amber-400" />
            <span className="font-mono text-[10px] text-amber-400">MODE B · OPT-IN</span>
          </div>
          <div className="text-sm font-semibold text-nexus-text">Cloud AI (OpenAI API)</div>
          <p className="mt-1 text-xs text-nexus-muted">
            Sends minimal inspected hardware context to your configured cloud endpoint only after explicit consent.
          </p>
        </button>
      </div>

      {/* Ollama Config */}
      <div className="rounded-lg border border-nexus-border bg-nexus-surface p-4 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-nexus-text">Local Ollama Runtime</h2>
          <span
            className={`font-mono text-[11px] ${
              privacy?.ollama_reachable ? "text-emerald-400" : "text-amber-400"
            }`}
          >
            {privacy?.ollama_reachable ? `Connected (${privacy.ollama_models.length} models)` : "Daemon not detected"}
          </span>
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label className="block text-xs">
            <span className="text-nexus-muted">Ollama Base URL</span>
            <input
              type="text"
              value={ollamaUrl}
              onChange={(e) => setOllamaUrl(e.target.value)}
              className="mt-1 w-full rounded border border-nexus-border bg-nexus-bg px-3 py-1.5 font-mono text-xs text-nexus-text"
            />
          </label>
          <label className="block text-xs">
            <span className="text-nexus-muted">Ollama Model</span>
            {privacy?.ollama_models.length ? (
              <select
                value={ollamaModel}
                onChange={(e) => setOllamaModel(e.target.value)}
                className="mt-1 w-full rounded border border-nexus-border bg-nexus-bg px-3 py-1.5 font-mono text-xs text-nexus-text"
              >
                {!privacy.ollama_models.includes(ollamaModel) && (
                  <option value={ollamaModel}>{ollamaModel}</option>
                )}
                {privacy.ollama_models.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            ) : (
              <input
                type="text"
                value={ollamaModel}
                onChange={(e) => setOllamaModel(e.target.value)}
                className="mt-1 w-full rounded border border-nexus-border bg-nexus-bg px-3 py-1.5 font-mono text-xs text-nexus-text"
              />
            )}
          </label>
        </div>
      </div>

      {/* Cloud Opt-In Config */}
      <div className="rounded-lg border border-nexus-border bg-nexus-surface p-4 space-y-3">
        <div className="flex items-center gap-2">
          <AlertTriangle className="h-4 w-4 text-amber-400" />
          <h2 className="text-sm font-semibold text-nexus-text">Cloud AI Opt-In &amp; Privacy Disclosure</h2>
        </div>
        <p className="rounded border border-amber-500/30 bg-amber-500/10 p-2.5 text-xs text-amber-300">
          When Cloud AI mode is active AND consent is granted, only the minimal parsed hardware JSON required to answer
          your question is transmitted to the external endpoint. Serial numbers remain redacted when enabled below.
        </p>

        <label className="flex cursor-pointer items-center gap-2 text-xs text-nexus-text">
          <input
            type="checkbox"
            checked={cloudConsent}
            onChange={(e) => setCloudConsent(e.target.checked)}
            className="rounded border-nexus-border accent-amber-500"
          />
          I explicitly consent to transmitting minimal inspected hardware context to the configured Cloud AI endpoint.
        </label>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <label className="block text-xs">
            <span className="text-nexus-muted">Cloud Base URL</span>
            <input
              type="text"
              value={cloudBaseUrl}
              onChange={(e) => setCloudBaseUrl(e.target.value)}
              className="mt-1 w-full rounded border border-nexus-border bg-nexus-bg px-3 py-1.5 font-mono text-xs text-nexus-text"
            />
          </label>
          <label className="block text-xs">
            <span className="text-nexus-muted">Model</span>
            <input
              type="text"
              value={cloudModel}
              onChange={(e) => setCloudModel(e.target.value)}
              className="mt-1 w-full rounded border border-nexus-border bg-nexus-bg px-3 py-1.5 font-mono text-xs text-nexus-text"
            />
          </label>
          <label className="block text-xs">
            <span className="text-nexus-muted">
              API Key {privacy?.cloud_api_key_configured ? "(Configured)" : "(Not set)"}
            </span>
            <input
              type="password"
              value={cloudKey}
              onChange={(e) => setCloudKey(e.target.value)}
              placeholder={privacy?.cloud_api_key_configured ? "•••••••• (leave blank to keep)" : "sk-..."}
              className="mt-1 w-full rounded border border-nexus-border bg-nexus-bg px-3 py-1.5 font-mono text-xs text-nexus-text"
            />
          </label>
        </div>
      </div>

      {/* Data Minimization */}
      <div className="rounded-lg border border-nexus-border bg-nexus-surface p-4">
        <div className="mb-2 flex items-center gap-2">
          <Shield className="h-4 w-4 text-cyan-400" />
          <h2 className="text-sm font-semibold text-nexus-text">Data Minimization &amp; Serial Redaction</h2>
        </div>
        <label className="flex cursor-pointer items-center gap-2 text-xs text-nexus-text">
          <input
            type="checkbox"
            checked={redactSerials}
            onChange={(e) => setRedactSerials(e.target.checked)}
            className="rounded border-nexus-border accent-cyan-500"
          />
          Redact motherboard/chassis serial numbers from inspection outputs and API payloads
        </label>
      </div>

      <div className="flex items-center justify-between">
        {savedMsg ? (
          <span className="inline-flex items-center gap-1.5 text-xs text-emerald-400">
            <CheckCircle2 className="h-4 w-4" />
            {savedMsg}
          </span>
        ) : (
          <span />
        )}
        <button
          type="submit"
          disabled={saving}
          className="inline-flex items-center gap-1.5 rounded-md bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
        >
          <Save className="h-3.5 w-3.5" />
          {saving ? "Saving..." : "Save Configuration"}
        </button>
      </div>
    </form>
  );
};
