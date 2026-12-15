# LogPulse AI — Project Technical & Research Documentation

> **Document type:** Project design, implementation, architecture, and research rationale  
> **Repository:** https://github.com/netal1221/log-anomaly-assistant  
> **Live deployment:** https://logpulse-ai-one.vercel.app  
> **Status:** Implemented prototype; see validation and limitations sections before treating claims as evaluated results.

---

## 1. Project Summary

LogPulse AI is a full-stack server-log monitoring and troubleshooting prototype. It ingests log events, parses and normalizes variable fields, monitors error counts in time buckets, detects unusual error spikes with a sliding-window Z-Score detector, records incidents, and retrieves relevant operational runbooks using TF-IDF with cosine similarity. A React dashboard presents live logs, metrics, incidents, detector settings, and simulator scenarios.

The system is intended to demonstrate an end-to-end AIOps workflow: **log ingestion → normalization → anomaly detection → incident creation → runbook retrieval → operator investigation and resolution**.

## 2. Problem Statement

Operational logs are often high-volume, inconsistent, and difficult to inspect manually during an incident. A useful monitoring workflow should help an operator:

- identify abnormal changes in error activity;
- reduce noise from variable values in otherwise similar log messages;
- connect an alert to a relevant troubleshooting procedure;
- retain incident state and investigation notes;
- inspect the system through a live operational dashboard.

This project implements a compact prototype of that workflow. It is not positioned as a replacement for production observability platforms or a fully autonomous remediation system.

## 3. Research Motivation and Project-Defined Gap

### 3.1 Motivation

The project combines three practical techniques in one demonstrable workflow:

1. **Template normalization:** regular expressions extract or mask changing values such as IP addresses, UUIDs, numbers, and paths.
2. **Statistical detection:** a rolling baseline and Z-Score identify unusually high error counts in fixed time buckets.
3. **Runbook retrieval:** TF-IDF vectors and cosine similarity rank troubleshooting documents against an incident/query.

### 3.2 Project-defined gap addressed

The implementation targets an integration and deployment gap for a lightweight educational/prototype workflow:

- log parsing, statistical alerting, incident tracking, and runbook lookup are often demonstrated as separate components;
- heavy embedding/vector-database dependencies can increase deployment size and operational complexity for a small serverless project;
- a prototype needs a clear fallback that can run with a lightweight dependency set while preserving an optional path for heavier local ML experimentation;
- incident detection should be connected to an operator-facing workflow rather than ending at a numeric alert.

**How LogPulse AI addresses this scoped gap:** it integrates regex normalization, configurable sliding-window Z-Score detection, incident persistence, a lightweight TF-IDF/cosine runbook retriever, and a live dashboard. The deployed Vercel configuration uses Turso libSQL for durable incident/metric/message storage and TF-IDF/cosine retrieval. Local development can use SQLite; an optional local heavy-ML mode is retained in the codebase.

### 3.3 Research qualification

This is an **engineering problem gap derived from the project scope**, not a claim that a formal systematic literature review has proved novelty. No specific published paper is claimed as the origin of the proposed combination. Before using this section in an academic paper or claiming research novelty, add a literature review with verified papers, publication details, comparison criteria, and citations. The references in Section 12 are technical documentation for the technologies, not evidence that the research gap is novel.

## 4. Objectives

- Ingest generated or externally supplied log lines.
- Parse severity, service, timestamp, and selected dynamic entities.
- Normalize variable log content to improve grouping of similar events.
- Calculate rolling error metrics and Z-Scores.
- Create and update incidents when configured alert conditions are met.
- Retrieve relevant runbooks with TF-IDF and cosine similarity.
- Provide a live dashboard and WebSocket event stream.
- Persist incident-related records in the production database.
- Keep the default Vercel deployment lightweight; retain optional local ML experimentation.

## 5. System Architecture

### 5.1 High-level architecture

```text
             Log file / Simulator / REST log ingestion
                              |
                              v
                    FastAPI ingestion layer
                              |
                              v
                   Regex parser & normalizer
                              |
                              v
                 Sliding-window Z-Score detector
                       /                \
                      v                  v
              Metrics & alert       Incident context
                      |                  |
                      v                  v
             Turso libSQL (Vercel)   TF-IDF + cosine
             SQLite (local dev)      runbook retrieval
                      \                  /
                       \                /
                        v              v
                     Incident assistant
                              |
                     REST API + WebSocket
                              |
                              v
                  React + TypeScript dashboard
```

### 5.2 Main components

