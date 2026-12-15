# LogPulse AI — Automated Server Log Anomaly Detection & AI Assistant

LogPulse AI is a full-stack observability and AIOps troubleshooting platform. It ingests and tails server logs in real time, normalizes variable log tokens via Regex, detects statistical error-rate spikes using a sliding-window Z-Score detector, persists incidents, metrics, and incident chat history in **Turso libSQL on the Vercel production deployment** (with local SQLite for development), and recommends root causes and remediation steps using **TF-IDF + Cosine Similarity** by default. An optional local heavy-ML mode uses **Sentence-Transformers + ChromaDB**.

---

## Key Capabilities

- **Real-Time Log Ingestion & Streaming:** Continuously tails `app.log`, accepts custom log batches via REST (`POST /api/logs/ingest`), and streams parsed events, rolling metrics, and incident alerts over WebSockets (`/ws/stream`).
- **Regex Parsing & Template Normalization:** Extracts timestamps, severity levels, service names, IP endpoints, UUIDs, and filesystem paths while masking dynamic tokens (`<IP>`, `<UUID>`, `<NUM>`, `<HEX>`, `<PATH>`) before embedding.
- **Sliding-Window Z-Score Anomaly Detection:** Computes rolling baseline mean and standard deviation over configurable time buckets with a zero-variance floor (`max(std, 0.5)`), minimum error threshold, and template-hash cooldown grouping to prevent alert storms.
- **Semantic / Similarity Runbook Retrieval (RAG):** Indexes operational runbooks using the lightweight, zero-dependency **TF-IDF + Cosine Similarity** retriever (`tfidf-cosine-v1`) in production and by default locally. Optional local heavy-ML mode uses **Sentence-Transformers (`all-MiniLM-L6-v2`) + ChromaDB** via `ENABLE_HEAVY_ML=true`.
- **Interactive AI Incident Assistant:** Answers follow-up questions per incident using the configured runbook retriever (TF-IDF cosine in production; optional ChromaDB locally), Regex-extracted entities, and Z-Score telemetry. Optional OpenAI response synthesis is available when `OPENAI_API_KEY` is configured.
- **Human-in-the-Loop Feedback:** Supports `OPEN` / `INVESTIGATING` / `RESOLVED` workflows, helpfulness ratings, and saving resolved incident notes into the configured runbook knowledge base.
- **Observability Dashboard & Chaos Simulator:** Built-in scenario simulator (`normal`, `db_pool_spike`, `oom_crash`, `nginx_502`, `auth_bruteforce`, `disk_full`), live dual-axis SVG chart, filterable log terminal, Cosine Similarity test lab, and live detector parameter tuning.

---

## Architecture

```text
  app.log / Simulator / POST /api/logs/ingest
                      │
                      ▼
       log_parser.py (Regex Parse + Masking)
                      │
                      ▼
   anomaly_detector.py (Sliding-Window Z-Score)
            │                         │
            │ (Metrics & Spikes)      │ (Z >= threshold & errors >= min)
            ▼                         ▼
 database.py (Turso libSQL on Vercel; SQLite locally)   vector_store.py (TF-IDF cosine by default; optional ChromaDB)
            │                         │
            └───────────┬─────────────┘
                        ▼
        main.py (FastAPI REST + /ws/stream + assistant.py)
                        │
                        ▼
       frontend/ (React + TypeScript + Vite + Tailwind CSS)
```

---

## Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend API** | Python 3.11+, FastAPI, Uvicorn, Pydantic v2, WebSockets |
| **Detection & Parsing** | Compiled Python Regex, Sliding-Window Z-Score (`math`, `collections.deque`) |
| **AI & Vector Search** | TF-IDF + Cosine Similarity (`tfidf-cosine-v1`) by default; optional local `sentence-transformers` + `chromadb` (`requirements-ml.txt`); optional OpenAI Chat Completions API |
| **Persistence** | Local SQLite3 (development) or Turso libSQL over HTTPS (`/v2/pipeline`) for serverless |
| **Frontend** | React 18, TypeScript, Vite 6, Tailwind CSS v4, Lucide Icons |
| **Testing** | `pytest`, FastAPI `TestClient` (`httpx`) |

---

## Project Structure

