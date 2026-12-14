import { useState } from "react";
import { Activity } from "lucide-react";
import type { DetectorSettings, MetricBucket } from "../types";

interface AnomalyChartProps {
  metrics: MetricBucket[];
  settings: DetectorSettings;
}

export function AnomalyChart({ metrics, settings }: AnomalyChartProps) {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);

  const width = 760;
  const height = 220;
  const padL = 38;
  const padR = 42;
  const padT = 18;
  const padB = 28;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const data = metrics.slice(-36);
  const maxErrors = Math.max(8, ...data.map((d) => d.error_logs), settings.min_errors_for_alert + 2);
  const maxZ = Math.max(settings.z_threshold + 1.5, ...data.map((d) => Math.max(0, d.z_score)), 5);

  const barStep = data.length > 0 ? plotW / data.length : plotW;
  const barW = Math.max(6, Math.min(18, barStep * 0.56));

  const xFor = (i: number) => padL + (i + 0.5) * barStep;
  const yErr = (val: number) => padT + plotH - (Math.min(val, maxErrors) / maxErrors) * plotH;
  const yZ = (z: number) => padT + plotH - (Math.max(0, Math.min(z, maxZ)) / maxZ) * plotH;

  const zLinePoints = data
    .map((d, i) => `${xFor(i).toFixed(1)},${yZ(d.z_score).toFixed(1)}`)
    .join(" ");

  const thresholdY = yZ(settings.z_threshold);
  const hovered = hoveredIdx !== null ? data[hoveredIdx] : null;

  return (
    <div className="rounded-2xl border border-slate-800/90 bg-slate-900/70 p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Activity className="h-4 w-4 text-cyan-400" />
          <h2 className="text-sm font-semibold text-white">
            Error Volume &amp; Real-Time Z-Score Spike Monitor
          </h2>
        </div>
        <div className="flex items-center gap-4 text-[11px] text-slate-400">
          <span className="flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-indigo-500/80" />
            Error Count
          </span>
          <span className="flex items-center gap-1.5">
            <span className="h-0.5 w-4 bg-cyan-400" />
            Z-Score (σ)
          </span>
          <span className="flex items-center gap-1.5">
            <span className="h-0.5 w-4 border-t border-dashed border-rose-400" />
            Threshold ({settings.z_threshold}σ)
          </span>
        </div>
      </div>

      {data.length === 0 ? (
        <div className="flex h-[220px] items-center justify-center rounded-xl border border-dashed border-slate-800 text-xs text-slate-500">
          Waiting for incoming log buckets...
        </div>
      ) : (
        <div className="relative">
          <svg
            viewBox={`0 0 ${width} ${height}`}
            className="h-[220px] w-full overflow-visible"
            onMouseLeave={() => setHoveredIdx(null)}
          >
            {/* Horizontal grid lines */}
            {[0, 0.25, 0.5, 0.75, 1].map((frac) => {
              const y = padT + plotH * (1 - frac);
              const errLabel = Math.round(maxErrors * frac);
              const zLabel = (maxZ * frac).toFixed(1);
              return (
                <g key={frac}>
                  <line
                    x1={padL}
                    x2={width - padR}
                    y1={y}
                    y2={y}
                    stroke="#1e293b"
                    strokeWidth={1}
                  />
                  <text
                    x={padL - 6}
                    y={y + 3}
                    textAnchor="end"
                    className="fill-slate-500 text-[10px]"
                  >
                    {errLabel}
                  </text>
                  <text
                    x={width - padR + 6}
                    y={y + 3}
                    textAnchor="start"
                    className="fill-cyan-500/80 text-[10px]"
                  >
                    {zLabel}σ
                  </text>
                </g>
              );
            })}

            {/* Z-score threshold dashed line */}
            <line
              x1={padL}
              x2={width - padR}
              y1={thresholdY}
              y2={thresholdY}
              stroke="#fb7185"
              strokeWidth={1.3}
              strokeDasharray="5 4"
            />

            {/* Error bars */}
            {data.map((bucket, idx) => {
              const cx = xFor(idx);
              const topY = yErr(bucket.error_logs);
              const barH = Math.max(2, padT + plotH - topY);
              const anomaly = Boolean(bucket.is_anomaly);
              return (
                <g key={bucket.bucket_ts}>
                  <rect
                    x={cx - barW / 2}
                    y={topY}
                    width={barW}
                    height={barH}
                    rx={3}
                    fill={anomaly ? "#f43f5e" : "#6366f1"}
                    fillOpacity={anomaly ? 0.9 : 0.65}
                  />
                  {/* Invisible hover hit area */}
                  <rect
                    x={cx - barStep / 2}
                    y={padT}
                    width={barStep}
                    height={plotH}
                    fill="transparent"
                    onMouseEnter={() => setHoveredIdx(idx)}
                  />
                </g>
              );
            })}

            {/* Z-Score polyline */}
            {data.length > 1 && (
              <polyline
                fill="none"
                stroke="#22d3ee"
                strokeWidth={2}
                strokeLinejoin="round"
                points={zLinePoints}
              />
            )}

            {/* Anomaly highlight dots */}
            {data.map((bucket, idx) => {
              const cx = xFor(idx);
              const cy = yZ(bucket.z_score);
              const anomaly = Boolean(bucket.is_anomaly);
              if (!anomaly && hoveredIdx !== idx) return null;
              return (
                <circle
                  key={`dot-${bucket.bucket_ts}`}
                  cx={cx}
                  cy={cy}
                  r={anomaly ? 4.5 : 3.5}
                  fill={anomaly ? "#fb7185" : "#22d3ee"}
                  stroke="#020617"
                  strokeWidth={1.5}
                />
              );
            })}

            {/* X-axis sparse timestamps */}
            {data.map((bucket, idx) => {
              if (idx % Math.max(1, Math.floor(data.length / 6)) !== 0 && idx !== data.length - 1) {
                return null;
              }
              const timeLabel = bucket.bucket_ts.slice(11, 19);
              return (
                <text
                  key={`ts-${bucket.bucket_ts}`}
                  x={xFor(idx)}
                  y={height - 6}
                  textAnchor="middle"
                  className="fill-slate-500 text-[10px]"
                >
                  {timeLabel}
                </text>
              );
            })}
          </svg>

          {hovered && (
            <div className="pointer-events-none absolute right-12 top-2 rounded-xl border border-slate-700 bg-slate-950/95 px-3 py-2 text-[11px] shadow-xl">
              <div className="font-mono text-slate-300">{hovered.bucket_ts.slice(11, 19)} UTC</div>
              <div className="mt-1 flex gap-3">
                <span className="text-indigo-300">Errors: {hovered.error_logs}</span>
                <span className="text-slate-400">Total: {hovered.total_logs}</span>
                <span className="text-cyan-300">Z: {hovered.z_score.toFixed(2)}σ</span>
              </div>
              {Boolean(hovered.is_anomaly) && (
                <div className="mt-0.5 font-semibold text-rose-400">Anomaly Spike Detected</div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