| Component | Responsibility | Implementation |
|---|---|---|
| Frontend | Live monitoring, charts, log filtering, incident feed, settings, knowledge-base lab | React 18, TypeScript, Vite, Tailwind CSS, Lucide |
| API layer | HTTP endpoints, validation, health status, WebSocket interface | FastAPI, Pydantic |
| Log parser | Parse log fields and normalize dynamic tokens | Python, regular expressions |
| Anomaly detector | Time buckets, rolling baseline, Z-Score, alert threshold and cooldown | Python |
| Persistence | Store incidents, metric buckets, incident messages | Turso libSQL over HTTPS in Vercel; SQLite locally |
| Knowledge base | Seeded runbooks and similarity retrieval | TF-IDF + cosine by default |
| Incident assistant | Combine incident context and retrieved runbooks into troubleshooting responses | Python; optional OpenAI API synthesis |
| Simulator | Generate normal traffic and fault-pattern bursts | Python async engine |
| Hosting/routing | Serve frontend and route API/WebSocket traffic to backend | Vercel Services and `vercel.json` |

### 5.3 Backend module map

| File | Role |
|---|---|
| `backend/app/main.py` | FastAPI application, request models, lifecycle, REST routes, health endpoint and WebSocket handling |
| `backend/app/config.py` | Environment detection, data paths, Turso configuration and detector defaults |
| `backend/app/database.py` | Database abstraction with local SQLite and Turso libSQL HTTP adapter |
| `backend/app/log_parser.py` | Log parsing, entity extraction and message normalization |
| `backend/app/anomaly_detector.py` | Sliding-window metrics and Z-Score anomaly logic |
| `backend/app/vector_store.py` | Runbook loading, TF-IDF indexing and cosine similarity; optional ML path |
| `backend/app/assistant.py` | Incident-aware response construction and optional LLM synthesis |
| `backend/app/log_stream.py` | Simulator, log processing loop and WebSocket event broadcasting |
| `backend/app/knowledge_seed.py` | Initial runbook knowledge content |

## 6. Detection and Retrieval Methods

### 6.1 Log normalization

The parser extracts structured fields where possible and masks variable tokens in messages. Examples of variable values include IP addresses, UUIDs, numeric values, hexadecimal strings, and file paths. Normalization helps group repeated event patterns even when request IDs, endpoints, or measured values differ.

### 6.2 Sliding-window Z-Score

The detector aggregates events into configurable time buckets and tracks error counts. It compares the current bucket's error count (x) with a baseline calculated from previous completed buckets.

[
Z = \frac{x - \mu}{\max(\sigma, 0.5)}
]

Where:

- (x) = current bucket error count;
- (mu) = mean error count across the selected baseline window;
- (sigma) = population standard deviation of that baseline;
- (0.5) = standard-deviation floor used by the implementation to avoid excessive scores when the baseline variance is zero or very small.

The current default settings in code are:

| Setting | Default |
|---|---:|
| Bucket duration | 5 seconds |
| Baseline window | 12 buckets |
| Z-Score threshold | 2.5 |
| Minimum errors for alert | 3 |
| Cooldown | 20 seconds |

The project creates an alert when the configured Z-Score threshold and minimum error count conditions are met, subject to incident grouping/cooldown logic. During cold start, the detector uses a prior baseline until enough completed buckets are available.

### 6.3 TF-IDF and cosine similarity

The default runbook retriever tokenizes runbook text, builds TF-IDF-weighted vectors, normalizes vectors, and ranks candidates using cosine similarity:

[
\operatorname{cosine}(A,B) =
\frac{A \cdot B}{\|A\|\|B\|}
]

The displayed similarity is a retrieval score, not a calibrated probability or a guarantee that the suggested root cause is correct. The current health endpoint reported 12 seeded runbooks in the deployed knowledge base at the time of project verification.

### 6.4 Optional heavy-ML path

The repository includes an optional local ML dependency set with Sentence-Transformers and ChromaDB. The default Vercel production retrieval mode is `tfidf-cosine-v1`; do not describe production as using ChromaDB embeddings unless the deployed configuration is changed and verified.

## 7. Data Design and Persistence

The database schema inspected in the repository defines these core tables:

| Table | Purpose |
|---|---|
| `incidents` | Incident metadata, severity, normalized pattern, Z-Score, status, suggested fixes, entities, resolution notes and feedback |
| `metric_buckets` | Time-bucket log counts, error/warning counts, Z-Score, baseline mean and anomaly flag |
| `incident_messages` | Incident-linked assistant conversation messages |

The SQLite adapter is used for local development. In the deployed Vercel environment, the application is configured to use Turso libSQL over HTTPS. The production health endpoint checks connectivity, persistence mode, and schema readiness.

**Important serverless boundary:** the code uses a temporary `/tmp` data directory on Vercel for log files and JSON runbook storage. These files should not be treated as durable shared storage across serverless instances. The database-backed incident, metric, and incident-message records are the durable records described by the production health check.

