# LogPulse AI

**Real-Time Server Log Anomaly Detection & Troubleshooting Assistant**

[Live Demo](https://logpulse-ai-one.vercel.app) · [GitHub Repository](https://github.com/netal1221/log-anomaly-assistant)

LogPulse AI is a full-stack observability project that monitors server logs, detects unusual error spikes, creates incidents, and suggests troubleshooting steps using a runbook knowledge base.

## Features

- Live log stream through WebSockets, with REST log ingestion.
- Regex-based parsing, normalization, and extraction of IPs, UUIDs, and paths.
- Sliding-window Z-Score detection with configurable threshold, minimum error count, and cooldown.
- Incident lifecycle: **Open → Investigating → Resolved**, with feedback and incident chat.
- Runbook search using **TF-IDF + Cosine Similarity** (12 starter runbooks).
- Simulator scenarios for database pool spikes, OOM, Nginx 502, authentication failures, and disk-full errors.
- Dashboard with live metrics, anomaly chart, log filters, detector tuning, and a knowledge-base search lab.

## Architecture

```text
Log files / Simulator / REST ingestion
                |
                v
       FastAPI log ingestion
                |
                v
    Regex parser & normalization
                |
                v
 Sliding-window Z-Score detector
          |             |
          v             v
   Incident + metrics   TF-IDF / cosine
       persistence      runbook retrieval
          |             |
          +------+------+
                 v
       Incident assistant & REST API
                 |
          WebSocket events
                 |
                 v
       React + TypeScript dashboard
```

## Backend

The backend is built with **Python, FastAPI, Pydantic, and HTTPX**.

- `log_parser.py`: parses structured/unstructured log lines, normalizes dynamic values, and extracts entities.
- `anomaly_detector.py`: groups events into time buckets and calculates Z-Scores against a rolling baseline.
- `database.py`: uses local SQLite for development and Turso libSQL over HTTPS for the deployed Vercel environment.
- `vector_store.py`: provides the default lightweight TF-IDF/cosine runbook retriever; optional local mode can use Sentence-Transformers and ChromaDB.
- `assistant.py`: combines incident telemetry and retrieved runbooks to produce diagnosis and remediation guidance; optional OpenAI synthesis can be enabled with an API key.
- `log_stream.py`: runs the simulator, processes log events, and broadcasts updates to WebSocket clients.
- `main.py`: exposes health, dashboard, ingestion, simulator, incident, runbook, settings, chat, and WebSocket interfaces.

## Frontend

The frontend uses **React 18, TypeScript, Vite, Tailwind CSS, and Lucide icons**. It includes the live monitor, incident feed, log viewer, anomaly chart, detector settings, and knowledge-base lab.

## Data & Deployment

- **Production database:** Turso libSQL. The deployed health endpoint reports the connection, persistence mode, and required tables.
- **Local development database:** SQLite.
- **Production retrieval:** TF-IDF + cosine similarity (`tfidf-cosine-v1`).
- **Optional local ML mode:** Sentence-Transformers + ChromaDB; these heavier packages are kept out of the default Vercel requirements.
- **Hosting:** Vercel Services, with the Vite frontend and FastAPI backend routed through `vercel.json`.

**Security note:** Browser CORS is restricted to the production frontend and configured development origins. The destructive demo-reset endpoint is disabled on the public Vercel deployment. CORS is not authentication: the remaining write/ingestion endpoints are intended for a controlled portfolio demo and must be protected with authentication, authorization, and rate limiting before production or untrusted use.\n\nVercel serverless instances have limits: temporary files and in-memory detector state are not shared durable storage. Incidents, metric buckets, and incident chat messages are persisted in Turso; log files and custom JSON runbook files use the instance's temporary `/tmp` storage.

## Main API Routes

| Route | Purpose |
|---|---|
| `GET /api/health` | Backend, database, knowledge-base, and simulator health |
| `GET /api/dashboard` | Dashboard snapshot |
| `POST /api/logs/ingest` | Ingest custom log lines |
| `POST /api/simulator/config` | Configure simulator state, scenario, and event rate |\n| `POST /api/simulator/burst` | Trigger a test log burst |
| `GET /api/incidents` | List incidents |
| `PATCH /api/incidents/{id}` | Update incident status and feedback |
| `POST /api/incidents/{id}/chat` | Ask the incident assistant |
| `GET /api/runbooks` | List runbooks |
| `POST /api/runbooks` | Add a custom runbook (demo endpoint) |
| `POST /api/demo/reset` | Reset demo state (disabled on public Vercel deployment) |
| `POST /api/runbooks/search` | Search the knowledge base |
| `GET /api/settings` / `PUT /api/settings` | Read/update detector settings |
| `/ws/stream` | Real-time log, metric, and incident events |

## Run Locally

Requires Python 3.11+ and Node.js (LTS recommended).

**Backend** (from the `backend` directory):

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```

**Frontend** (from the `frontend` directory):

```bash
npm install
npm run dev
```

Set `TURSO_DATABASE_URL` and `TURSO_AUTH_TOKEN` for Turso, or leave them unset to use local SQLite. Optional settings: `ENABLE_HEAVY_ML=true` for the local ML mode and `OPENAI_API_KEY` for OpenAI response synthesis. Never commit real secrets or `.env` files.

## Development Note

Antigravity was used as a supporting development tool for limited coding assistance, debugging, and selected implementation guidance. Core project decisions, integration, configuration, and verification remain the responsibility of the project developer.

## Verification

- Backend tests: `pytest` from the `backend` directory.
- Frontend production build: `npm run build` from the `frontend` directory.
- Deployed service health: [`/api/health`](https://logpulse-ai-one.vercel.app/api/health).
