import { useEffect, useState } from "react";
import {
  Bot,
  Check,
  Copy,
  Send,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
  X,
} from "lucide-react";
import { api } from "../api";
import type { ChatMessage, Incident } from "../types";
import { formatSimilarityPct } from "../utils";

interface IncidentAssistantDrawerProps {
  incident: Incident | null;
  onClose: () => void;
  onIncidentUpdated: (updated: Incident) => void;
}

const QUICK_QUESTIONS = [
  "Why did this happen?",
  "Give me the fix commands",
  "How do we prevent this?",
];

export function IncidentAssistantDrawer({
  incident,
  onClose,
  onIncidentUpdated,
}: IncidentAssistantDrawerProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [question, setQuestion] = useState("");
  const [sending, setSending] = useState(false);
  const [notes, setNotes] = useState("");
  const [saveAsRunbook, setSaveAsRunbook] = useState(false);
  const [runbookTitle, setRunbookTitle] = useState("");
  const [copiedIdx, setCopiedIdx] = useState<string | null>(null);
  const [savingStatus, setSavingStatus] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!incident) return;
    setNotes(incident.resolution_notes || "");
    setRunbookTitle(`Resolved: ${incident.service} Anomaly`);
    setSaveAsRunbook(false);
    setErrorMsg(null);
    api
      .getChatMessages(incident.id)
      .then(setMessages)
      .catch(() => setMessages([]));
  }, [incident?.id]);

  if (!incident) return null;

  const handleCopy = (key: string, text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedIdx(key);
    setTimeout(() => setCopiedIdx(null), 1400);
  };

  const handleAsk = async (qText?: string) => {
    const q = (qText ?? question).trim();
    if (!q || sending) return;
    setSending(true);
    setErrorMsg(null);
    if (!qText) setQuestion("");
    try {
      const res = await api.sendChatMessage(incident.id, q);
      setMessages((prev) => [...prev, res.user_message, res.assistant_message]);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to reach AI Assistant.");
    } finally {
      setSending(false);
    }
  };

  const handleStatusChange = async (
    newStatus: "OPEN" | "INVESTIGATING" | "RESOLVED",
    helpful?: number
  ) => {
    setSavingStatus(true);
    setErrorMsg(null);
    try {
      const updated = await api.updateIncident(incident.id, {
        status: newStatus,
        resolution_notes: notes,
        feedback_helpful: helpful ?? incident.feedback_helpful,
        save_as_runbook: newStatus === "RESOLVED" ? saveAsRunbook : false,
        runbook_title: runbookTitle,
      });
      onIncidentUpdated(updated);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to update incident status.");
    } finally {
      setSavingStatus(false);
    }
  };

  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-black/60 backdrop-blur-xs">
      <div className="flex h-full w-full max-w-2xl flex-col border-l border-slate-800 bg-slate-950 shadow-2xl">
        {/* Drawer Header */}
        <div className="flex items-start justify-between gap-3 border-b border-slate-800 px-5 py-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-sm font-bold text-white">
                Incident #{incident.id}
              </span>
              <span className="rounded bg-cyan-500/15 px-2 py-0.5 font-mono text-xs text-cyan-300">
                {incident.service}
              </span>
              <span className="rounded bg-rose-500/15 px-2 py-0.5 text-xs font-semibold text-rose-300">
                Z-Score {incident.z_score.toFixed(2)}σ
              </span>
              <span className="rounded bg-slate-800 px-2 py-0.5 text-xs text-slate-300">
                {incident.status}
              </span>
            </div>
            <p className="mt-1 text-xs text-slate-400">
              {incident.error_count} errors detected vs baseline {incident.baseline_mean.toFixed(2)}/window ·{" "}
              {incident.occurrence_count} grouped occurrences
            </p>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg border border-slate-800 p-1.5 text-slate-400 hover:bg-slate-900 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Scrollable Content */}
        <div className="flex-1 space-y-5 overflow-y-auto p-5">
          {errorMsg && (
            <div className="rounded-xl border border-rose-500/40 bg-rose-950/30 px-3.5 py-2 text-xs text-rose-200">
              {errorMsg}
            </div>
          )}
          {/* Regex & Raw Log */}
          <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-900/60 p-3.5">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              Regex Normalization &amp; Telemetry
            </div>
            <div>
              <div className="text-[11px] text-slate-500">Normalized Template (embedded into ChromaDB):</div>
              <div className="mt-1 rounded-lg bg-slate-950 p-2 font-mono text-xs text-cyan-300">
                {incident.normalized_template}
              </div>
            </div>
            <div>
              <div className="text-[11px] text-slate-500">Raw Sample:</div>
              <div className="mt-1 break-all rounded-lg bg-slate-950 p-2 font-mono text-[11px] text-slate-300">
                {incident.raw_sample}
              </div>
            </div>
            {(incident.entities?.ips?.length || incident.entities?.paths?.length) ? (
              <div className="flex flex-wrap gap-2 pt-1 text-[11px]">
                {incident.entities?.ips?.map((ip) => (
                  <span key={ip} className="rounded bg-indigo-500/15 px-2 py-0.5 font-mono text-indigo-300">
                    IP: {ip}
                  </span>
                ))}
                {incident.entities?.paths?.map((p) => (
                  <span key={p} className="rounded bg-amber-500/15 px-2 py-0.5 font-mono text-amber-300">
                    Path: {p}
                  </span>
                ))}
              </div>
            ) : null}
          </div>

          {/* ChromaDB Cosine Runbook Matches */}
          <div className="space-y-3">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-indigo-300">
              <Sparkles className="h-4 w-4" />
              ChromaDB Semantic Fix Suggestions (Cosine Similarity)
            </div>

            {incident.suggested_fixes.length === 0 ? (
              <div className="rounded-xl border border-dashed border-slate-800 p-4 text-xs text-slate-500">
                No runbooks matched yet.
              </div>
            ) : (
              incident.suggested_fixes.map((rb, idx) => {
                const simPct = formatSimilarityPct(rb.cosine_similarity);
                return (
                  <div
                    key={rb.id}
                    className={`rounded-xl border p-3.5 ${
                      idx === 0
                        ? "border-indigo-500/40 bg-indigo-950/20"
                        : "border-slate-800 bg-slate-900/40"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div>
                        <span className="text-xs font-semibold text-white">{rb.title}</span>
                        <span className="ml-2 rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300">
                          {rb.category}
                        </span>
                      </div>
                      <span className="rounded-full bg-indigo-500/20 px-2 py-0.5 text-[11px] font-bold text-indigo-300">
                        {simPct}% cosine
                      </span>
                    </div>

                    <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-cyan-400"
                        style={{ width: `${Math.max(8, simPct)}%` }}
                      />
                    </div>

                    <p className="mt-2.5 text-xs text-slate-300">
                      <strong className="text-slate-200">Root Cause:</strong> {rb.root_cause}
                    </p>

                    <div className="mt-2.5 space-y-1.5">
                      {rb.fix_steps.map((step, sIdx) => {
                        const key = `${rb.id}-${sIdx}`;
                        return (
                          <div
                            key={key}
                            className="flex items-start justify-between gap-2 rounded-lg bg-slate-950/90 px-2.5 py-2 text-xs text-slate-200"
                          >
                            <span>
                              <strong className="mr-1.5 text-cyan-400">{sIdx + 1}.</strong>
                              {step}
                            </span>
                            <button
                              onClick={() => handleCopy(key, step)}
                              title="Copy step"
                              className="shrink-0 rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
                            >
                              {copiedIdx === key ? (
                                <Check className="h-3.5 w-3.5 text-emerald-400" />
                              ) : (
                                <Copy className="h-3.5 w-3.5" />
                              )}
                            </button>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                );
              })
            )}
          </div>

          {/* Interactive AI Troubleshooting Chat */}
          <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/50 p-3.5">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-cyan-300">
                <Bot className="h-4 w-4" />
                AI Incident Assistant
              </div>
              <div className="flex flex-wrap gap-1">
                {QUICK_QUESTIONS.map((q) => (
                  <button
                    key={q}
                    onClick={() => handleAsk(q)}
                    className="rounded-md border border-slate-700 bg-slate-950 px-2 py-0.5 text-[10px] text-slate-300 hover:border-cyan-500/50 hover:text-cyan-300"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>

            {messages.length > 0 && (
              <div className="max-h-60 space-y-2 overflow-y-auto rounded-lg bg-slate-950/80 p-3">
                {messages.map((m) => (
                  <div
                    key={m.id}
                    className={`rounded-xl px-3 py-2 text-xs whitespace-pre-wrap ${
                      m.role === "user"
                        ? "ml-8 bg-indigo-600/25 text-indigo-100 border border-indigo-500/30"
                        : "mr-4 bg-slate-900 text-slate-200 border border-slate-800"
                    }`}
                  >
                    <div className="mb-1 text-[10px] font-semibold uppercase text-slate-400">
                      {m.role === "user" ? "Engineer" : "LogPulse AI Assistant"}
                    </div>
                    {m.content}
                  </div>
                ))}
              </div>
            )}

            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleAsk();
              }}
              className="flex gap-2"
            >
              <input
                type="text"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Ask AI about root cause, commands, or prevention..."
                className="flex-1 rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none"
              />
              <button
                type="submit"
                disabled={sending || !question.trim()}
                className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-50"
              >
                <Send className="h-3.5 w-3.5" />
                {sending ? "..." : "Ask"}
              </button>
            </form>
          </div>

          {/* Resolution & Feedback Loop */}
          <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/50 p-3.5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                Resolution &amp; Feedback Loop
              </span>
              <div className="flex items-center gap-1.5 text-xs">
                <span className="text-[11px] text-slate-400">Fix helpful?</span>
                <button
                  onClick={() => handleStatusChange(incident.status, 1)}
                  className={`rounded-lg border p-1 ${
                    incident.feedback_helpful === 1
                      ? "border-emerald-500 bg-emerald-500/20 text-emerald-300"
                      : "border-slate-700 text-slate-400 hover:text-emerald-300"
                  }`}
                >
                  <ThumbsUp className="h-3.5 w-3.5" />
                </button>
                <button
                  onClick={() => handleStatusChange(incident.status, 0)}
                  className={`rounded-lg border p-1 ${
                    incident.feedback_helpful === 0
                      ? "border-rose-500 bg-rose-500/20 text-rose-300"
                      : "border-slate-700 text-slate-400 hover:text-rose-300"
                  }`}
                >
                  <ThumbsDown className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>

            <textarea
              rows={2}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Document what fixed this incident (one step per line)..."
              className="w-full rounded-xl border border-slate-700 bg-slate-950 p-2.5 text-xs text-slate-200 placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none"
            />

            <label className="flex items-center gap-2 text-xs text-slate-300">
              <input
                type="checkbox"
                checked={saveAsRunbook}
                onChange={(e) => setSaveAsRunbook(e.target.checked)}
                className="rounded border-slate-700 bg-slate-950 accent-indigo-500"
              />
              Save resolution notes as a new ChromaDB Runbook when marking Resolved
            </label>

            {saveAsRunbook && (
              <input
                type="text"
                value={runbookTitle}
                onChange={(e) => setRunbookTitle(e.target.value)}
                placeholder="New runbook title..."
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white focus:border-indigo-500 focus:outline-none"
              />
            )}

            <div className="flex flex-wrap gap-2 pt-1">
              <button
                disabled={savingStatus}
                onClick={() => handleStatusChange("INVESTIGATING")}
                className="rounded-xl border border-amber-500/40 bg-amber-500/15 px-3 py-1.5 text-xs font-semibold text-amber-300 hover:bg-amber-500/25 disabled:opacity-50"
              >
                Mark Investigating
              </button>
              <button
                disabled={savingStatus}
                onClick={() => handleStatusChange("RESOLVED")}
                className="rounded-xl border border-emerald-500/40 bg-emerald-500/20 px-3 py-1.5 text-xs font-semibold text-emerald-300 hover:bg-emerald-500/30 disabled:opacity-50"
              >
                Mark Resolved
              </button>
              {incident.status === "RESOLVED" && (
                <button
                  disabled={savingStatus}
                  onClick={() => handleStatusChange("OPEN")}
                  className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-slate-800"
                >
                  Reopen
                </button>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