```text
log-anomaly-assistant/
├── vercel.json                     # Vercel Services config (frontend + backend + rewrites)
├── .env.example                    # Environment variable template (Turso, OpenAI, Vercel)
├── start.ps1                       # Windows local setup & single-command launcher
├── README.md
├── backend/
│   ├── requirements.txt            # Lightweight deployment dependencies (FastAPI, Uvicorn, Pydantic, httpx)
│   ├── requirements-ml.txt         # Optional local ML dependencies (torch, chromadb, sentence-transformers)
│   ├── app/
│   │   ├── config.py               # Paths (backend/data locally, /tmp/logpulse_data on Vercel) & DetectorSettings
│   │   ├── log_parser.py           # Regex parsing, entity extraction, template normalization
│   │   ├── anomaly_detector.py     # MetricBucket & ZScoreAnomalyDetector
│   │   ├── database.py             # Persistence adapter: local SQLite or Turso libSQL over HTTPS
│   │   ├── knowledge_seed.py       # 12 pre-seeded infrastructure & application runbooks
│   │   ├── vector_store.py         # TF-IDF cosine retriever; optional ChromaDB + SentenceTransformer
│   │   ├── assistant.py            # Runbook-grounded incident assistant + optional OpenAI synthesis
│   │   ├── log_stream.py           # File tailer, traffic/chaos simulator & WS broadcaster
│   │   └── main.py                 # FastAPI app, lifespan, REST routes, /ws/stream & static fallback
│   └── tests/
│       └── test_pipeline.py        # Unit & end-to-end API integration tests
└── frontend/
    ├── package.json
    ├── vite.config.ts              # Vite build config & local /api + /ws dev proxies
    └── src/
        ├── App.tsx                 # WebSocket client, fallback polling & main layout
        ├── api.ts                  # Typed fetch client using relative /api endpoints
        ├── types.ts                # Shared TypeScript interfaces
        ├── utils.ts                # Shared formatting helpers
        └── components/             # Dashboard, SVG chart, log viewer, incident drawer, KB lab, settings
```

---

## API Endpoints

Interactive OpenAPI documentation is available at `/docs` when running the backend locally.

### System & Telemetry
- `GET /api/health` — Service health, embedding model readiness (`initializing` / `ready` / `fallback_hash`), simulator state, and aggregate incident stats.
- `GET /api/dashboard` — Initial dashboard snapshot (`logs`, `metrics`, `incidents`, `stats`, `settings`, `simulator`, `knowledge_base`).
- `WebSocket /ws/stream` — Pushes initial `snapshot` followed by real-time `log`, `metric`, and `incident` JSON frames.

### Log Ingestion & Simulator
- `POST /api/logs/ingest` — Body: `{"lines": ["..."]}`. Parses, scores, persists, and broadcasts custom log lines.
- `POST /api/simulator/config` — Body: `{"simulator_running": bool, "scenario": str, "rate_per_sec": float}`.
- `POST /api/simulator/burst` — Body: `{"scenario": str, "count": int}`. Injects an immediate burst of simulated logs.
- `POST /api/demo/reset` — Clears incidents, chat transcripts, metric buckets, and detector history.

### Incidents & AI Assistant
- `GET /api/incidents?status=ALL&limit=50` — List incidents filtered by status.
- `GET /api/incidents/{incident_id}` — Fetch single incident details.
- `PATCH /api/incidents/{incident_id}` — Update `status` (`OPEN` | `INVESTIGATING` | `RESOLVED`), `resolution_notes`, `feedback_helpful`, and optionally save notes as a new ChromaDB runbook (`save_as_runbook: true`).
- `GET /api/incidents/{incident_id}/chat` — Retrieve persisted AI chat messages for an incident.
- `POST /api/incidents/{incident_id}/chat` — Body: `{"question": "..."}`. Runs RAG retrieval + diagnostic reply and persists both turns.

### Runbooks & Detector Tuning
- `GET /api/runbooks` — List runbooks in the configured knowledge base.
- `POST /api/runbooks` — Normalize and index a custom runbook in the configured knowledge base.
- `POST /api/runbooks/search` — Body: `{"query": "...", "top_k": 5}`. Returns a Regex-normalized query and cosine-ranked runbooks.
- `GET /api/settings` / `PUT /api/settings` — Read or update `bucket_seconds`, `window_size`, `z_threshold`, `min_errors_for_alert`, and `cooldown_seconds`.

---

## Local Setup & Running

### Option 1: Windows One-Click Script
```powershell
.\start.ps1
```
Creates `backend/.venv`, installs dependencies, builds `frontend/dist` if missing, and starts Uvicorn on `http://127.0.0.1:8000`.

### Option 2: Manual Development Setup (Two Terminals)

