import { useState } from "react";
import { AlertOctagon, CheckCircle2, ChevronRight, Clock, Sparkles } from "lucide-react";
import type { Incident } from "../types";
import { formatSimilarityPct } from "../utils";

interface IncidentQueueProps {
  incidents: Incident[];
  selectedId: number | null;
  onSelect: (incident: Incident) => void;
}

const STATUS_STYLE: Record<string, string> = {
  OPEN: "bg-rose-500/15 text-rose-300 border-rose-500/40",
  INVESTIGATING: "bg-amber-500/15 text-amber-300 border-amber-500/40",
  RESOLVED: "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
};

export function IncidentQueue({ incidents, selectedId, onSelect }: IncidentQueueProps) {
  const [statusFilter, setStatusFilter] = useState<"ALL" | "OPEN" | "INVESTIGATING" | "RESOLVED">(
    "ALL"
  );

  const visible = incidents.filter((inc) =>
    statusFilter === "ALL" ? true : inc.status === statusFilter
  );

  return (
    <div className="flex h-[682px] flex-col rounded-2xl border border-slate-800/90 bg-slate-900/70">
      <div className="border-b border-slate-800 px-4 py-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <AlertOctagon className="h-4 w-4 text-rose-400" />
            <h2 className="text-sm font-semibold text-white">SQLite Incident Feed</h2>
          </div>
          <span className="rounded-full bg-slate-800 px-2 py-0.5 text-[11px] text-slate-400">
            {visible.length}
          </span>
        </div>

        <div className="mt-2.5 flex gap-1">
          {(["ALL", "OPEN", "INVESTIGATING", "RESOLVED"] as const).map((tab) => (
            <button
              key={tab}
              onClick={() => setStatusFilter(tab)}
              className={`rounded-lg px-2.5 py-1 text-[11px] font-medium transition ${
                statusFilter === tab
                  ? "bg-indigo-600 text-white"
                  : "bg-slate-950/70 text-slate-400 hover:text-slate-200"
              }`}
            >
              {tab}
            </button>
          ))}
        </div>
      </div>

      <div className="flex-1 space-y-2.5 overflow-y-auto p-3">
        {visible.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center gap-2 text-center text-xs text-slate-500">
            <CheckCircle2 className="h-8 w-8 text-emerald-500/50" />
            <p>No incidents in this view.</p>
            <p className="max-w-[230px] text-[11px] text-slate-600">
              Use the One-Click Spike Test bar above to trigger a Z-Score anomaly and inspect AI fixes.
            </p>
          </div>
        ) : (
          visible.map((inc) => {
            const topMatch = inc.suggested_fixes?.[0];
            const simPct = formatSimilarityPct(inc.top_similarity);
            const isSelected = selectedId === inc.id;
            return (
              <button
                key={inc.id}
                onClick={() => onSelect(inc)}
                className={`w-full rounded-xl border p-3 text-left transition ${
                  isSelected
                    ? "border-indigo-500 bg-indigo-950/30 shadow-md shadow-indigo-500/10"
                    : "border-slate-800 bg-slate-950/70 hover:border-slate-700 hover:bg-slate-900/90"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-bold text-white">#{inc.id}</span>
                    <span className="rounded bg-cyan-500/15 px-1.5 py-0.5 font-mono text-[11px] text-cyan-300">
                      {inc.service}
                    </span>
                  </div>
                  <span
                    className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${
                      STATUS_STYLE[inc.status] || STATUS_STYLE.OPEN
                    }`}
                  >
                    {inc.status}
                  </span>
                </div>

                <p className="mt-2 line-clamp-2 font-mono text-[11px] text-slate-300">
                  {inc.normalized_template}
                </p>

                <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-[11px]">
                  <div className="flex items-center gap-2 text-slate-400">
                    <span className="font-semibold text-rose-400">Z: {inc.z_score.toFixed(2)}σ</span>
                    <span>·</span>
                    <span>{inc.error_count} errs</span>
                    <span>·</span>
                    <span className="inline-flex items-center gap-0.5">
                      <Clock className="h-3 w-3" />
                      {inc.occurrence_count}x
                    </span>
                  </div>

                  {topMatch && (
                    <span className="inline-flex items-center gap-1 rounded-md bg-indigo-500/15 px-1.5 py-0.5 text-[10px] font-medium text-indigo-300">
                      <Sparkles className="h-3 w-3" />
                      {simPct}% match
                    </span>
                  )}
                </div>

                {topMatch && (
                  <div className="mt-1.5 flex items-center justify-between text-[11px] text-slate-400">
                    <span className="truncate">AI Fix: {topMatch.title}</span>
                    <ChevronRight className="h-3.5 w-3.5 shrink-0 text-slate-500" />
                  </div>
                )}
              </button>
            );
          })
        )}
      </div>
    </div>
  );
}
