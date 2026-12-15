import { useEffect, useState } from "react";
import { BookOpen, Plus, Search, Sparkles } from "lucide-react";
import { api } from "../api";
import type { RunbookMatch } from "../types";
import { formatSimilarityPct } from "../utils";

interface KnowledgeBaseTabProps {
  onRunbookAdded: () => void;
}

export function KnowledgeBaseTab({ onRunbookAdded }: KnowledgeBaseTabProps) {
  const [runbooks, setRunbooks] = useState<RunbookMatch[]>([]);
  const [query, setQuery] = useState(
    "2026-12-14T15:40:00Z [ERROR] [db-service] ConnectionPoolTimeout waiting 5200ms for 10.0.4.22:5432"
  );
  const [normalizedQuery, setNormalizedQuery] = useState("");
  const [searchResults, setSearchResults] = useState<RunbookMatch[]>([]);
  const [searching, setSearching] = useState(false);

  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("Application");
  const [severity, setSeverity] = useState<"MEDIUM" | "HIGH" | "CRITICAL">("HIGH");
  const [pattern, setPattern] = useState("");
  const [rootCause, setRootCause] = useState("");
  const [fixStepsText, setFixStepsText] = useState("");
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadRunbooks = () => {
    api
      .listRunbooks()
      .then(setRunbooks)
      .catch(() => setErrorMsg("Failed to load indexed runbooks."));
  };

  useEffect(() => {
    loadRunbooks();
  }, []);

  const handleSemanticSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;
    setSearching(true);
    setErrorMsg(null);
    try {
      const res = await api.searchRunbooks(query, 5);
      setNormalizedQuery(res.normalized_query);
      setSearchResults(res.matches);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Semantic search failed.");
    } finally {
      setSearching(false);
    }
  };

  const handleCreateRunbook = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim() || !pattern.trim() || !rootCause.trim() || !fixStepsText.trim()) return;
    setSaving(true);
    setErrorMsg(null);
    try {
      await api.createRunbook({
        title: title.trim(),
        category: category.trim(),
        severity_hint: severity,
        error_pattern: pattern.trim(),
        root_cause: rootCause.trim(),
        fix_steps: fixStepsText
          .split("\n")
          .map((s) => s.trim())
          .filter(Boolean),
        prevention: "Added manually via Knowledge Base UI.",
      });
      setTitle("");
      setPattern("");
      setRootCause("");
      setFixStepsText("");
      loadRunbooks();
      onRunbookAdded();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to save runbook.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      {errorMsg && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-950/30 px-4 py-2.5 text-xs text-rose-200">
          {errorMsg}
        </div>
      )}
      {/* Semantic Cosine Similarity Lab */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-cyan-400" />
          <h2 className="text-sm font-semibold text-white">
            Regex Normalization + ChromaDB Cosine Similarity Lab
          </h2>
        </div>
        <p className="mt-1 text-xs text-slate-400">
          Test how any raw server error is normalized via Regex, embedded with Sentence-Transformers,
          and ranked in ChromaDB using Cosine Similarity.
        </p>

        <form onSubmit={handleSemanticSearch} className="mt-3 flex flex-col gap-2 sm:flex-row">
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Paste any raw error log line..."
            className="flex-1 rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white focus:border-indigo-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={searching}
            className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
          >
            <Search className="h-3.5 w-3.5" />
            {searching ? "Scoring..." : "Compute Cosine Match"}
          </button>
        </form>

        {normalizedQuery && (
          <div className="mt-3 rounded-xl border border-slate-800 bg-slate-950 p-3">
            <div className="text-[11px] text-slate-400">Regex-Normalized Query Vector Input:</div>
            <div className="mt-1 font-mono text-xs text-cyan-300">{normalizedQuery}</div>
          </div>
        )}

        {searchResults.length > 0 && (
          <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
            {searchResults.map((m) => {
              const pct = formatSimilarityPct(m.cosine_similarity);
              return (
                <div
                  key={m.id}
                  className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-white">{m.title}</span>
                    <span className="rounded-full bg-indigo-500/20 px-2 py-0.5 text-[11px] font-bold text-indigo-300">
                      {pct}%
                    </span>
                  </div>
                  <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                    <div
                      className="h-full bg-gradient-to-r from-indigo-500 to-cyan-400"
                      style={{ width: `${Math.max(5, pct)}%` }}
                    />
                  </div>
                  <p className="mt-2 text-[11px] text-slate-400">{m.root_cause}</p>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Add Runbook + Existing Runbooks */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <form
          onSubmit={handleCreateRunbook}
          className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/70 p-5"
        >
          <div className="flex items-center gap-2">
            <Plus className="h-4 w-4 text-emerald-400" />
            <h3 className="text-sm font-semibold text-white">Add Runbook to ChromaDB</h3>
          </div>

          <input
            type="text"
            required
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Runbook Title (e.g. RabbitMQ Channel Leak)"
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
          />

          <div className="grid grid-cols-2 gap-2">
            <input
              type="text"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              placeholder="Category"
              className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
            />
            <select
              value={severity}
              onChange={(e) => setSeverity(e.target.value as "MEDIUM" | "HIGH" | "CRITICAL")}
              className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
            >
              <option value="MEDIUM">MEDIUM</option>
              <option value="HIGH">HIGH</option>
              <option value="CRITICAL">CRITICAL</option>
            </select>
          </div>

          <textarea
            rows={2}
            required
            value={pattern}
            onChange={(e) => setPattern(e.target.value)}
            placeholder="Sample error pattern (auto-normalized via Regex)..."
            className="w-full rounded-xl border border-slate-700 bg-slate-950 p-2.5 font-mono text-xs text-white focus:border-indigo-500 focus:outline-none"
          />

          <textarea
            rows={2}
            required
            value={rootCause}
            onChange={(e) => setRootCause(e.target.value)}
            placeholder="Root cause explanation..."
            className="w-full rounded-xl border border-slate-700 bg-slate-950 p-2.5 text-xs text-white focus:border-indigo-500 focus:outline-none"
          />

          <textarea
            rows={3}
            required
            value={fixStepsText}
            onChange={(e) => setFixStepsText(e.target.value)}
            placeholder="Fix steps (one step per line)..."
            className="w-full rounded-xl border border-slate-700 bg-slate-950 p-2.5 text-xs text-white focus:border-indigo-500 focus:outline-none"
          />

          <button
            type="submit"
            disabled={saving}
            className="w-full rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
          >
            {saving ? "Embedding..." : "Embed & Store in ChromaDB"}
          </button>
        </form>

        <div className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/70 p-5 lg:col-span-2">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <BookOpen className="h-4 w-4 text-indigo-400" />
              <h3 className="text-sm font-semibold text-white">
                Indexed ChromaDB Runbooks ({runbooks.length})
              </h3>
            </div>
          </div>

          <div className="grid max-h-[520px] grid-cols-1 gap-3 overflow-y-auto pr-1 md:grid-cols-2">
            {runbooks.map((rb) => (
              <div
                key={rb.id}
                className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-white">{rb.title}</span>
                  <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300">
                    {rb.category}
                  </span>
                </div>
                <p className="mt-1.5 font-mono text-[10.5px] text-cyan-300/90 line-clamp-2">
                  {rb.error_pattern}
                </p>
                <p className="mt-2 text-[11px] text-slate-400">{rb.root_cause}</p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
