import React, { useEffect, useRef, useState } from "react";
import {
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  Download,
  Lock,
  MessageSquarePlus,
  RefreshCw,
  Send,
  ShieldCheck,
  Terminal,
  Trash2,
  AlertTriangle,
} from "lucide-react";
import { MarkdownText } from "../components/MarkdownText";
import { StatusBadge } from "../components/StatusBadge";
import { api } from "../services/api";
import type {
  ConversationSummary,
  MessageRecord,
  PrivacySettingsPublic,
  ToolTraceStep,
} from "../types/nexus";

const SUGGESTED_QUESTIONS = [
  "Can I upgrade my RAM, and how much?",
  "How much RAM do I have?",
  "What is the difference between installed RAM and usable RAM?",
  "Is my SSD NVMe or SATA?",
  "What processor do I have?",
  "Which GPU is installed?",
  "Can I run local LLMs on this machine?",
  "Is my system overheating?",
];

interface AssistantPageProps {
  privacy: PrivacySettingsPublic | null;
  pendingPrompt: string | null;
  onConsumePendingPrompt: () => void;
}

export const AssistantPage: React.FC<AssistantPageProps> = ({
  privacy,
  pendingPrompt,
  onConsumePendingPrompt,
}) => {
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<MessageRecord[]>([]);
  const [input, setInput] = useState("");
  const [refreshHardware, setRefreshHardware] = useState(false);
  const [sending, setSending] = useState(false);
  const [liveStages, setLiveStages] = useState<ToolTraceStep[]>([]);
  const [expandedTraceMsg, setExpandedTraceMsg] = useState<Record<string, boolean>>({});
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [cachedCategories, setCachedCategories] = useState<string[]>([]);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  const loadConversations = async () => {
    try {
      const list = await api.listConversations();
      setConversations(list);
    } catch {
      // ignore
    }
  };

  const openConversation = async (id: string) => {
    setActiveConvId(id);
    try {
      const detail = await api.getConversation(id);
      setMessages(detail.messages);
      setCachedCategories(detail.cached_categories);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadConversations();
  }, []);

  useEffect(() => {
    if (pendingPrompt) {
      onConsumePendingPrompt();
      void handleSend(pendingPrompt);
    }
  }, [pendingPrompt]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, liveStages]);

  const handleNewChat = () => {
    setActiveConvId(null);
    setMessages([]);
    setCachedCategories([]);
    setLiveStages([]);
  };

  const handleSend = async (customText?: string) => {
    const text = (customText ?? input).trim();
    if (!text || sending) return;
    if (!customText) setInput("");

    const tempUserMsg: MessageRecord = {
      id: `tmp-${Date.now()}`,
      conversation_id: activeConvId || "pending",
      role: "user",
      content: text,
      ai_mode: null,
      model_used: null,
      tool_traces: [],
      sources_used: [],
      follow_up_suggestions: [],
      created_at: new Date().toISOString(),
    };

    setMessages((prev) => [...prev, tempUserMsg]);
    setSending(true);
    setLiveStages([]);

    await api.streamChat(
      { conversation_id: activeConvId, message: text, refresh_hardware: refreshHardware },
      (step) => {
        setLiveStages((prev) => [...prev, step]);
      },
      async (resp) => {
        setActiveConvId(resp.conversation_id);
        setSending(false);
        setLiveStages([]);
        await openConversation(resp.conversation_id);
        await loadConversations();
      },
      (err) => {
        setSending(false);
        setMessages((prev) => [
          ...prev,
          {
            id: `err-${Date.now()}`,
            conversation_id: activeConvId || "err",
            role: "assistant",
            content: `Inspection error: ${err}`,
            ai_mode: "deterministic",
            model_used: "error",
            tool_traces: [],
            sources_used: [],
            follow_up_suggestions: [],
            created_at: new Date().toISOString(),
          },
        ]);
      }
    );
  };

  const handleCopy = (id: string, text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1500);
  };

  const handleExport = async () => {
    if (!activeConvId) return;
    const data = await api.exportConversation(activeConvId, "markdown");
    const blob = new Blob([String(data.content)], { type: "text/markdown" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = data.filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleClearAll = async () => {
    await api.clearConversations();
    setConversations([]);
    handleNewChat();
  };

  return (
    <div className="grid h-[calc(100vh-8.5rem)] min-h-[540px] grid-cols-1 gap-4 lg:grid-cols-4">
      {/* Left History Sidebar */}
      <aside className="flex flex-col rounded-lg border border-nexus-border bg-nexus-surface p-3 lg:col-span-1">
        <div className="mb-3 flex items-center justify-between gap-2">
          <button
            onClick={handleNewChat}
            className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-md bg-cyan-500 px-3 py-2 text-xs font-semibold text-slate-950 transition hover:bg-cyan-400"
          >
            <MessageSquarePlus className="h-3.5 w-3.5" />
            New Session
          </button>
          {conversations.length > 0 && (
            <button
              onClick={handleClearAll}
              title="Clear all conversations"
              className="rounded-md border border-nexus-border p-2 text-nexus-muted transition hover:border-rose-500/40 hover:text-rose-400"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          )}
        </div>

        <div className="mb-2 text-[11px] font-medium uppercase tracking-wider text-nexus-muted">
          Session History ({conversations.length})
        </div>
        <div className="flex-1 space-y-1.5 overflow-y-auto pr-1">
          {conversations.length === 0 ? (
            <p className="py-6 text-center text-xs text-nexus-muted">No saved sessions yet.</p>
          ) : (
            conversations.map((c) => (
              <div
                key={c.id}
                onClick={() => openConversation(c.id)}
                className={`group flex cursor-pointer items-center justify-between rounded-md border px-2.5 py-2 text-xs transition ${
                  activeConvId === c.id
                    ? "border-cyan-500/40 bg-cyan-500/10 text-nexus-text"
                    : "border-transparent hover:bg-nexus-elevated text-nexus-muted"
                }`}
              >
                <div className="min-w-0 flex-1">
                  <div className="truncate font-medium text-nexus-text">{c.title}</div>
                  <div className="mt-0.5 font-mono text-[10px] text-nexus-muted">
                    {c.message_count} msgs · {c.cached_categories.slice(0, 3).join(", ") || "fresh"}
                  </div>
                </div>
                <button
                  onClick={async (e) => {
                    e.stopPropagation();
                    await api.deleteConversation(c.id);
                    if (activeConvId === c.id) handleNewChat();
                    await loadConversations();
                  }}
                  className="ml-2 hidden text-nexus-muted hover:text-rose-400 group-hover:block"
                >
                  <Trash2 className="h-3 w-3" />
                </button>
              </div>
            ))
          )}
        </div>

        {/* Active Context Pill */}
        <div className="mt-3 rounded-md border border-nexus-border bg-nexus-elevated p-2.5 text-[11px]">
          <div className="font-semibold text-nexus-text">Session Hardware Context</div>
          <div className="mt-1 font-mono text-[10px] text-nexus-muted">
            {cachedCategories.length > 0 ? `Cached: ${cachedCategories.join(", ")}` : "No hardware inspected yet"}
          </div>
        </div>
      </aside>

      {/* Main Chat Canvas */}
      <section className="flex flex-col overflow-hidden rounded-lg border border-nexus-border bg-nexus-surface lg:col-span-3">
        {/* Top Context Banner */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-nexus-border px-4 py-2.5">
          <div className="flex items-center gap-2 text-xs">
            {privacy?.external_transmission_active ? (
              <span className="inline-flex items-center gap-1.5 rounded border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 font-mono text-[11px] text-amber-400">
                <AlertTriangle className="h-3 w-3" />
                CLOUD OPT-IN ACTIVE ({privacy.cloud_model})
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 rounded border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 font-mono text-[11px] text-emerald-400">
                <Lock className="h-3 w-3" />
                LOCAL PRIVACY MODE ({privacy?.ai_mode === "local" ? privacy.ollama_model : "deterministic"})
              </span>
            )}
            <span className="hidden text-nexus-muted sm:inline">· Strict read-only allowlist</span>
          </div>

          <div className="flex items-center gap-2">
            <label className="flex cursor-pointer items-center gap-1.5 text-xs text-nexus-muted">
              <input
                type="checkbox"
                checked={refreshHardware}
                onChange={(e) => setRefreshHardware(e.target.checked)}
                className="rounded border-nexus-border accent-cyan-500"
              />
              <RefreshCw className="h-3 w-3" />
              Force live re-scan
            </label>
            {activeConvId && (
              <button
                onClick={handleExport}
                className="inline-flex items-center gap-1 rounded border border-nexus-border bg-nexus-elevated px-2.5 py-1 text-xs text-nexus-text hover:border-cyan-500/40"
              >
                <Download className="h-3 w-3" />
                Export .md
              </button>
            )}
          </div>
        </div>

        {/* Messages Area */}
        <div className="flex-1 space-y-4 overflow-y-auto p-4">
          {messages.length === 0 && (
            <div className="mx-auto max-w-2xl py-8">
              <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-nexus-text">
                <ShieldCheck className="h-4 w-4 text-cyan-400" />
                Verified Hardware Q&amp;A Assistant
              </div>
              <p className="mb-5 text-xs leading-relaxed text-nexus-muted">
                Ask technical questions about your machine. NEXUS selects predefined, read-only system inspection
                tools, parses raw outputs into validated schemas, and never invents unverified specifications.
              </p>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {SUGGESTED_QUESTIONS.map((q) => (
                  <button
                    key={q}
                    onClick={() => handleSend(q)}
                    className="rounded-md border border-nexus-border bg-nexus-elevated px-3 py-2 text-left text-xs text-nexus-text transition hover:border-cyan-500/40 hover:bg-cyan-500/5"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((m) => {
            const isUser = m.role === "user";
            const isExpanded = !!expandedTraceMsg[m.id];
            return (
              <div key={m.id} className={`flex flex-col ${isUser ? "items-end" : "items-start"}`}>
                <div
                  className={`max-w-3xl rounded-lg border px-4 py-3 ${
                    isUser
                      ? "border-cyan-500/30 bg-cyan-500/10 text-nexus-text"
                      : "w-full border-nexus-border bg-nexus-elevated/60 text-nexus-text"
                  }`}
                >
                  {isUser ? (
                    <p className="text-sm">{m.content}</p>
                  ) : (
                    <>
                      <MarkdownText content={m.content} />

                      {/* Sources + Model + Copy */}
                      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-nexus-border/70 pt-2.5 text-[11px]">
                        <div className="flex flex-wrap items-center gap-1.5">
                          {m.model_used && (
                            <span className="rounded bg-nexus-surface px-1.5 py-0.5 font-mono text-[10px] text-nexus-muted">
                              {m.model_used}
                            </span>
                          )}
                          {m.sources_used.map((s) => (
                            <span
                              key={s}
                              className="rounded border border-emerald-500/30 bg-emerald-500/10 px-1.5 py-0.5 font-mono text-[10px] text-emerald-400"
                            >
                              src: {s}
                            </span>
                          ))}
                        </div>
                        <div className="flex items-center gap-2">
                          {m.tool_traces.length > 0 && (
                            <button
                              onClick={() =>
                                setExpandedTraceMsg((prev) => ({ ...prev, [m.id]: !prev[m.id] }))
                              }
                              className="inline-flex items-center gap-1 font-mono text-[11px] text-cyan-400 hover:underline"
                            >
                              {isExpanded ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
                              <Terminal className="h-3 w-3" />
                              Tool Pipeline ({m.tool_traces.length})
                            </button>
                          )}
                          <button
                            onClick={() => handleCopy(m.id, m.content)}
                            className="inline-flex items-center gap-1 text-nexus-muted hover:text-nexus-text"
                          >
                            {copiedId === m.id ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
                            {copiedId === m.id ? "Copied" : "Copy"}
                          </button>
                        </div>
                      </div>

                      {/* Expandable Tool Execution Logs */}
                      {isExpanded && m.tool_traces.length > 0 && (
                        <div className="mt-3 space-y-1.5 rounded-md border border-nexus-border bg-nexus-bg p-3 font-mono text-[11px]">
                          {m.tool_traces.map((t, idx) => (
                            <div key={idx} className="space-y-1 border-b border-nexus-border/50 pb-1.5 last:border-0 last:pb-0">
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <span className="text-nexus-text">
                                  <span className="text-cyan-400">[{t.stage}]</span> {t.label}
                                </span>
                                <div className="flex items-center gap-2">
                                  {t.duration_ms != null && <span className="text-nexus-muted">{t.duration_ms}ms</span>}
                                  <StatusBadge status={t.status} />
                                </div>
                              </div>
                              {t.detail && <div className="text-[10px] text-nexus-muted">{t.detail}</div>}
                            </div>
                          ))}
                        </div>
                      )}

                      {/* Follow-up Suggestions */}
                      {m.follow_up_suggestions.length > 0 && (
                        <div className="mt-3 flex flex-wrap gap-1.5">
                          {m.follow_up_suggestions.map((f) => (
                            <button
                              key={f}
                              onClick={() => handleSend(f)}
                              className="rounded-full border border-nexus-border bg-nexus-surface px-2.5 py-1 text-[11px] text-nexus-muted transition hover:border-cyan-500/40 hover:text-cyan-400"
                            >
                              {f}
                            </button>
                          ))}
                        </div>
                      )}
                    </>
                  )}
                </div>
              </div>
            );
          })}

          {/* Live Streaming Pipeline Progress */}
          {sending && (
            <div className="rounded-lg border border-cyan-500/30 bg-nexus-elevated/70 p-3 font-mono text-xs">
              <div className="mb-2 flex items-center gap-2 font-semibold text-cyan-400">
                <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                Executing Hardware Verification Pipeline...
              </div>
              <div className="space-y-1">
                {liveStages.map((s, idx) => (
                  <div key={idx} className="flex items-center justify-between text-[11px] text-nexus-muted">
                    <span>
                      [{s.stage}] {s.label}
                    </span>
                    <StatusBadge status={s.status} />
                  </div>
                ))}
              </div>
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        {/* Input Composer */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void handleSend();
          }}
          className="flex items-center gap-2 border-t border-nexus-border p-3"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask about your RAM, upgrade slots, SSD type, GPU VRAM, thermals, or local LLM suitability..."
            className="flex-1 rounded-md border border-nexus-border bg-nexus-bg px-3 py-2 text-sm text-nexus-text placeholder:text-nexus-muted focus:border-cyan-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={sending || !input.trim()}
            className="inline-flex items-center gap-1.5 rounded-md bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
          >
            <Send className="h-3.5 w-3.5" />
            Inspect &amp; Ask
          </button>
        </form>
      </section>
    </div>
  );
};
