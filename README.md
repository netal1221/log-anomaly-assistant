# LogPulse AI

**Real-Time Server Log Anomaly Detection & Troubleshooting Assistant**

[![Live Demo](https://img.shields.io/badge/Live%20Demo-Vercel-black?logo=vercel)](https://logpulse-ai-one.vercel.app)
[![Python](https://img.shields.io/badge/Python-FastAPI-009688?logo=fastapi)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/Frontend-React%20%2B%20TypeScript-3178C6?logo=typescript)](https://react.dev/)
[![Database](https://img.shields.io/badge/Database-Turso%20%2F%20libSQL-4FF8D2)](https://turso.tech/)

[Live Demo](https://logpulse-ai-one.vercel.app) · [GitHub Repository](https://github.com/netal1221/log-anomaly-assistant)

LogPulse AI is a full-stack AIOps application that monitors server logs, detects unusual error spikes, creates incidents, and recommends troubleshooting steps using a runbook knowledge base.

## Project at a glance

- **Problem:** Important log anomalies can be difficult to spot and investigate quickly.
- **Approach:** Stream log events, calculate anomaly scores over a sliding window, create incidents, and retrieve relevant runbooks.
- **Live application:** https://logpulse-ai-one.vercel.app
- **Core stack:** Python, FastAPI, React, TypeScript, WebSockets, Turso libSQL.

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

## How the main detection flow works

1. Incoming log events are parsed and normalized by the backend.
2. A sliding time window tracks the metric being monitored.
3. The detector calculates a Z-Score to measure how far the current value is from the window's baseline in standard-deviation units.
4. When the configured threshold is crossed, the application records an anomaly and creates or updates an incident.
5. TF-IDF vectors and cosine similarity rank runbook entries against the incident context to surface relevant troubleshooting guidance.
6. WebSockets push live incident and metric updates to the React dashboard without requiring repeated page refreshes.

## Technology Stack

- **Frontend:** React, TypeScript, Vite, Tailwind CSS
- **Backend:** Python, FastAPI, Pydantic
- **Database:** Turso libSQL (production), SQLite (local development)
- **Anomaly Detection:** Sliding-window Z-Score
- **Knowledge Retrieval:** TF-IDF + Cosine Similarity
- **Real-Time Updates:** WebSockets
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
- **Source Code:** https://github.com/netal1221/log-anomaly-assistant
