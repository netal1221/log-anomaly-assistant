import type {
  ChatMessage,
  DashboardSnapshot,
  DetectorSettings,
  Incident,
  RunbookMatch,
  SimulatorStatus,
} from "./types";

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getDashboard: () => request<DashboardSnapshot>("/api/dashboard"),

  configureSimulator: (body: {
    simulator_running?: boolean;
    scenario?: string;
    rate_per_sec?: number;
  }) =>
    request<SimulatorStatus>("/api/simulator/config", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  triggerBurst: (scenario: string, count = 12) =>
    request<{ triggered: string; count: number }>("/api/simulator/burst", {
      method: "POST",
      body: JSON.stringify({ scenario, count }),
    }),

  ingestLogs: (lines: string[]) =>
    request<{ processed: number }>("/api/logs/ingest", {
      method: "POST",
      body: JSON.stringify({ lines }),
    }),

  updateIncident: (
    id: number,
    body: {
      status: "OPEN" | "INVESTIGATING" | "RESOLVED";
      resolution_notes?: string;
      feedback_helpful?: number | null;
      save_as_runbook?: boolean;
      runbook_title?: string;
    }
  ) =>
    request<Incident>(`/api/incidents/${id}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),

  getChatMessages: (incidentId: number) =>
    request<ChatMessage[]>(`/api/incidents/${incidentId}/chat`),

  sendChatMessage: (incidentId: number, question: string) =>
    request<{
      user_message: ChatMessage;
      assistant_message: ChatMessage;
      matches: RunbookMatch[];
      mode: string;
    }>(`/api/incidents/${incidentId}/chat`, {
      method: "POST",
      body: JSON.stringify({ question }),
    }),

  updateSettings: (settings: DetectorSettings) =>
    request<DetectorSettings>("/api/settings", {
      method: "PUT",
      body: JSON.stringify(settings),
    }),

  listRunbooks: () => request<RunbookMatch[]>("/api/runbooks"),

  createRunbook: (body: {
    title: string;
    category: string;
    severity_hint: "MEDIUM" | "HIGH" | "CRITICAL";
    error_pattern: string;
    root_cause: string;
    fix_steps: string[];
    prevention: string;
  }) =>
    request<RunbookMatch>("/api/runbooks", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  searchRunbooks: (query: string, top_k = 5) =>
    request<{
      raw_query: string;
      normalized_query: string;
      matches: RunbookMatch[];
    }>("/api/runbooks/search", {
      method: "POST",
      body: JSON.stringify({ query, top_k }),
    }),

  resetDemo: () =>
    request<{ reset: boolean }>("/api/demo/reset", {
      method: "POST",
    }),
};
