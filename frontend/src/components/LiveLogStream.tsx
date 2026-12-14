import { useEffect, useRef, useState } from "react";
import { Filter, Search, Terminal } from "lucide-react";
import type { ParsedLog } from "../types";

interface LiveLogStreamProps {
  logs: ParsedLog[];
}

const LEVEL_BADGE: Record<string, string> = {
  INFO: "bg-slate-800 text-slate-300 border-slate-700",
  WARN: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  ERROR: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  CRITICAL: "bg-red-600/25 text-red-200 border-red-500/50",
  DEBUG: "bg-slate-800 text-slate-400 border-slate-700",
};

export function LiveLogStream({ logs }: LiveLogStreamProps) {
  const [levelFilter, setLevelFilter] = useState<"ALL" | "ERROR+" | "WARN">("ALL");
  const [query, setQuery] = useState("");
  const [showNormalized, setShowNormalized] = useState(false);
  const [autoScroll, setAutoScroll] = useState(true);
  const scrollRef = useRef<HTMLDivElement | null>(null);

  const filtered = logs.filter((log) => {
    if (levelFilter === "ERROR+" && !["ERROR", "CRITICAL"].includes(log.level)) return false;
    if (levelFilter === "WARN" && log.level !== "WARN") return false;
    if (query.trim()) {
      const q = query.toLowerCase();
      return (
        log.service.toLowerCase().includes(q) ||
        log.message.toLowerCase().includes(q) ||
        log.normalized_template.toLowerCase().includes(q)
      );
    }
    return true;
  });

  useEffect(() => {
    if (autoScroll && scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [filtered.length, autoScroll]);

  return (
    <div className="flex h-[410px] flex-col rounded-2xl border border-slate-800/90 bg-slate-900/70">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 px-4 py-3">
        <div className="flex items-center gap-2">
          <Terminal className="h-4 w-4 text-emerald-400" />
          <h2 className="text-sm font-semibold text-white">Live Server Log Stream</h2>
          <span className="rounded-full bg-slate-800 px-2 py-0.5 text-[11px] text-slate-400">
            {filtered.length} lines
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Filter service or regex text..."
              className="w-44 rounded-lg border border-slate-700 bg-slate-950 py-1 pl-8 pr-2 text-xs text-slate-200 placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div className="flex items-center rounded-lg border border-slate-800 bg-slate-950 p-0.5 text-[11px]">
            {(["ALL", "WARN", "ERROR+"] as const).map((lvl) => (
              <button
                key={lvl}
                onClick={() => setLevelFilter(lvl)}
                className={`rounded-md px-2 py-0.5 font-medium transition ${
                  levelFilter === lvl
                    ? "bg-indigo-600 text-white"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                {lvl}
              </button>
            ))}
          </div>

          <button
            onClick={() => setShowNormalized((v) => !v)}
            title="Toggle Regex-normalized templates"
            className={`inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-[11px] font-medium transition ${
              showNormalized
                ? "border-cyan-500/50 bg-cyan-500/15 text-cyan-300"
                : "border-slate-800 bg-slate-950 text-slate-400 hover:text-slate-200"
            }`}
          >
            <Filter className="h-3 w-3" />
            Regex Mask
          </button>

          <button
            onClick={() => setAutoScroll((v) => !v)}
            className={`rounded-lg border px-2 py-1 text-[11px] font-medium transition ${
              autoScroll
                ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                : "border-slate-800 bg-slate-950 text-slate-400"
            }`}
          >
            {autoScroll ? "Auto-Scroll: ON" : "Auto-Scroll: OFF"}
          </button>
        </div>
      </div>

      <div
        ref={scrollRef}
        className="flex-1 space-y-1 overflow-y-auto bg-slate-950/70 p-3 font-mono text-[11.5px]"
      >
        {filtered.length === 0 ? (
          <div className="flex h-full items-center justify-center text-slate-500">
            No matching log events in buffer.
          </div>
        ) : (
          filtered.map((log, i) => (
            <div
              key={`${log.timestamp}-${i}`}
              className="flex items-start gap-2 rounded-lg px-2 py-1 hover:bg-slate-900/90"
            >
              <span className="shrink-0 text-slate-500">{log.timestamp.slice(11, 19)}</span>
              <span
                className={`shrink-0 rounded border px-1.5 py-0.2 text-[10px] font-semibold ${
                  LEVEL_BADGE[log.level] || LEVEL_BADGE.INFO
                }`}
              >
                {log.level}
              </span>
              <span className="shrink-0 text-cyan-400">[{log.service}]</span>
              <span className="break-all text-slate-200">
                {showNormalized ? log.normalized_template : log.message}
              </span>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
