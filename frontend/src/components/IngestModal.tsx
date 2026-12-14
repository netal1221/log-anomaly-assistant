import { useState } from "react";
import { Upload, X } from "lucide-react";

interface IngestModalProps {
  open: boolean;
  onClose: () => void;
  onIngest: (lines: string[]) => Promise<void>;
}

const SAMPLE_LOG_BLOCK = `2026-12-14T15:45:01Z [ERROR] [db-service] ConnectionPoolTimeout: Timed out waiting 5100ms for connection from 10.0.4.22:5432 req_id=a1b2c3d4-1111-2222-3333-444455556666
2026-12-14T15:45:02Z [ERROR] [db-service] ConnectionPoolTimeout: Timed out waiting 5400ms for connection from 10.0.4.23:5432 req_id=b2c3d4e5-1111-2222-3333-444455556667
2026-12-14T15:45:03Z [ERROR] [db-service] ConnectionPoolTimeout: Timed out waiting 6200ms for connection from 10.0.4.24:5432 req_id=c3d4e5f6-1111-2222-3333-444455556668
2026-12-14T15:45:04Z [ERROR] [db-service] ConnectionPoolTimeout: Timed out waiting 5900ms for connection from 10.0.4.25:5432 req_id=d4e5f6a7-1111-2222-3333-444455556669`;

export function IngestModal({ open, onClose, onIngest }: IngestModalProps) {
  const [text, setText] = useState(SAMPLE_LOG_BLOCK);
  const [submitting, setSubmitting] = useState(false);

  if (!open) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const lines = text
      .split("\n")
      .map((l) => l.trim())
      .filter(Boolean);
    if (lines.length === 0) return;
    setSubmitting(true);
    try {
      await onIngest(lines);
      onClose();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-xs">
      <div className="w-full max-w-2xl rounded-2xl border border-slate-800 bg-slate-950 p-5 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 pb-3">
          <div className="flex items-center gap-2">
            <Upload className="h-4 w-4 text-cyan-400" />
            <h3 className="text-sm font-semibold text-white">Ingest Custom Server Logs</h3>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-900 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-3">
          <p className="text-xs text-slate-400">
            Paste structured or raw server log lines below. The pipeline will parse them via Regex,
            evaluate Z-Score spike thresholds, save triggered incidents to SQLite, and retrieve ChromaDB fixes.
          </p>

          <textarea
            rows={8}
            value={text}
            onChange={(e) => setText(e.target.value)}
            className="w-full rounded-xl border border-slate-700 bg-slate-900 p-3 font-mono text-xs text-slate-200 focus:border-indigo-500 focus:outline-none"
          />

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl border border-slate-800 px-4 py-2 text-xs font-medium text-slate-300 hover:bg-slate-900"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
            >
              {submitting ? "Ingesting..." : "Run Pipeline on Logs"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
