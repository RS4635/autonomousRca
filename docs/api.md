# API contract

The versioned FastAPI contract validates request and response models with Pydantic and rejects unknown fields. Alert timestamps must include a timezone, alert payloads are limited to 16 KiB, list routes are paginated, and an investigation cannot request more than 10 tool calls. Phase 11 added role-scoped bearer authentication to all `/api/v1` routes.

## Endpoints

| Method | Path | Behavior |
| --- | --- | --- |
| `POST` | `/api/v1/alerts` | Accept an alert into application state. Returns `201`; duplicate `(source, external_id)` returns the existing alert with `200`. |
| `GET` | `/api/v1/alerts` | List recent alerts. Supports `limit` (1–100) and `offset`. |
| `GET` | `/api/v1/alerts/{alert_id}` | Read one alert; `404` if missing. |
| `POST` | `/api/v1/investigations` | Create a queued investigation for an existing alert; returns `202`. Accepts `time_window_seconds` (60–86400) and `max_tool_calls` (1–10). |
| `GET` | `/api/v1/investigations` | List recent investigations. Supports `limit` (1–100) and `offset`. |
| `GET` | `/api/v1/investigations/{investigation_id}` | Read investigation state; `404` if missing. |
| `GET` | `/api/v1/investigations/{investigation_id}/evidence` | Read evidence for an investigation; empty until the agent phase gathers evidence. |
| `GET` | `/api/v1/investigations/{investigation_id}/report` | Read a completed report; `404` if the investigation or report is not available. |
| `GET` | `/health/live` | Process liveness. |
| `GET` | `/health/ready` | Public readiness check for PostgreSQL and Redis availability. |

## Persistence and phase boundaries

Alert and investigation records are persisted to the application PostgreSQL database. Alembic manages schema changes; the API does not create production tables at startup. Redis is configured as an async client and checked by the readiness endpoint. `POST /api/v1/investigations` creates a queued PostgreSQL record. The current API does not yet have a Redis queue consumer, so queued records are not automatically processed by the LangGraph workflow.

`POST /api/v1/alerts` requires `API_INGEST_TOKEN` or the operator token. `GET` routes require `API_READ_TOKEN` or the operator token. `POST /api/v1/investigations` requires `API_OPERATOR_TOKEN`. A missing role configuration fails closed with `503`; missing credentials return `401`, and insufficient role returns `403`. Production settings require an operator token. Configure distinct high-entropy values as described in [security.md](security.md). Bind the API to localhost in development and do not expose it to a network without the deployment controls in that guide. Application API writes affect only application state. There are no connector routes or operations that modify investigated systems.

## Run locally

With PostgreSQL and Redis running locally, from `backend/`:

```powershell
python -m pip install -e ".[dev]"
python -m alembic upgrade head
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/docs` to inspect the generated OpenAPI documentation.

Run backend checks from `backend/` with `python -m unittest discover -s tests -v`. SQLite is used by persistence tests, so the tests do not need a running PostgreSQL or Redis service.
