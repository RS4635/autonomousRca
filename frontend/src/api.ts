export interface ApiAlert {
  id: string;
  source: string;
  external_id: string;
  service: string;
  category: string;
  severity: "critical" | "high" | "medium" | "low";
  occurred_at: string;
  summary: string;
  status: "received";
}

export interface ApiInvestigation {
  id: string;
  alert_id: string;
  status: "queued" | "running" | "completed" | "inconclusive" | "failed";
  time_window_start: string;
  time_window_end: string;
  max_tool_calls: number;
  tool_call_count: number;
  created_at: string;
}

export interface CreateInvestigationResponse {
  id: string;
  alert_id: string;
  status: string;
  time_window_start: string;
  time_window_end: string;
  max_tool_calls: number;
  tool_call_count: number;
  created_at: string;
}

export interface ApiEvidence {
  id: string;
  source_type: string;
  source_ref: string;
  observed_at: string;
  summary: string;
  polarity: string;
}

export interface ApiReport {
  investigation_id: string;
  outcome: string;
  root_cause_summary: string | null;
  confidence: number | null;
  supporting_evidence: ApiEvidence[];
}

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
    this.name = "ApiError";
  }
}

function endpoint(baseUrl: string, path: string): string {
  let base: URL;
  try {
    base = new URL(baseUrl);
  } catch {
    throw new ApiError("The configured API URL is invalid.", 0);
  }
  const isLoopback = ["localhost", "127.0.0.1", "[::1]"].includes(base.hostname);
  if ((base.protocol !== "https:" && !(base.protocol === "http:" && isLoopback)) ||
      base.username || base.password || base.search || base.hash) {
    throw new ApiError("The API must use HTTPS, except for a loopback development URL.", 0);
  }
  return `${baseUrl.replace(/\/+$/, "")}${path}`;
}

async function request<T>(baseUrl: string, token: string, path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(endpoint(baseUrl, path), {
    ...init,
    headers: {
      Accept: "application/json",
      Authorization: `Bearer ${token}`,
      ...(init?.body ? { "Content-Type": "application/json" } : {}),
      ...init?.headers,
    },
  });
  if (!response.ok) {
    let message = `API request failed (${response.status})`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body.detail) message = body.detail;
    } catch {
      // Keep the status-only message if the server did not return JSON.
    }
    throw new ApiError(message, response.status);
  }
  return (await response.json()) as T;
}

export function listAlerts(baseUrl: string, token: string): Promise<ApiAlert[]> {
  return request<ApiAlert[]>(baseUrl, token, "/api/v1/alerts?limit=100&offset=0");
}

export function listInvestigations(baseUrl: string, token: string): Promise<ApiInvestigation[]> {
  return request<ApiInvestigation[]>(baseUrl, token, "/api/v1/investigations?limit=100&offset=0");
}

export function createInvestigation(
  baseUrl: string,
  token: string,
  alertId: string,
): Promise<CreateInvestigationResponse> {
  return request<CreateInvestigationResponse>(baseUrl, token, "/api/v1/investigations", {
    method: "POST",
    body: JSON.stringify({ alert_id: alertId, time_window_seconds: 3600, max_tool_calls: 10 }),
  });
}

export function getInvestigation(baseUrl: string, token: string, id: string): Promise<ApiInvestigation> {
  return request<ApiInvestigation>(baseUrl, token, `/api/v1/investigations/${encodeURIComponent(id)}`);
}

export function getEvidence(baseUrl: string, token: string, id: string): Promise<ApiEvidence[]> {
  return request<ApiEvidence[]>(baseUrl, token, `/api/v1/investigations/${encodeURIComponent(id)}/evidence`);
}

export function getReport(baseUrl: string, token: string, id: string): Promise<ApiReport> {
  return request<ApiReport>(baseUrl, token, `/api/v1/investigations/${encodeURIComponent(id)}/report`);
}
