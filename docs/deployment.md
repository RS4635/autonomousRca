# Docker Compose deployment

Phase 14 provides a local container stack with a FastAPI API, static React frontend, PostgreSQL, and Redis. PostgreSQL and Redis are on a private data network and have no published host ports. API and frontend ports bind to host loopback. The API container runs as a non-root user with a read-only root filesystem; the frontend uses the unprivileged NGINX image. API startup waits for healthy data services, runs Alembic migrations, and then starts Uvicorn.

## Local startup

From the project root in PowerShell:

```powershell
Copy-Item .env.example .env
```

Set distinct 64-character hexadecimal values for `POSTGRES_ADMIN_PASSWORD`, `POSTGRES_APP_PASSWORD`, and `REDIS_PASSWORD`. Set a separate high-entropy `API_OPERATOR_TOKEN`. Python can generate each value with:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

Keep the values distinct. Compose requires them to be set. Then start the stack:

```powershell
docker compose up --build -d
docker compose ps
```

Open the dashboard at `http://127.0.0.1:8080`; the API is at `http://127.0.0.1:8000`. Enter `API_OPERATOR_TOKEN` in the dashboard to read data and create queued investigation records. The API readiness check is `GET /health/ready`. View service logs with `docker compose logs -f api`.

The API container creates a separate non-superuser `rca_app` role and application database on the first PostgreSQL volume initialization. PostgreSQL bootstrap and app passwords use hexadecimal values so they can be safely embedded in the local connection URL. Redis requires its configured password. Do not change these values casually after the persistent volumes have been initialized; rotate existing service credentials deliberately.

`VITE_API_BASE_URL` is embedded into the static frontend at build time. Set it to the browser-reachable API origin before building if the local ports differ, then rebuild the frontend. Never put bearer tokens in `VITE_*` variables.

Stop containers without removing persistent data with `docker compose down`. PostgreSQL and Redis data remain in named volumes.

## Runtime and security boundaries

This Compose file is a localhost development baseline, not a production deployment. Its values come from a local `.env` file and are visible to the Docker daemon and container inspection. Use a deployment secret manager for production. Put the API behind TLS termination and an authenticated ingress, remove local host-port publication, and set browser CORS origins and `VITE_API_BASE_URL` to the deployment's HTTPS host.

The Compose runtime networks are internal and isolate the stack from external services. As a result, the default stack does not reach external LLM, monitoring, or MCP endpoints. Add only explicit, reviewed egress paths in a deployment-specific network configuration. The application API also has no Redis queue consumer yet; starting an investigation creates a queued database record but does not run the graph.

The Compose setup runs one API replica and applies migrations during API startup. For multi-replica deployments, run migrations as a separate one-shot release job and use a production database/Redis topology, backup policy, resource limits, observability, and ingress configuration.

## Build files

- [compose.yaml](../compose.yaml) defines services, health checks, local port bindings, internal networks, and named data volumes.
- [backend/Dockerfile](../backend/Dockerfile) installs the Python backend and runs it as UID 10001.
- [frontend/Dockerfile](../frontend/Dockerfile) builds the React assets and serves them with unprivileged NGINX.
- [init-compose-app-role.sh](../ops/postgres/init-compose-app-role.sh) provisions the local application database role on first volume initialization.