## 8. Main API Surface

The following routes are documented by the project README and backend implementation:

| Method / route | Purpose |
|---|---|
| `GET /api/health` | Backend, database, knowledge-base and simulator health |
| `GET /api/dashboard` | Dashboard snapshot |
| `POST /api/logs/ingest` | Ingest a batch of log lines |
| `POST /api/simulator/burst` | Trigger a simulator burst |
| `GET /api/incidents` | List incidents |
| `GET /api/incidents/{incident_id}` | Retrieve an incident |
| `PATCH /api/incidents/{incident_id}` | Update status, resolution notes and feedback |
| `GET /api/incidents/{incident_id}/chat` | Retrieve incident chat |
| `POST /api/incidents/{incident_id}/chat` | Send a question to the incident assistant |
| `GET /api/runbooks` | List runbooks |
| `POST /api/runbooks/search` | Search runbooks |
| `/ws/stream` | Real-time event stream |

Consult the current FastAPI route definitions for exact request/response schemas before integrating another client.

## 9. Technology Stack and Resources Used

### 9.1 Runtime and application libraries

| Technology | Use in this project | Evidence in repository |
|---|---|---|
| Python | Backend implementation | `backend/` |
| FastAPI | REST API and WebSocket server | `backend/app/main.py`, requirements |
| Pydantic | Request validation and settings models | `backend/app/main.py`, `config.py` |
| HTTPX | HTTP client for Turso libSQL requests | `backend/requirements.txt`, `database.py` |
| SQLite | Local persistence adapter | Python standard library `sqlite3` |
| Turso libSQL | Production persistent database | `database.py`, production health response |
| React | Frontend UI | `frontend/package.json` |
| TypeScript | Frontend type system | `frontend/package.json` |
| Vite | Frontend development/build tooling | `frontend/package.json` |
| Tailwind CSS | UI styling | `frontend/package.json` |
| Lucide React | Interface icons | `frontend/package.json` |
| TF-IDF + cosine | Default runbook retrieval | `backend/app/vector_store.py` |
| Sentence-Transformers | Optional local embedding mode | `backend/requirements-ml.txt` |
| ChromaDB | Optional local vector-store mode | `backend/requirements-ml.txt` |
| OpenAI API | Optional response synthesis when configured | `backend/app/assistant.py` |
| Vercel | Frontend/backend hosting and routing | `vercel.json` |

### 9.2 Project and development resources

- GitHub repository: source control, version history and project distribution.
- Vercel: production deployment, environment variables, deployment logs and runtime logs.
- Turso: hosted libSQL database for production persistence.
- Antigravity: used for limited assistance with selected coding, code analysis, debugging, and development workflow tasks. The project implementation and repository remain the deliverable; Antigravity is acknowledged as an assistance tool, not as a runtime dependency.

### 9.3 Technical documentation references

These are official technology references relevant to the implementation. They are **technical documentation**, not research papers:

- FastAPI: https://fastapi.tiangolo.com/
- Pydantic: https://docs.pydantic.dev/
- HTTPX: https://www.python-httpx.org/
- SQLite: https://www.sqlite.org/docs.html
- Turso documentation: https://docs.turso.tech/
- Vercel documentation: https://vercel.com/docs
- React: https://react.dev/
- TypeScript: https://www.typescriptlang.org/docs/
- Vite: https://vite.dev/guide/
- Tailwind CSS: https://tailwindcss.com/docs
- Sentence-Transformers: https://www.sbert.net/
- ChromaDB: https://docs.trychroma.com/
- OpenAI API documentation: https://platform.openai.com/docs/

Record the exact page, access date, and citation format required by your institution when using any of these sources in a formal report.

## 10. Deployment and Configuration

### Production

- Hosting: Vercel Services.
- Frontend: Vite application under `frontend/`.
- Backend: FastAPI application with entrypoint `app.main:app` under `backend/`.
- Routing: `vercel.json` routes `/api/*` and `/ws/*` to the backend service; other paths route to the frontend.
- Database: Turso libSQL.
- Default runbook retrieval: TF-IDF/cosine.

Required production environment variables:

- `TURSO_DATABASE_URL`
- `TURSO_AUTH_TOKEN`

Optional:

- `OPENAI_API_KEY` for optional OpenAI response synthesis.

Never add actual secret values, tokens, or local `.env` files to this document or repository.

### Local development

Backend (from the `backend` directory):

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Frontend (from the `frontend` directory):

```bash
npm install
npm run dev
```

The backend requirements file includes pytest for tests. The optional heavy-ML dependencies are listed separately in `backend/requirements-ml.txt`.

## 11. Testing, Verification and Demonstrated Results

