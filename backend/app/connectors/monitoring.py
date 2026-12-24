"""Prometheus and Loki read-only adapters using fixed GET endpoints."""

import re
from datetime import datetime, timezone
from urllib.parse import quote

from app.connectors.http import ConnectorError, GetOnlyJsonClient
from app.schemas.investigation import EvidenceArtifact, EvidenceQuery, ReadOperation


_CATEGORY_METRICS = {
    "error_rate": 'sum(rate(http_requests_total{service=SERVICE,status=~"5.."}[5m]))',
    "latency": "histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket{service=SERVICE}[5m])) by (le))",
    "availability": "avg(up{service=SERVICE})",
    "capacity": "sum(process_resident_memory_bytes{service=SERVICE})",
    "data_quality": "sum(rate(data_quality_errors_total{service=SERVICE}[5m]))",
    "other": "sum(rate(http_requests_total{service=SERVICE}[5m]))",
}


class PrometheusRangeConnector:
    operation = ReadOperation.METRICS_READ
    read_only = True

    def __init__(self, client: GetOnlyJsonClient) -> None:
        self.client = client

    def execute(self, request: EvidenceQuery) -> list[EvidenceArtifact]:
        selector = '"' + request.service.replace("\\", "\\\\").replace('"', '\\"') + '"'
        query = _CATEGORY_METRICS[request.category.value].replace("SERVICE", selector)
        payload = self.client.get_json("api/v1/query_range", {
            "query": query, "start": request.start.timestamp(), "end": request.end.timestamp(),
            "step": max(1, min(60, int((request.end - request.start).total_seconds() / 100))),
        })
        if payload.get("status") != "success":
            raise ConnectorError("prometheus_query_failed")
        output = []
        for series in payload.get("data", {}).get("result", []):
            values = series.get("values", [])
            parsed = [(float(ts), float(value)) for ts, value in values if _is_float(value)]
            if not parsed:
                continue
            observed = datetime.fromtimestamp(parsed[-1][0], tz=timezone.utc)
            nums = [number for _, number in parsed]
            summary = f"{len(nums)} samples; min={min(nums):.6g}, max={max(nums):.6g}, latest={nums[-1]:.6g}"
            output.append(EvidenceArtifact(source_type="metrics", source_ref="prometheus:query_range",
                service=request.service, observed_at=observed, summary=summary))
        return output[:request.limit]


class LokiRangeConnector:
    operation = ReadOperation.LOGS_SEARCH
    read_only = True
    _secret = re.compile(r"(?i)(\b(?:token|password|secret|authorization|api[_-]?key)\b\s*[:=]\s*)([^\s,;]+)")

    def __init__(self, client: GetOnlyJsonClient) -> None:
        self.client = client

    def execute(self, request: EvidenceQuery) -> list[EvidenceArtifact]:
        labels = '{service="' + request.service.replace("\\", "\\\\").replace('"', '\\"') + '"}'
        filters = "".join(" |= " + _loki_quote(term) for term in request.search_terms)
        payload = self.client.get_json("loki/api/v1/query_range", {
            "query": labels + filters, "start": int(request.start.timestamp() * 1_000_000_000),
            "end": int(request.end.timestamp() * 1_000_000_000), "limit": request.limit,
            "direction": "backward",
        })
        if payload.get("status") != "success":
            raise ConnectorError("loki_query_failed")
        output = []
        for stream in payload.get("data", {}).get("result", []):
            for stamp, line in stream.get("values", []):
                observed = datetime.fromtimestamp(int(stamp) / 1_000_000_000, tz=timezone.utc)
                safe_line = self._secret.sub(r"\1[REDACTED]", str(line))[:400]
                output.append(EvidenceArtifact(source_type="logs", source_ref="loki:query_range",
                    service=request.service, observed_at=observed, summary=safe_line or "empty log line"))
                if len(output) >= request.limit:
                    return output
        return output


def _loki_quote(term: str) -> str:
    return '"' + term.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'


def _is_float(value: object) -> bool:
    try:
        float(value)
        return True
    except (TypeError, ValueError):
        return False
