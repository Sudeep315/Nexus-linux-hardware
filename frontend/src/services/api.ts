import type {
  ChatResponse,
  ConversationDetail,
  ConversationSummary,
  DiagnosticReport,
  HardwareAdvisorReport,
  HardwareSummary,
  InspectionHistoryRecord,
  LiveTelemetry,
  PrivacySettingsPublic,
  ToolExecutionLog,
  ToolResult,
  ToolSpec,
  ToolTraceStep,
} from "../types/nexus";

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getHealth: () => fetchJson<Record<string, unknown>>("/api/health"),
  getHardwareSummary: (refresh = false) => fetchJson<HardwareSummary>(`/api/hardware/summary?refresh=${refresh}`),
  getLiveTelemetry: () => fetchJson<LiveTelemetry>("/api/hardware/live"),
  getAdvisorReport: (refresh = false) => fetchJson<HardwareAdvisorReport>(`/api/hardware/advisor?refresh=${refresh}`),
  listTools: () => fetchJson<ToolSpec[]>("/api/tools"),
  executeTool: (toolName: string, args: Record<string, unknown> = {}) =>
    fetchJson<ToolResult>("/api/tools/execute", {
      method: "POST",
      body: JSON.stringify({ tool_name: toolName, arguments: args }),
    }),
  listToolLogs: (limit = 100) => fetchJson<ToolExecutionLog[]>(`/api/tools/logs?limit=${limit}`),
  listInspectionHistory: (limit = 50) => fetchJson<InspectionHistoryRecord[]>(`/api/inspection/history?limit=${limit}`),
  listConversations: () => fetchJson<ConversationSummary[]>("/api/conversations"),
  createConversation: (title = "New Hardware Session") =>
    fetchJson<{ id: string; title: string }>(`/api/conversations?title=${encodeURIComponent(title)}`, {
      method: "POST",
    }),
  getConversation: (id: string) => fetchJson<ConversationDetail>(`/api/conversations/${id}`),
  exportConversation: (id: string, fmt: "markdown" | "json" = "markdown") =>
    fetchJson<{ format: string; filename: string; content: unknown }>(`/api/conversations/${id}/export?fmt=${fmt}`),
  deleteConversation: (id: string) => fetchJson<{ deleted: boolean }>(`/api/conversations/${id}`, { method: "DELETE" }),
  clearConversations: () => fetchJson<{ deleted_count: number }>("/api/conversations", { method: "DELETE" }),
  getPrivacySettings: () => fetchJson<PrivacySettingsPublic>("/api/settings/privacy"),
  updatePrivacySettings: (payload: Record<string, unknown>) =>
    fetchJson<PrivacySettingsPublic>("/api/settings/privacy", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  getDiagnosticReport: () => fetchJson<DiagnosticReport>("/api/diagnostics/report"),

  async streamChat(
    payload: { conversation_id?: string | null; message: string; refresh_hardware?: boolean },
    onStage: (step: ToolTraceStep) => void,
    onDone: (resp: ChatResponse) => void,
    onError: (err: string) => void
  ): Promise<void> {
    const res = await fetch("/api/chat/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok || !res.body) {
      onError(`Stream request failed (${res.status})`);
      return;
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split("\n\n");
      buffer = blocks.pop() || "";

      for (const block of blocks) {
        const lines = block.split("\n");
        let evType = "message";
        let dataStr = "";
        for (const line of lines) {
          if (line.startsWith("event:")) evType = line.slice(6).trim();
          else if (line.startsWith("data:")) dataStr += line.slice(5).trim();
        }
        if (!dataStr) continue;
        try {
          const parsed = JSON.parse(dataStr);
          if (evType === "stage") onStage(parsed as ToolTraceStep);
          else if (evType === "done") onDone(parsed as ChatResponse);
          else if (evType === "error") onError(parsed.message || "Streaming error");
        } catch {
          // ignore malformed SSE chunk
        }
      }
    }
  },
};

export function createTelemetryWebSocket(onData: (t: LiveTelemetry) => void): WebSocket {
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  const ws = new WebSocket(`${proto}//${window.location.host}/ws/telemetry`);
  ws.onmessage = (ev) => {
    try {
      onData(JSON.parse(ev.data) as LiveTelemetry);
    } catch {
      // ignore
    }
  };
  return ws;
}
