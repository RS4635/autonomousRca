# Phase 13 verification

The project has offline checks for API contracts, API role decisions, SQL and connector policy, agent behavior, persistence, synthesis, and workflow sequencing. Frontend tests exercise the HTTP API client, bearer header, bounded investigation request, evidence/report routes, API errors, and the HTTPS requirement for non-loopback endpoints.

## Run checks

From `backend/`:

```powershell
python -m unittest discover -s tests -v
python -m compileall -q app
```

From `frontend/`:

```powershell
npm test
npm run build
```

These checks use fake HTTP/MCP responses and SQLite where persistence is needed. They do not require or verify live PostgreSQL, Redis, LLM, monitoring, or MCP services. The application has no queue consumer yet, so queued investigations are not exercised end to end. Configure those services and run deployment-level checks before relying on live integrations.
