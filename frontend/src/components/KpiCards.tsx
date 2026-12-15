import { AlertTriangle, Flame, Gauge, Sparkles } from "lucide-react";
import type { DashboardStats, DetectorSettings, MetricBucket } from "../types";
import { formatSimilarityPct } from "../utils";

interface KpiCardsProps {
  latestMetric: MetricBucket | null;
  settings: DetectorSettings;
  stats: DashboardStats;
}

export function KpiCards({ latestMetric, settings, stats }: KpiCardsProps) {
  const zScore = latestMetric?.z_score ?? 0;
  const errors = latestMetric?.error_logs ?? 0;
  const total = latestMetric?.total_logs ?? 0;
  const errorPct = total > 0 ? Math.round((errors / total) * 100) : 0;
  const isSpiking = zScore >= settings.z_threshold && errors >= settings.min_errors_for_alert;

  const avgSimPct = formatSimilarityPct(stats.avg_similarity);

  return (
    <section className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <div className="rounded-2xl border border-slate-800/90 bg-slate-900/70 p-4 shadow-sm">
        <div className="flex items-center justify-between">
          <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
            Current Window ({settings.bucket_seconds}s)
          </span>
          <Flame className={`h-4 w-4 ${errors > 0 ? "text-rose-400" : "text-slate-500"}`} />
        </div>
        <div className="mt-2 flex items-baseline gap-2">
          <span className="text-2xl font-bold text-white">{errors}</span>
          <span className="text-xs text-slate-400">
            errors / {total} logs ({errorPct}%)
          </span>
        </div>
        <p className="mt-1 text-[11px] text-slate-500">
          Baseline mean: {(latestMetric?.baseline_mean ?? 0).toFixed(2)} errors/window
        </p>
      </div>

      <div
        className={`rounded-2xl border p-4 shadow-sm transition ${
          isSpiking
            ? "border-rose-500/60 bg-rose-950/25 shadow-rose-500/10"
            : "border-slate-800/90 bg-slate-900/70"
        }`}
      >
        <div className="flex items-center justify-between">
          <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
            Live Z-Score
          </span>
          <Gauge className={`h-4 w-4 ${isSpiking ? "text-rose-400" : "text-cyan-400"}`} />
        </div>
        <div className="mt-2 flex items-baseline gap-2">
          <span className={`text-2xl font-bold ${isSpiking ? "text-rose-400" : "text-white"}`}>
            {zScore.toFixed(2)}σ
          </span>
          <span className="text-xs text-slate-400">threshold {settings.z_threshold.toFixed(1)}σ</span>
        </div>
        <p className="mt-1 text-[11px] text-slate-400">
          {isSpiking
            ? "Anomaly threshold exceeded — SQLite alert active"
            : `Triggers when Z ≥ ${settings.z_threshold} & errors ≥ ${settings.min_errors_for_alert}`}
        </p>
      </div>

      <div className="rounded-2xl border border-slate-800/90 bg-slate-900/70 p-4 shadow-sm">
        <div className="flex items-center justify-between">
          <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
            Active SQLite Incidents
          </span>
          <AlertTriangle
            className={`h-4 w-4 ${
              (stats.open_incidents || 0) > 0 ? "text-amber-400" : "text-emerald-400"
            }`}
          />
        </div>
        <div className="mt-2 flex items-baseline gap-2">
          <span className="text-2xl font-bold text-white">
            {(stats.open_incidents || 0) + (stats.investigating_incidents || 0)}
          </span>
          <span className="text-xs text-slate-400">
            open · {stats.resolved_incidents || 0} resolved
          </span>
        </div>
        <p className="mt-1 text-[11px] text-slate-500">
          Peak recorded Z-Score: {(stats.peak_z_score || 0).toFixed(2)}σ
        </p>
      </div>

      <div className="rounded-2xl border border-slate-800/90 bg-slate-900/70 p-4 shadow-sm">
        <div className="flex items-center justify-between">
          <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
            AI Runbook Match (Cosine)
          </span>
          <Sparkles className="h-4 w-4 text-indigo-400" />
        </div>
        <div className="mt-2 flex items-baseline gap-2">
          <span className="text-2xl font-bold text-indigo-300">{avgSimPct}%</span>
          <span className="text-xs text-slate-400">avg similarity</span>
        </div>
        <p className="mt-1 text-[11px] text-slate-500">
          Sentence-Transformers + ChromaDB vector match
        </p>
      </div>
    </section>
  );
}
