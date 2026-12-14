import { Activity, BookOpen, Cpu, RotateCcw, Settings, Upload, Wifi, WifiOff } from "lucide-react";
import type { KnowledgeBaseStatus } from "../types";

export type ActiveTab = "monitor" | "knowledge" | "settings";

interface HeaderBarProps {
  wsConnected: boolean;
  activeTab: ActiveTab;
  onTabChange: (tab: ActiveTab) => void;
  kb: KnowledgeBaseStatus | null;
  onOpenIngest: () => void;
  onResetDemo: () => void;
}

export function HeaderBar({
  wsConnected,
  activeTab,
  onTabChange,
  kb,
  onOpenIngest,
  onResetDemo,
}: HeaderBarProps) {
  const modelReady = kb?.model_status === "ready";

  return (
    <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-slate-950/90 backdrop-blur-md">
      <div className="mx-auto flex max-w-[1600px] flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-cyan-500 shadow-lg shadow-indigo-500/20">
            <Activity className="h-5 w-5 text-white" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-base font-bold tracking-tight text-white sm:text-lg">
                LogPulse AI
              </h1>
              <span
                className={`inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                  wsConnected
                    ? "bg-emerald-500/15 text-emerald-400 ring-1 ring-emerald-500/30"
                    : "bg-amber-500/15 text-amber-400 ring-1 ring-amber-500/30"
                }`}
              >
                {wsConnected ? <Wifi className="h-3 w-3" /> : <WifiOff className="h-3 w-3" />}
                {wsConnected ? "LIVE STREAM" : "CONNECTING"}
              </span>
            </div>
            <p className="text-xs text-slate-400">
              Real-Time Z-Score Anomaly Detection &amp; ChromaDB AI Assistant
            </p>
          </div>
        </div>

        <nav className="flex items-center gap-1 rounded-xl border border-slate-800 bg-slate-900/70 p-1">
          <button
            onClick={() => onTabChange("monitor")}
            className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
              activeTab === "monitor"
                ? "bg-indigo-600 text-white shadow-sm"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <Activity className="h-3.5 w-3.5" />
            Live Monitor
          </button>
          <button
            onClick={() => onTabChange("knowledge")}
            className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
              activeTab === "knowledge"
                ? "bg-indigo-600 text-white shadow-sm"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <BookOpen className="h-3.5 w-3.5" />
            Knowledge Base &amp; Cosine Lab
          </button>
          <button
            onClick={() => onTabChange("settings")}
            className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
              activeTab === "settings"
                ? "bg-indigo-600 text-white shadow-sm"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <Settings className="h-3.5 w-3.5" />
            Detector Tuning
          </button>
        </nav>

        <div className="flex items-center gap-2">
          <div className="hidden items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900/70 px-2.5 py-1.5 text-[11px] text-slate-300 xl:flex">
            <Cpu className={`h-3.5 w-3.5 ${modelReady ? "text-cyan-400" : "text-amber-400"}`} />
            <span>
              {kb?.embedding_model || "all-MiniLM-L6-v2"} ·{" "}
              <strong className="text-white">{kb?.runbook_count ?? 0}</strong> runbooks
            </span>
          </div>

          <button
            onClick={onOpenIngest}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-indigo-500/60 hover:bg-slate-800"
          >
            <Upload className="h-3.5 w-3.5 text-cyan-400" />
            Ingest Logs
          </button>

          <button
            onClick={onResetDemo}
            title="Clear incidents & metrics"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900/80 px-2.5 py-1.5 text-xs font-medium text-slate-400 transition hover:border-rose-500/40 hover:text-rose-300"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Reset
          </button>
        </div>
      </div>
    </header>
  );
}
