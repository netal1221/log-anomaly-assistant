# LogPulse AI

**Real-Time Server Log Anomaly Detection & Troubleshooting Assistant**

[Live Demo](https://logpulse-ai-one.vercel.app) · [GitHub Repository](https://github.com/netal1221/log-anomaly-assistant)

LogPulse AI is a full-stack AIOps application that monitors server logs, detects unusual error spikes, creates incidents, and recommends troubleshooting steps using a runbook knowledge base.

## Features

- Real-time log monitoring using WebSockets.
- REST-based log ingestion and regex-based log parsing.
- Sliding-window Z-Score anomaly detection.
- Incident tracking and status management.
- Runbook retrieval using TF-IDF and cosine similarity.
- Interactive dashboard, detector settings, and log simulator.

## Architecture

```text
Log Sources / Simulator
        |
        v
   FastAPI Backend
        |
        v
 Log Parsing & Normalization
        |
        v
 Z-Score Anomaly Detection
        |
        +------> Incident & Metrics Storage
        |
        +------> TF-IDF Runbook Retrieval
                       |
                       v
              Troubleshooting Assistant
                       |
                       v
             React Dashboard + WebSockets
```

## Technology Stack

- **Frontend:** React, TypeScript, Vite, Tailwind CSS
- **Backend:** Python, FastAPI, Pydantic
- **Database:** Turso libSQL (production), SQLite (local development)
- **Anomaly Detection:** Sliding-window Z-Score
- **Knowledge Retrieval:** TF-IDF + Cosine Similarity
- **Deployment:** Vercel

## Project Structure

- `backend/` — API, log processing, anomaly detection, database, and assistant.
- `frontend/` — React dashboard and user interface.
- `docs/` — Technical and research documentation.
- `vercel.json` — Deployment routing configuration.

## Development Note

Antigravity was used for limited assistance during development, mainly for selected coding and debugging tasks.

## Live Links

- **Application:** https://logpulse-ai-one.vercel.app
- **Health Check:** https://logpulse-ai-one.vercel.app/api/health
