import { Pause, Play, Zap } from "lucide-react";
import type { SimulatorStatus } from "../types";

interface SimulatorControlsProps {
  simulator: SimulatorStatus;
  onToggleRunning: () => void;
  onScenarioChange: (scenario: string) => void;
  onRateChange: (rate: number) => void;
  onBurst: (scenario: string) => void;
}

const BURST_PRESETS = [
  { id: "db_pool_spike", label: "DB Pool Spike", color: "hover:border-rose-500/60 hover:text-rose-300" },
  { id: "oom_crash", label: "OOM Crash", color: "hover:border-amber-500/60 hover:text-amber-300" },
  { id: "nginx_502", label: "Nginx 502 Storm", color: "hover:border-cyan-500/60 hover:text-cyan-300" },
  { id: "auth_bruteforce", label: "Auth Attack", color: "hover:border-purple-500/60 hover:text-purple-300" },
  { id: "disk_full", label: "Disk Full", color: "hover:border-orange-500/60 hover:text-orange-300" },
];

export function SimulatorControls({
  simulator,
  onToggleRunning,
  onScenarioChange,
  onRateChange,
  onBurst,
}: SimulatorControlsProps) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-800/90 bg-slate-900/60 px-4 py-3">
      <div className="flex flex-wrap items-center gap-3">
        <button
          onClick={onToggleRunning}
          className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold transition ${
            simulator.simulator_running
              ? "bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/40 hover:bg-emerald-500/25"
              : "bg-slate-800 text-slate-300 ring-1 ring-slate-700 hover:bg-slate-700"
          }`}
        >
          {simulator.simulator_running ? (
            <>
              <Pause className="h-3.5 w-3.5" />
              Pause Log Stream
            </>
          ) : (
            <>
              <Play className="h-3.5 w-3.5" />
              Resume Log Stream
            </>
          )}
        </button>

        <div className="flex items-center gap-2">
          <span className="text-xs text-slate-400">Stream Mode:</span>
          <select
            value={simulator.scenario}
            onChange={(e) => onScenarioChange(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-slate-200 focus:border-indigo-500 focus:outline-none"
          >
            {Object.entries(simulator.available_scenarios || {}).map(([key, desc]) => (
              <option key={key} value={key}>
                {desc}
              </option>
            ))}
          </select>
        </div>

        <div className="flex items-center gap-2">
          <span className="text-xs text-slate-400">Rate:</span>
          <input
            type="range"
            min={1}
            max={10}
            step={1}
            value={simulator.rate_per_sec}
            onChange={(e) => onRateChange(Number(e.target.value))}
            className="h-1.5 w-20 cursor-pointer accent-indigo-500"
          />
          <span className="w-10 text-xs font-mono text-slate-300">{simulator.rate_per_sec}/s</span>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-1.5">
        <span className="mr-1 inline-flex items-center gap-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
          <Zap className="h-3.5 w-3.5 text-amber-400" />
          One-Click Spike Test:
        </span>
        {BURST_PRESETS.map((preset) => (
          <button
            key={preset.id}
            onClick={() => onBurst(preset.id)}
            className={`rounded-lg border border-slate-700/90 bg-slate-950/90 px-2.5 py-1 text-[11px] font-medium text-slate-300 transition ${preset.color}`}
          >
            + {preset.label}
          </button>
        ))}
      </div>
    </div>
  );
}