**Terminal 1 — Backend (FastAPI):**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2 — Frontend (Vite Dev Server):**
```powershell
cd frontend
npm install
npm run dev
```
Open `http://127.0.0.1:5173` (Vite proxies `/api` and `/ws` to `127.0.0.1:8000`), or open `http://127.0.0.1:8000` directly when `frontend/dist` is built.

### Environment Variables

Copy `.env.example` to `.env` for local overrides or configure variables in Vercel Project Settings:

| Variable | Required | Description |
| :--- | :--- | :--- |
| `TURSO_DATABASE_URL` | On Vercel | Turso database URL (`libsql://...` or `https://...`). Leave blank locally to use SQLite at `backend/data/incidents.db`. |
| `TURSO_AUTH_TOKEN` | When `TURSO_DATABASE_URL` is set | Turso database auth token for `/v2/pipeline` Bearer authentication. |
| `ENABLE_HEAVY_ML` | Optional (local) | Set to `true` locally (with `backend/requirements-ml.txt` installed) to enable Sentence-Transformers + ChromaDB. Defaults to `false` (lightweight TF-IDF cosine retrieval). |
| `OPENAI_API_KEY` | Optional | Enables OpenAI synthesis in `backend/app/assistant.py` using retrieved runbooks as RAG context. |
| `OPENAI_MODEL` | Optional | OpenAI model override (defaults to `gpt-4o-mini`). |

### Free Persistent Database Setup (Turso Starter Tier)

Turso's free Starter plan requires no credit card and includes up to 100 databases, 5 GB total storage, 500 million row reads/month, and 10 million row writes/month:

1. Create a free account at [turso.tech](https://turso.tech) and install the Turso CLI (or use the Turso web dashboard).
2. Create a database (e.g., `turso db create logpulse-ai`).
3. Retrieve the database URL (`turso db show logpulse-ai --url`) and create a token (`turso db tokens create logpulse-ai`).
4. Set `TURSO_DATABASE_URL` and `TURSO_AUTH_TOKEN` in Vercel Project Settings (or local `.env`). Verify active persistence at `GET /api/health` (`database.backend: "turso_libsql"`, `database.persistent: true`).

---

## Testing & Verification

### Backend Tests (`pytest`)
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```
Covers Regex log normalization (`test_regex_log_parser_and_normalization`), sliding-window Z-Score spike detection (`test_zscore_detector_triggers_on_spike`), SQLite incident deduplication and status updates (`test_sqlite_incident_deduplication_and_status`), and end-to-end FastAPI + ChromaDB + AI Assistant chat workflows (`test_api_end_to_end_pipeline_and_assistant`).

### Frontend Type-Check & Production Build
```powershell
cd frontend
npm run build
```
Runs `tsc -b` and `vite build` to verify TypeScript strict compilation and bundle generation into `frontend/dist/`.

---

## Deployment Notes

### Recommended: Container / Long-Running VM Hosting (Render, Railway, Fly.io, AWS EC2)
Because LogPulse AI runs a continuous background file tailer, in-memory Z-Score state, local SQLite, ChromaDB on disk, and WebSocket broadcasting, a persistent container or VM (`uvicorn app.main:app --host 0.0.0.0 --port 8000` with `>= 1.5 GB` RAM) preserves all real-time features out of the box.

### Vercel Services Configuration (`vercel.json`)
A root `vercel.json` is included for Vercel Services (`frontend` on Vite + `backend` on FastAPI `app.main:app` with `/api/*` and `/ws/*` rewrites). Heavy ML libraries (`torch`, `chromadb`, `sentence-transformers`) are excluded from `backend/requirements.txt` so the deployment bundle stays well within Vercel's **500 MB** Python function limit. Remaining **Vercel Hobby** constraints:
1. **Ephemeral `/tmp` Storage for Runbooks & Log File:** When `TURSO_DATABASE_URL` + `TURSO_AUTH_TOKEN` are configured, incidents, metric buckets, and incident chat history persist in Turso across Vercel cold starts. Custom UI-added runbooks (`runbooks.json`) and `app.log` still reside in `/tmp/logpulse_data` on Vercel (the 12 seed runbooks re-index automatically on cold start).
2. **Serverless Execution & WebSockets:** Background simulator/tailer loops suspend when idle, and Vercel Hobby closes WebSockets at the 300-second max duration (handled on the client via auto-reconnect and fallback `/api/dashboard` polling).
3. **Stateless In-Memory Detector Windows:** `ZScoreAnomalyDetector` rolling buckets and `recent_logs` are in-memory per serverless instance; on-demand `POST /api/simulator/burst` and `POST /api/logs/ingest` process inline and persist incidents to Turso.
