import { useEffect, useState } from "react";
import { Check, Sliders } from "lucide-react";
import type { DetectorSettings } from "../types";

interface SettingsTabProps {
  settings: DetectorSettings;
  onSave: (settings: DetectorSettings) => Promise<void>;
}

export function SettingsTab({ settings, onSave }: SettingsTabProps) {
  const [form, setForm] = useState<DetectorSettings>(settings);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    setForm(settings);
  }, [settings]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    await onSave(form);
    setSaved(true);
    setTimeout(() => setSaved(false), 1800);
  };

  return (
    <div className="mx-auto max-w-2xl rounded-2xl border border-slate-800 bg-slate-900/70 p-6">
      <div className="flex items-center gap-2">
        <Sliders className="h-4 w-4 text-indigo-400" />
        <h2 className="text-sm font-semibold text-white">
          Z-Score Anomaly Detector &amp; Deduplication Settings
        </h2>
      </div>
      <p className="mt-1 text-xs text-slate-400">
        Tune how aggressively the sliding-window Z-Score flags spikes and groups repeated alerts into SQLite.
      </p>

      <form onSubmit={handleSubmit} className="mt-5 space-y-4">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <label className="space-y-1.5">
            <span className="text-xs font-medium text-slate-300">Z-Score Threshold (σ)</span>
            <input
              type="number"
              step="0.1"
              min="1.0"
              max="8.0"
              value={form.z_threshold}
              onChange={(e) => setForm({ ...form, z_threshold: Number(e.target.value) })}
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
            />
            <span className="block text-[11px] text-slate-500">
              Standard value: 2.0–3.0. Lower values increase sensitivity.
            </span>
          </label>

          <label className="space-y-1.5">
            <span className="text-xs font-medium text-slate-300">Minimum Errors Per Bucket</span>
            <input
              type="number"
              min="1"
              max="50"
              value={form.min_errors_for_alert}
              onChange={(e) => setForm({ ...form, min_errors_for_alert: Number(e.target.value) })}
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
            />
            <span className="block text-[11px] text-slate-500">
              Prevents alert noise when a quiet server gets 1 isolated error.
            </span>
          </label>

          <label className="space-y-1.5">
            <span className="text-xs font-medium text-slate-300">Bucket Interval (seconds)</span>
            <input
              type="number"
              min="2"
              max="60"
              value={form.bucket_seconds}
              onChange={(e) => setForm({ ...form, bucket_seconds: Number(e.target.value) })}
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
            />
            <span className="block text-[11px] text-slate-500">
              Time window size for aggregating real-time log rates.
            </span>
          </label>

          <label className="space-y-1.5">
            <span className="text-xs font-medium text-slate-300">Rolling Baseline Window (buckets)</span>
            <input
              type="number"
              min="4"
              max="60"
              value={form.window_size}
              onChange={(e) => setForm({ ...form, window_size: Number(e.target.value) })}
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
            />
            <span className="block text-[11px] text-slate-500">
              Number of prior buckets used to compute baseline mean &amp; std dev.
            </span>
          </label>

          <label className="space-y-1.5 sm:col-span-2">
            <span className="text-xs font-medium text-slate-300">
              Incident Grouping Cooldown (seconds)
            </span>
            <input
              type="number"
              min="5"
              max="300"
              value={form.cooldown_seconds}
              onChange={(e) => setForm({ ...form, cooldown_seconds: Number(e.target.value) })}
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
            />
            <span className="block text-[11px] text-slate-500">
              Repeated errors with the same Regex template hash within this window increment the existing incident.
            </span>
          </label>
        </div>

        <div className="flex items-center gap-3 pt-2">
          <button
            type="submit"
            className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500"
          >
            {saved ? (
              <>
                <Check className="h-3.5 w-3.5" />
                Saved &amp; Applied
              </>
            ) : (
              "Apply Settings"
            )}
          </button>
        </div>
      </form>
    </div>
  );
}
