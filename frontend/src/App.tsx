import React, { useEffect, useState } from "react";
import {
  Activity,
  Bot,
  Compass,
  Lock,
  Moon,
  Settings,
  Shield,
  Sun,
  Wrench,
  AlertTriangle,
} from "lucide-react";
import { MotionConfig, motion } from "framer-motion";
import { NexusLogo } from "./components/NexusLogo";
import { AdvisorPage } from "./pages/AdvisorPage";
import { AssistantPage } from "./pages/AssistantPage";
import { DashboardPage, type TelemetryPoint } from "./pages/DashboardPage";
import { ExplorerPage } from "./pages/ExplorerPage";
import { SettingsPage } from "./pages/SettingsPage";
import { ToolsPage } from "./pages/ToolsPage";
import { api, createTelemetryWebSocket } from "./services/api";
import type {
  HardwareAdvisorReport,
  HardwareSummary,
  InspectionHistoryRecord,
  LiveTelemetry,
  PrivacySettingsPublic,
} from "./types/nexus";

type NavKey = "dashboard" | "assistant" | "explorer" | "tools" | "advisor" | "settings";

export const App: React.FC = () => {
  const [nav, setNav] = useState<NavKey>("dashboard");
  const [dark, setDark] = useState(true);
  const [summary, setSummary] = useState<HardwareSummary | null>(null);
  const [advisor, setAdvisor] = useState<HardwareAdvisorReport | null>(null);
  const [privacy, setPrivacy] = useState<PrivacySettingsPublic | null>(null);
  const [live, setLive] = useState<LiveTelemetry | null>(null);
  const [telemetryHistory, setTelemetryHistory] = useState<TelemetryPoint[]>([]);
  const [inspectionHistory, setInspectionHistory] = useState<InspectionHistoryRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [pendingPrompt, setPendingPrompt] = useState<string | null>(null);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
  }, [dark]);

  const loadHardware = async (refresh = false) => {
    setLoading(true);
    try {
      const [sum, adv, priv, hist] = await Promise.all([
        api.getHardwareSummary(refresh),
        api.getAdvisorReport(refresh),
        api.getPrivacySettings(),
        api.listInspectionHistory(40),
      ]);
      setSummary(sum);
      setAdvisor(adv);
      setPrivacy(priv);
      setInspectionHistory(hist);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadHardware(false);
  }, []);

  useEffect(() => {
    let ws: WebSocket | null = null;
    try {
      ws = createTelemetryWebSocket((t) => {
        setLive(t);
        setTelemetryHistory((prev) => [
          ...prev.slice(-29),
          {
            time: new Date(t.timestamp).toLocaleTimeString([], { hour12: false, minute: "2-digit", second: "2-digit" }),
            cpu: t.cpu_utilization_percent,
            memory: t.memory_utilization_percent,
          },
        ]);
      });
    } catch {
      // ignore ws init failure
    }
    return () => {
      ws?.close();
    };
  }, []);

  const jumpToAssistant = (q: string) => {
    setPendingPrompt(q);
    setNav("assistant");
  };

  const navItems: Array<{ key: NavKey; label: string; icon: React.ComponentType<{ className?: string }> }> = [
    { key: "dashboard", label: "Dashboard", icon: Activity },
    { key: "assistant", label: "AI Assistant", icon: Bot },
    { key: "explorer", label: "Hardware Explorer", icon: Compass },
    { key: "tools", label: "Tool Inspector", icon: Shield },
    { key: "advisor", label: "Upgrade Advisor", icon: Wrench },
    { key: "settings", label: "Model & Privacy", icon: Settings },
  ];

  return (
    <MotionConfig reducedMotion="user">
      <div className="flex min-h-screen flex-col bg-nexus-bg text-nexus-text">
        {/* Top Bar */}
        <header className="sticky top-0 z-20 border-b border-nexus-border bg-nexus-surface/95 backdrop-blur">
          <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-2.5">
            <div className="flex items-center gap-3">
              <NexusLogo size={28} />
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-mono text-sm font-bold tracking-wider text-nexus-text">NEXUS</span>
                  <span className="hidden rounded border border-nexus-border bg-nexus-elevated px-1.5 py-0.5 font-mono text-[10px] text-nexus-muted sm:inline">
                    v1.0.0
                  </span>
                </div>
                <p className="hidden text-[11px] text-nexus-muted md:block">
                  Local Linux Hardware Intelligence &amp; Diagnostics
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2">
              {summary && (
                <span className="hidden rounded border border-nexus-border bg-nexus-elevated px-2 py-1 font-mono text-[11px] text-nexus-muted md:inline">
                  {summary.capabilities.distribution || summary.capabilities.os_platform} · {summary.capabilities.architecture}
                </span>
              )}
              {privacy?.external_transmission_active ? (
                <span className="inline-flex items-center gap-1 rounded border border-amber-500/30 bg-amber-500/10 px-2 py-1 font-mono text-[11px] text-amber-400">
                  <AlertTriangle className="h-3 w-3" /> Cloud Opt-In
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 rounded border border-emerald-500/30 bg-emerald-500/10 px-2 py-1 font-mono text-[11px] text-emerald-400">
                  <Lock className="h-3 w-3" /> Local Only
                </span>
              )}
              <button
                onClick={() => setDark((d) => !d)}
                title="Toggle dark/light theme"
                className="rounded-md border border-nexus-border bg-nexus-elevated p-1.5 text-nexus-muted transition hover:text-nexus-text"
              >
                {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
              </button>
            </div>
          </div>

          {/* Primary Navigation */}
          <nav className="mx-auto flex max-w-7xl gap-1 overflow-x-auto px-4 pb-2">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = nav === item.key;
              return (
                <button
                  key={item.key}
                  onClick={() => setNav(item.key)}
                  className={`inline-flex shrink-0 items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition ${
                    active
                      ? "bg-cyan-500/15 text-cyan-400 border border-cyan-500/30"
                      : "text-nexus-muted hover:bg-nexus-elevated hover:text-nexus-text border border-transparent"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {item.label}
                </button>
              );
            })}
          </nav>
        </header>

        {/* Main Content */}
        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-5">
          <motion.div
            key={nav}
            initial={{ opacity: 0, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.15 }}
          >
            {nav === "dashboard" && (
              <DashboardPage
                summary={summary}
                live={live}
                history={telemetryHistory}
                loading={loading}
                onRefresh={() => loadHardware(true)}
                onAskAssistant={jumpToAssistant}
              />
            )}
            {nav === "assistant" && (
              <AssistantPage
                privacy={privacy}
                pendingPrompt={pendingPrompt}
                onConsumePendingPrompt={() => setPendingPrompt(null)}
              />
            )}
            {nav === "explorer" && (
              <ExplorerPage summary={summary} inspectionHistory={inspectionHistory} />
            )}
            {nav === "tools" && <ToolsPage />}
            {nav === "advisor" && (
              <AdvisorPage report={advisor} onAskAssistant={jumpToAssistant} />
            )}
            {nav === "settings" && (
              <SettingsPage privacy={privacy} onUpdated={(p) => setPrivacy(p)} />
            )}
          </motion.div>
        </main>
      </div>
    </MotionConfig>
  );
};

export default App;
