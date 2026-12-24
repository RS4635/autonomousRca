"""Small GET-only JSON transport for trusted monitoring endpoints."""

import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class ConnectorError(RuntimeError):
    """Safe connector failure that never includes URL, headers, or response body."""


class _SameOriginRedirects(HTTPRedirectHandler):
    def __init__(self, origin: tuple[str, str, int]) -> None:
        self.origin = origin

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        port = target.port or (443 if target.scheme == "https" else 80)
        if (target.scheme, target.hostname, port) != self.origin:
            raise ConnectorError("connector_redirect_blocked")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class GetOnlyJsonClient:
    """GET-only client restricted to an HTTPS or loopback base URL."""

    def __init__(self, base_url: str, token: str | None = None, timeout: float = 5.0,
                 max_bytes: int = 2_000_000, allowed_paths: frozenset[str] = frozenset()) -> None:
        parsed = urlsplit(base_url)
        if parsed.scheme not in {"https", "http"} or not parsed.hostname:
            raise ValueError("connector URL must use HTTPS or loopback HTTP")
        if parsed.scheme == "http" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("non-loopback connectors must use HTTPS")
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("connector URL cannot contain credentials, query, or fragment")
        self.base_url = base_url.rstrip("/") + "/"
        self.token = token
        self.timeout = timeout
        self.max_bytes = max_bytes
        self.allowed_paths = allowed_paths
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        self.origin = (parsed.scheme, parsed.hostname, port)

    def get_json(self, path: str, params: dict[str, object]) -> dict:
        if path not in self.allowed_paths:
            raise ConnectorError("connector_path_not_allowlisted")
        url = urljoin(self.base_url, path) + "?" + urlencode(params, doseq=True)
        headers = {"Accept": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        request = Request(url, headers=headers, method="GET")
        opener = build_opener(_SameOriginRedirects(self.origin))
        try:
            with opener.open(request, timeout=self.timeout) as response:
                body = response.read(self.max_bytes + 1)
            if len(body) > self.max_bytes:
                raise ConnectorError("connector_response_too_large")
            value = json.loads(body)
            if not isinstance(value, dict):
                raise ConnectorError("connector_invalid_json_shape")
            return value
        except ConnectorError:
            raise
        except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
            raise ConnectorError("connector_request_failed") from exc
