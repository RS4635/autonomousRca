# Autonomous RCA Platform

An evidence-driven root cause analysis platform. It receives abnormal alerts, investigates approved sources through read-only connectors, and produces a structured diagnosis or an `INCONCLUSIVE` result.

## Project status

Phases one through fourteen are complete: architecture, dashboard and API foundations, agent workflow, read-only connectors, security boundaries, authenticated frontend/API integration, offline verification, and Docker Compose packaging. External integrations remain unconfigured by default. See [docs/deployment.md](docs/deployment.md) and the phase documents.

## Repository layout

- `backend/` — Python API, agents, graph orchestration, connectors, persistence, and observability.
- `frontend/` — React and TypeScript dashboard.
- `docs/` — architecture and operational design documents.
- `ops/` - example least-privilege database setup for local Compose.

## Prerequisites

- Python 3.11 or newer
- Node.js 20 or newer and npm
- PostgreSQL and Redis for the integrated application
- Docker Engine and Docker Compose for the containerized local setup

## Development setup

Install backend dependencies from `backend/` with `python -m pip install -e .` and frontend dependencies from `frontend/` with `npm install`. Copy the environment examples to `.env`, configure distinct high-entropy backend API tokens, and set the frontend API origin. Never commit real credentials.

Run the full local container stack with `docker compose up --build -d` after setting required values in `.env`; see [docs/deployment.md](docs/deployment.md). For source development, run the frontend from `frontend/` with `npm run dev`; without `VITE_API_BASE_URL`, it shows labelled sample data. Set the API origin and enter a read or operator token to load backend alerts and investigations. With PostgreSQL and Redis running, apply the schema from `backend/` with `python -m alembic upgrade head`, then start the API with `uvicorn app.main:app --reload --host 127.0.0.1 --port 8000`. Follow [docs/security.md](docs/security.md) before exposing services to a network. Run frontend checks with `npm test` and `npm run build`; run backend checks with `python -m unittest discover -s tests -v` from `backend/`.

## Read-only requirement

Connected investigation systems must remain read only. Application records may be written to the separate application database. Connector permissions, SQL validation, HTTP operation allowlists, and call limits are enforced in code and at the connected systems; prompts are not a security boundary.
