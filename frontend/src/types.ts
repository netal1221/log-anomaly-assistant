export type LogLevel = "INFO" | "WARN" | "ERROR" | "CRITICAL" | "DEBUG";

export interface ParsedLog {
  timestamp: string;
  level: LogLevel;
  service: string;
  message: string;
  normalized_template: string;
  template_hash: string;
  entities: {
    ips?: string[];
    uuids?: string[];
    paths?: string[];
  };
  raw: string;
}

export interface MetricBucket {
  bucket_id?: number;
  bucket_ts: string;
  total_logs: number;
  error_logs: number;
  warn_logs: number;
  z_score: number;
  baseline_mean: number;
  baseline_std?: number;
  is_anomaly: boolean | number;
}

export interface RunbookMatch {
  id: string;
  title: string;
  category: string;
  severity_hint: string;
  error_pattern: string;
  root_cause: string;
  fix_steps: string[];
  prevention: string;
  cosine_similarity?: number;
}

export interface Incident {
  id: number;
  created_at: string;
  updated_at: string;
  service: string;
  severity: "MEDIUM" | "HIGH" | "CRITICAL";
  level: string;
  raw_sample: string;
  normalized_template: string;
  template_hash: string;
  z_score: number;
  error_count: number;
  baseline_mean: number;
  occurrence_count: number;
  status: "OPEN" | "INVESTIGATING" | "RESOLVED";
  top_runbook_id: string | null;
  top_similarity: number;
  suggested_fixes: RunbookMatch[];
  entities: {
    ips?: string[];
    uuids?: string[];
    paths?: string[];
  };
  resolution_notes: string;
  feedback_helpful: number | null;
}

export interface ChatMessage {
  id: number;
  incident_id: number;
  role: "user" | "assistant";
  content: string;
  created_at: string;
}

export interface DetectorSettings {
  bucket_seconds: number;
  window_size: number;
  z_threshold: number;
  min_errors_for_alert: number;
  cooldown_seconds: number;
}

export interface SimulatorStatus {
  simulator_running: boolean;
  scenario: string;
  rate_per_sec: number;
  available_scenarios: Record<string, string>;
  log_file: string;
  connected_ws_clients: number;
}

export interface KnowledgeBaseStatus {
  embedding_model: string;
  model_status: string;
  model_error: string | null;
  runbook_count: number;
  similarity_metric: string;
}

export interface DashboardStats {
  total_incidents: number;
  open_incidents: number;
  investigating_incidents: number;
  resolved_incidents: number;
  peak_z_score: number;
  avg_similarity: number;
}

export interface DashboardSnapshot {
  logs: ParsedLog[];
  metrics: MetricBucket[];
  incidents: Incident[];
  stats: DashboardStats;
  settings: DetectorSettings;
  simulator: SimulatorStatus;
  knowledge_base: KnowledgeBaseStatus;
}
