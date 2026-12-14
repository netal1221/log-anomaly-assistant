<<<<<<< HEAD
# LogPulse AI — Automated Server Log Anomaly Detection & AI Assistant

A full-stack AIOps observability & troubleshooting platform that tails server logs in real time, detects statistical error spikes via **Sliding-Window Z-Score**, persists incidents in **SQLite**, normalizes logs with **Regex**, and recommends root causes & remediation steps using **Sentence-Transformers (`all-MiniLM-L6-v2`) + ChromaDB Cosine Similarity**.

## Architecture

- **Backend (`backend/`)**: Python 3.11 + FastAPI + WebSockets (`/ws/stream`)
  - `log_parser.py`: Regex parsing, entity extraction (IPs, UUIDs, paths), and token masking (`<IP>`, `<NUM>`, `<UUID>`, `<HEX>`, `<PATH>`) before embedding.
  - `anomaly_detector.py`: Sliding-window Z-Score with zero-variance floor, minimum error threshold, and template-hash cooldown grouping.
  - `database.py`: SQLite storage for incidents, metric buckets, resolution feedback, and per-incident AI chat history.
  - `vector_store.py`: ChromaDB (`hnsw:space: cosine`) + Sentence-Transformers semantic runbook retrieval and live runbook indexing.
  - `assistant.py`: Interactive RAG troubleshooting assistant combining ChromaDB matches, Z-score telemetry, Regex entities, and optional `OPENAI_API_KEY`.
  - `log_stream.py`: Real-time `app.log` tailer + built-in Traffic & Chaos Simulator.
- **Frontend (`frontend/`)**: React + TypeScript + Vite + Tailwind CSS v4 + Lucide Icons
  - Real-time Error & Z-Score threshold SVG chart
  - Live filterable log tailer with Regex-mask preview toggle
  - SQLite Incident Queue & slide-over AI Assistant Drawer
  - Knowledge Base & Cosine Similarity Lab + Detector Tuning

## Running Locally

### 1. Start the Backend (FastAPI)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 2. Start the Frontend (Vite)
```powershell
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173` in your browser (or `http://127.0.0.1:8000` when serving the production `frontend/dist` build directly from FastAPI).

## Running Backend Tests
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```
=======
# log-anomaly-assistant
>>>>>>> bec4b6800575fd52dc250421119975ce18a41c7e