### 11.1 Verification evidence recorded during deployment

During the deployment verification session, the production health endpoint returned:

- `status: ok`;
- database backend `turso_libsql`;
- `persistent: true`, `connected: true`, and `schema_initialized: true`;
- required tables: `incidents`, `metric_buckets`, and `incident_messages` (plus SQLite-compatible `sqlite_sequence`);
- knowledge-base model status `ready`, retriever `tfidf-cosine-v1`, and 12 runbooks;
- simulator status `simulator_running: true`.

The dashboard was also exercised with the DB pool spike simulator. A Z-Score above the configured 2.5 threshold and an incident were observed in the UI. These are demonstration checks using synthetic simulator traffic, not benchmark results on a production log dataset.

### 11.2 Tests and reproducibility

The repository includes backend tests. Run them from the backend directory:

```bash
pytest
```

Build the frontend from the frontend directory:

```bash
npm run build
```

For a reproducible evaluation, record the commit hash, environment, test dataset, simulator scenario, detector settings, and test output. Do not report precision, recall, F1-score, false-positive rate, or detection latency unless measured using a documented dataset and procedure.

## 12. Limitations and Threats to Validity

- The simulator generates synthetic log traffic; results from it do not establish performance on real enterprise logs.
- Z-Score performance depends on bucket size, baseline window, traffic distribution, threshold, and minimum error count.
- A statistical spike is not proof of a root cause.
- TF-IDF/cosine retrieval is lexical/statistical retrieval; a high similarity score does not prove a fix is correct.
- The starter runbooks are limited in number and coverage; retrieval quality depends on their content.
- Optional LLM output, when enabled, requires separate evaluation and must be reviewed by an operator.
- Vercel serverless instances may have ephemeral local files and instance-local in-memory state. The project uses Turso for durable database records, but the temporary log/runbook files and live detector state should not be assumed to be globally shared across instances.
- The current implementation is a prototype and does not claim enterprise-grade access control, multi-tenant isolation, compliance certification, or autonomous remediation.
- CORS is configured permissively in the inspected backend source; production hardening should restrict allowed origins and add suitable authentication/authorization before exposing sensitive operational logs.

## 13. Future Improvements

- Evaluate against public or anonymized real-world log datasets.
- Compare Z-Score with alternative statistical or machine-learning anomaly detectors.
- Measure precision, recall, F1-score, false-positive rate, and time-to-detection.
- Expand and version the runbook corpus; evaluate retrieval with labelled query–runbook pairs.
- Compare TF-IDF/cosine with embedding-based retrieval under the same evaluation set.
- Persist detector state and runbook updates in shared durable storage where required.
- Add authentication, authorization, rate limits, audit logging, and restrictive CORS.
- Add observability for API latency, database failures, simulator health, and WebSocket disconnects.
- Conduct a formal literature review and map each claimed research gap to cited papers and a comparison table.

## 14. Conclusion

LogPulse AI demonstrates an integrated server-log monitoring workflow combining regex-based normalization, sliding-window statistical anomaly detection, incident management, lightweight runbook retrieval, and a live web dashboard. Its production configuration uses FastAPI on Vercel, Turso libSQL for database persistence, and TF-IDF/cosine retrieval to keep the default runtime lightweight. The prototype provides a foundation for further evaluation with real datasets, stronger security controls, and a formally supported literature review.

---

## Appendix A — Suggested Literature Review Table

Complete this table only after locating and reading the original publications. Do not invent paper titles, authors, years, datasets, or results.

| Paper ID | Verified paper title | Authors / year | Dataset | Method | Reported limitation | Relevance to LogPulse AI |
|---|---|---|---|---|---|---|
| P1 | To be researched | To be verified | To be verified | To be verified | To be verified | Log parsing / template mining |
| P2 | To be researched | To be verified | To be verified | To be verified | To be verified | Log anomaly detection |
| P3 | To be researched | To be verified | To be verified | To be verified | To be verified | Statistical / streaming detection |
| P4 | To be researched | To be verified | To be verified | To be verified | To be verified | Runbook retrieval / AIOps |

## Appendix B — Suggested Diagram and Evidence Checklist

- [ ] Final architecture diagram matching the deployed code.
- [ ] Data-flow diagram for ingestion, parsing, detection, persistence, retrieval, and UI.
- [ ] Database schema/ER diagram for the three application tables.
- [ ] Screenshot of the production health endpoint with secrets hidden.
- [ ] Screenshot of normal traffic and anomaly simulator test.
- [ ] Screenshot showing incident lifecycle (Open, Investigating, Resolved).
- [ ] Test output and frontend build output with commit hash.
- [ ] Verified research-paper bibliography and comparison matrix.
