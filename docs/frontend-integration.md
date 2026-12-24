# Frontend and API integration

Phase 12 connects the dashboard to the existing FastAPI alert and investigation endpoints. Configure `VITE_API_BASE_URL` in `frontend/.env` to the backend origin, for example `http://127.0.0.1:8000`. The default CORS origins in backend settings include the Vite localhost origins.

When the API URL is unset, the dashboard stays in explicitly labelled preview mode and uses the existing sample records. When set, the page asks for a bearer token and holds it in React memory only; it does not save the token to local or session storage and does not bundle it from a `VITE_*` variable. The API client refuses to send the token over non-loopback HTTP. A read token loads alerts and investigation states. An operator token also allows starting an investigation from an alert detail view. API errors remain visible and do not trigger sample-data fallback.

The dashboard loads up to 100 alerts and 100 investigations per refresh. It computes active and critical counts from those returned records. Selecting an alert with an investigation loads its current status, evidence, and report through the detail endpoints. Starting an investigation creates the API's queued record; the current backend has no queue consumer yet, so it does not automatically run the graph. The current API does not expose monitoring time series, evidence-coverage aggregates, report confidence for a list, or total counts, so those visualizations are labelled unavailable in API mode. The dashboard does not claim source connectivity based on API connectivity.

## Local setup

1. Configure backend `API_READ_TOKEN` and `API_OPERATOR_TOKEN` with different high-entropy values if investigation creation is needed. The operator token also has read access.
2. Copy `frontend/.env.example` to `frontend/.env`, set `VITE_API_BASE_URL`, and restart Vite.
3. Open the dashboard and enter the read or operator token. The connection is browser-to-API; serve the API over TLS outside local development.

Do not put a bearer token in `VITE_API_TOKEN` or any other `VITE_*` value: Vite embeds those values in public client assets.
