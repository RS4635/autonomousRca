import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ApiError, createInvestigation, getEvidence, getInvestigation, getReport, listAlerts, listInvestigations, type ApiEvidence, type ApiInvestigation, type ApiReport } from "./api";
import { alerts as previewAlerts, latencySeries, type AlertRecord } from "./mockData";

type DashboardStatus = AlertRecord["status"] | "Received" | "Queued" | "Running" | "Completed" | "Failed";
type DashboardAlert = Omit<AlertRecord, "status"> & { status: DashboardStatus; investigationId?: string };

const navigation = [
  { label: "Overview", icon: "O" },
  { label: "Investigations", icon: "I" },
  { label: "Services", icon: "S" },
  { label: "Data sources", icon: "D" },
];

const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? "").trim();

function titleFromSummary(summary: string): string {
  const trimmed = summary.trim();
  return trimmed.length > 84 ? `${trimmed.slice(0, 81)}...` : trimmed;
}

function relativeTime(value: string): string {
  const seconds = Math.max(0, Math.floor((Date.now() - new Date(value).getTime()) / 1000));
  if (!Number.isFinite(seconds)) return "Unknown time";
  if (seconds < 60) return `${seconds}s ago`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ago`;
  return `${Math.floor(seconds / 86400)}d ago`;
}

function titleCase(value: string): string {
  return value.charAt(0).toUpperCase() + value.slice(1);
}

function App() {
  const now = new Date();
  const dateStamp = now.toLocaleDateString("en-US", {
    weekday: "long", month: "long", day: "numeric", year: "numeric", timeZone: "UTC",
  });
  const timeStamp = now.toLocaleTimeString("en-US", {
    hour: "numeric", minute: "2-digit", timeZone: "UTC",
  });
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("All alerts");
  const [selectedAlert, setSelectedAlert] = useState<DashboardAlert | null>(null);
  const [activeNav, setActiveNav] = useState("Overview");
  const [tokenInput, setTokenInput] = useState("");
  const [apiToken, setApiToken] = useState("");
  const [apiAlerts, setApiAlerts] = useState<DashboardAlert[]>([]);
  const [investigations, setInvestigations] = useState<ApiInvestigation[]>([]);
  const [apiConnected, setApiConnected] = useState(false);
  const [apiError, setApiError] = useState("");
  const [loading, setLoading] = useState(false);
  const [creatingInvestigation, setCreatingInvestigation] = useState(false);
  const [actionError, setActionError] = useState("");
  const [detailInvestigation, setDetailInvestigation] = useState<ApiInvestigation | null>(null);
  const [detailEvidence, setDetailEvidence] = useState<ApiEvidence[]>([]);
  const [detailReport, setDetailReport] = useState<ApiReport | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState("");

  const loadApiData = useCallback(async (token: string) => {
    if (!apiBaseUrl) return;
    setLoading(true);
    setApiError("");
    try {
      const [receivedAlerts, loadedInvestigations] = await Promise.all([
        listAlerts(apiBaseUrl, token),
        listInvestigations(apiBaseUrl, token),
      ]);
      const latestByAlert = new Map<string, ApiInvestigation>();
      for (const investigation of loadedInvestigations) {
        if (!latestByAlert.has(investigation.alert_id)) latestByAlert.set(investigation.alert_id, investigation);
      }
      setApiAlerts(receivedAlerts.map((alert) => {
        const latest = latestByAlert.get(alert.id);
        return {
          id: alert.id,
          title: titleFromSummary(alert.summary),
          service: alert.service,
          severity: titleCase(alert.severity) as AlertRecord["severity"],
          status: latest ? titleCase(latest.status) as DashboardStatus : "Received",
          time: relativeTime(alert.occurred_at),
          source: alert.source,
          summary: alert.summary,
          investigationId: latest?.id,
        };
      }));
      setInvestigations(loadedInvestigations);
      setApiConnected(true);
    } catch (error) {
      setApiConnected(false);
      setApiAlerts([]);
      setInvestigations([]);
      if (error instanceof ApiError && error.status === 401) {
        setApiError("That token was not accepted. Check the token and try again.");
      } else if (error instanceof ApiError && error.status === 403) {
        setApiError("The token cannot read the dashboard. Use the read or operator API token.");
      } else if (error instanceof ApiError && error.status === 503) {
        setApiError("The API role is not configured. Set API_READ_TOKEN or API_OPERATOR_TOKEN on the backend.");
      } else {
        setApiError(error instanceof Error ? error.message : "Unable to load data from the API.");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (apiToken) void loadApiData(apiToken);
  }, [apiToken, loadApiData]);

  useEffect(() => {
    const investigationId = selectedAlert?.investigationId;
    if (!apiBaseUrl || !apiToken || !investigationId) {
      setDetailInvestigation(null);
      setDetailEvidence([]);
      setDetailReport(null);
      setDetailError("");
      return;
    }
    let current = true;
    setDetailLoading(true);
    setDetailError("");
    void Promise.all([
      getInvestigation(apiBaseUrl, apiToken, investigationId),
      getEvidence(apiBaseUrl, apiToken, investigationId),
      getReport(apiBaseUrl, apiToken, investigationId).catch((error: unknown) => {
        if (error instanceof ApiError && error.status === 404) return null;
        throw error;
      }),
    ]).then(([investigation, evidence, report]) => {
      if (!current) return;
      setDetailInvestigation(investigation);
      setDetailEvidence(evidence);
      setDetailReport(report);
    }).catch((error: unknown) => {
      if (!current) return;
      setDetailError(error instanceof Error ? error.message : "Unable to load investigation details.");
    }).finally(() => {
      if (current) setDetailLoading(false);
    });
    return () => { current = false; };
  }, [apiToken, selectedAlert?.investigationId]);

  const usingApi = Boolean(apiBaseUrl);
  const displayedAlerts = usingApi ? apiAlerts : previewAlerts;
  const visibleAlerts = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    return displayedAlerts.filter((alert) => {
      const matchesQuery = !normalized ||
        `${alert.id} ${alert.title} ${alert.service} ${alert.source}`.toLowerCase().includes(normalized);
      const matchesStatus = statusFilter === "All alerts" || alert.status === statusFilter;
      return matchesQuery && matchesStatus;
    });
  }, [displayedAlerts, query, statusFilter]);
  const statusOptions = [...new Set(displayedAlerts.map((alert) => alert.status))];
  const activeInvestigationCount = investigations.filter((item) => item.status === "queued" || item.status === "running").length;
  const criticalAlertCount = apiAlerts.filter((alert) => alert.severity === "Critical").length;
  const completedCount = investigations.filter((item) => item.status === "completed").length;
  const inconclusiveCount = investigations.filter((item) => item.status === "inconclusive").length;
  const inProgressCount = investigations.filter((item) => item.status === "queued" || item.status === "running").length;
  const totalInvestigations = investigations.length;
  const completedPercent = totalInvestigations ? Math.round((completedCount / totalInvestigations) * 100) : 0;
  const donutStyle = usingApi
    ? { background: `conic-gradient(var(--green) 0 ${completedPercent}%, var(--amber) ${completedPercent}% ${completedPercent + (totalInvestigations ? Math.round((inconclusiveCount / totalInvestigations) * 100) : 0)}%, var(--blue) ${completedPercent + (totalInvestigations ? Math.round((inconclusiveCount / totalInvestigations) * 100) : 0)}% 100%)` }
    : undefined;

  function connectApi(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const value = tokenInput.trim();
    if (!value) return;
    setApiError("");
    setApiToken(value);
  }

  async function refreshData() {
    if (apiToken) {
      await loadApiData(apiToken);
    } else {
      setQuery("");
      setStatusFilter("All alerts");
    }
  }

  async function startInvestigation() {
    if (!apiToken || !apiBaseUrl || !selectedAlert) return;
    setCreatingInvestigation(true);
    setActionError("");
    try {
      const created = await createInvestigation(apiBaseUrl, apiToken, selectedAlert.id);
      await loadApiData(apiToken);
      setSelectedAlert((current) => current ? { ...current, status: "Queued", investigationId: created.id } : current);
    } catch (error) {
      if (error instanceof ApiError && error.status === 403) {
        setActionError("Starting an investigation requires the operator API token.");
      } else {
        setActionError(error instanceof Error ? error.message : "Unable to start this investigation.");
      }
    } finally {
      setCreatingInvestigation(false);
    }
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#overview" aria-label="RCA home">
          <span className="brand-mark">r</span><span className="brand-name">rootcause<span>.</span></span>
        </a>
        <div className="workspace-switcher">
          <div className="workspace-avatar">A</div>
          <div className="workspace-copy"><strong>RCA workspace</strong><span>{usingApi ? "Connected API" : "Preview workspace"}</span></div>
          <span className="chevron">v</span>
        </div>
        <div className="nav-label">WORKSPACE</div>
        <nav className="main-nav" aria-label="Main navigation">
          {navigation.map((item) => (
            <button className={`nav-item ${activeNav === item.label ? "active" : ""}`} key={item.label} onClick={() => setActiveNav(item.label)}>
              <span className="nav-icon" aria-hidden="true">{item.icon}</span>{item.label}
              {item.label === "Investigations" && <span className="nav-count">{usingApi ? investigations.length : 8}</span>}
            </button>
          ))}
        </nav>
        <div className="nav-label sources-label">{usingApi ? "SOURCE CATEGORIES" : "SAMPLE SOURCES"}</div>
        <div className="source-link"><span className="source-dot prometheus-dot">M</span><span>{usingApi ? "Metrics" : "Prometheus"}</span>{!usingApi && <span className="connected-dot" />}</div>
        <div className="source-link"><span className="source-dot grafana-dot">L</span><span>{usingApi ? "Logs" : "Grafana Loki"}</span>{!usingApi && <span className="connected-dot" />}</div>
        <div className="source-link"><span className="source-dot otel-dot">T</span><span>{usingApi ? "Traces" : "Traces / MCP"}</span>{!usingApi && <span className="connected-dot" />}</div>
        <div className="sidebar-bottom">
          <div className="readonly-card"><span className="lock-icon">R</span><div><strong>Read-only sources</strong><span>Investigation boundary</span></div><span className="status-check">OK</span></div>
          <div className="profile-button"><span className="profile-avatar">RC</span><span className="profile-copy"><strong>RCA dashboard</strong><span>API token session</span></span></div>
        </div>
      </aside>

      <main className="main-content" id="overview">
        <header className="topbar">
          <div className="breadcrumbs"><span>Workspace</span><span className="crumb-slash">/</span><strong>{activeNav}</strong></div>
          <div className="topbar-actions">
            <span className={`environment-pill ${usingApi ? "" : "preview-pill"}`}><i />{usingApi ? (apiConnected ? "API connected" : "API configured") : "Preview mode"}</span>
            <button className="icon-button help-button" aria-label="Help">?</button>
            <span className="topbar-avatar">RC</span>
          </div>
        </header>

        <div className="dashboard-content">
          <section className="page-heading">
            <div><div className="eyebrow">{dateStamp.toUpperCase()} <span>·</span> {timeStamp} UTC</div><h1>Root cause overview</h1><p>{usingApi ? "Alert and investigation status from the connected RCA API." : "Preview of the investigation workspace."}</p></div>
            <button className="outline-button" onClick={() => void refreshData()} disabled={loading}><span className="refresh-icon">↻</span>{loading ? "Loading..." : "Refresh data"}</button>
          </section>

          {!usingApi && <div className="demo-banner"><span className="demo-icon">i</span><span><strong>Preview data</strong> — This dashboard is showing sample alerts and charts. Set <code>VITE_API_BASE_URL</code> to connect to the FastAPI backend.</span></div>}
          {usingApi && !apiConnected && <form className="connection-banner" onSubmit={connectApi}>
            <div className="connection-copy"><strong>Connect to the RCA API</strong><span>Enter an API read token. The token is kept in page memory only.</span>{apiError && <span className="connection-error" role="alert">{apiError}</span>}</div>
            <label className="token-label">Bearer token<input type="password" autoComplete="off" value={tokenInput} onChange={(event) => setTokenInput(event.target.value)} placeholder="API read token" /></label>
            <button className="modal-primary connect-button" type="submit" disabled={!tokenInput.trim() || loading}>{loading ? "Connecting..." : "Connect"}</button>
          </form>}
          {usingApi && apiConnected && <div className="connection-banner connected-banner"><span><strong>API data connected.</strong> Monitoring charts are not included in the current API response.</span><button className="text-button" onClick={() => { setApiToken(""); setTokenInput(""); setApiAlerts([]); setInvestigations([]); setApiConnected(false); setSelectedAlert(null); setActionError(""); }}>Disconnect</button></div>}

          <section className="metrics-grid" aria-label="Investigation summary">
            {usingApi ? <>
              <MetricCard label="Active investigations" value={String(activeInvestigationCount).padStart(2, "0")} trend="Queued or running" icon="I" tone="blue" detail="from API" />
              <MetricCard label="Critical alerts" value={String(criticalAlertCount).padStart(2, "0")} trend="Current alerts" icon="!" tone="red" detail="from API" />
              <MetricCard label="Avg. time to insight" value="N/A" trend="Not exposed" icon="T" tone="green" detail="by the current API" />
              <MetricCard label="Evidence coverage" value="N/A" trend="Not exposed" icon="E" tone="purple" detail="by the current API" />
            </> : <>
              <MetricCard label="Active investigations" value="08" trend="2 new today" icon="I" tone="blue" detail="sample data" />
              <MetricCard label="Critical alerts" value="03" trend="1 needs attention" icon="!" tone="red" detail="sample data" />
              <MetricCard label="Avg. time to insight" value="4.2m" trend="18% lower" icon="T" tone="green" detail="sample data" />
              <MetricCard label="Evidence coverage" value="87%" trend="6% higher" icon="E" tone="purple" detail="sample data" />
            </>}
          </section>

          <section className="overview-grid">
            <article className="panel trend-panel">
              <div className="panel-heading"><div><h2>Service health</h2><p>{usingApi ? "Metric series unavailable through this API" : "Checkout API · p95 latency (sample)"}</p></div>{!usingApi && <button className="select-button">Last 2 hours <span>v</span></button>}</div>
              {!usingApi ? <>
                <div className="chart-legend"><span><i className="legend-observed" />Observed</span><span><i className="legend-baseline" />Baseline</span><span className="chart-unit">Latency (ms)</span></div>
                <div className="chart-wrap"><ResponsiveContainer width="100%" height="100%"><AreaChart data={latencySeries} margin={{ top: 8, right: 8, bottom: 0, left: -17 }}>
                  <defs><linearGradient id="observedFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#ef6c55" stopOpacity={0.17} /><stop offset="95%" stopColor="#ef6c55" stopOpacity={0.01} /></linearGradient></defs>
                  <CartesianGrid stroke="#edf0f4" strokeDasharray="3 5" vertical={false} />
                  <XAxis dataKey="time" tick={{ fill: "#98a1ae", fontSize: 11 }} tickLine={false} axisLine={false} dy={9} />
                  <YAxis tick={{ fill: "#98a1ae", fontSize: 11 }} tickLine={false} axisLine={false} ticks={[0, 150, 300, 450, 600]} />
                  <Tooltip contentStyle={{ border: "1px solid #e8ebef", borderRadius: 9, boxShadow: "0 8px 24px #17243b14", fontSize: 12 }} formatter={(value, name) => [`${value} ms`, name === "observed" ? "Observed" : "Baseline"]} />
                  <Area type="monotone" dataKey="baseline" stroke="#9ca8b8" strokeWidth={1.5} strokeDasharray="4 5" fill="transparent" dot={false} activeDot={{ r: 3 }} />
                  <Area type="monotone" dataKey="observed" stroke="#e96c56" strokeWidth={2} fill="url(#observedFill)" dot={false} activeDot={{ r: 4, fill: "#e96c56", stroke: "#fff", strokeWidth: 2 }} />
                </AreaChart></ResponsiveContainer></div>
                <div className="chart-footnote"><span className="anomaly-bullet" />Sample anomaly detected at <strong>10:42 AM UTC</strong></div>
              </> : <div className="live-chart-placeholder">The backend currently exposes alert and investigation records only. No live metric series is shown here.</div>}
            </article>

            <article className="panel breakdown-panel">
              <div className="panel-heading"><div><h2>Investigation outcomes</h2><p>{usingApi ? "Current API records" : "Sample, last 7 days"}</p></div></div>
              <div className="outcome-summary"><div className="donut" style={donutStyle} aria-label={usingApi ? `${totalInvestigations} investigations` : "72 percent confirmed root cause"}><div><strong>{usingApi ? totalInvestigations : "72%"}</strong><span>{usingApi ? "total" : "confirmed"}</span></div></div>
                <div className="outcome-legend">{usingApi ? <><OutcomeLine color="var(--green)" label="Completed" value={completedCount} /><OutcomeLine color="var(--amber)" label="Inconclusive" value={inconclusiveCount} /><OutcomeLine color="var(--blue)" label="In progress" value={inProgressCount} /></> : <><OutcomeLine color="var(--green)" label="Root cause found" value={18} /><OutcomeLine color="var(--amber)" label="Inconclusive" value={5} /><OutcomeLine color="var(--blue)" label="In progress" value={2} /></>}</div></div>
              <div className="outcome-note"><span className="sparkle">i</span><span><strong>{usingApi ? "Outcome counts reflect API status" : "Preview summary"}</strong><small>{usingApi ? "A completed workflow is not labelled as a confirmed cause." : "This panel contains sample values."}</small></span></div>
            </article>
          </section>

          <section className="panel alerts-panel">
            <div className="alerts-heading"><div><div className="heading-title"><h2>Recent alerts</h2><span className={`live-label ${usingApi ? "api-label" : ""}`}><i />{usingApi ? (apiConnected ? "API" : "WAITING") : "SAMPLE"}</span></div><p>{usingApi ? "Alerts returned by the configured API" : "Sample signals for the dashboard preview"}</p></div></div>
            <div className="table-toolbar"><label className="search-box"><span>Q</span><input aria-label="Search alerts" placeholder="Search alerts or services..." value={query} onChange={(event) => setQuery(event.target.value)} /><kbd>/</kbd></label><label className="filter-select"><span className="filter-icon">F</span><select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)} aria-label="Filter alerts by status"><option>All alerts</option>{statusOptions.map((option) => <option key={option}>{option}</option>)}</select><span className="select-chevron">v</span></label></div>
            <div className="table-scroll"><table><thead><tr><th>ALERT</th><th>SERVICE</th><th>SEVERITY</th><th>STATUS</th><th>DETECTED</th><th /></tr></thead><tbody>
              {visibleAlerts.map((alert) => <tr key={alert.id} onClick={() => { setSelectedAlert(alert); setActionError(""); }} tabIndex={0} onKeyDown={(event) => { if (event.key === "Enter") setSelectedAlert(alert); }}>
                <td><div className="alert-cell"><span className={`severity-marker ${alert.severity.toLowerCase()}`} /><div><strong>{alert.title}</strong><small>{alert.id} <span>·</span> {alert.source}</small></div></div></td>
                <td><span className="service-name">{alert.service}</span></td><td><SeverityBadge severity={alert.severity} /></td><td><StatusBadge status={alert.status} /></td><td className="time-cell">{alert.time}</td><td className="row-arrow">↗</td>
              </tr>)}
              {visibleAlerts.length === 0 && <tr><td colSpan={6} className="empty-state">{usingApi && !apiConnected ? "Connect to the API to load alerts." : "No alerts match these filters."}</td></tr>}
            </tbody></table></div>
            <div className="table-footer"><span>Showing <strong>{visibleAlerts.length}</strong> of <strong>{displayedAlerts.length}</strong> {usingApi ? "API alerts" : "sample alerts"}</span></div>
          </section>
          <footer className="dashboard-footer"><span><i />{usingApi ? (apiConnected ? "API data loaded" : "API not connected") : "Preview mode"}</span><span>{usingApi ? `${apiAlerts.length} alerts · ${investigations.length} investigations` : "Sample data only"}<span className="footer-dot"> · </span>Read-only investigation sources</span></footer>
        </div>
      </main>

      {selectedAlert && <div className="modal-backdrop" onClick={() => setSelectedAlert(null)}><section className="alert-modal" role="dialog" aria-modal="true" aria-labelledby="modal-title" onClick={(event) => event.stopPropagation()}>
        <button className="modal-close" onClick={() => setSelectedAlert(null)} aria-label="Close alert details">×</button>
        <div className="modal-kicker">{selectedAlert.id} <span>·</span> {selectedAlert.source}</div><h2 id="modal-title">{selectedAlert.title}</h2>
        <div className="modal-tags"><SeverityBadge severity={selectedAlert.severity} /><StatusBadge status={selectedAlert.status} /></div>
        <p>{selectedAlert.summary}</p><div className="modal-detail"><span>Service</span><strong>{selectedAlert.service}</strong></div><div className="modal-detail"><span>Detected</span><strong>{selectedAlert.time}</strong></div>
          {selectedAlert.investigationId && <>
          <div className="modal-detail"><span>Investigation ID</span><strong className="id-value">{selectedAlert.investigationId}</strong></div>
          {detailLoading && <div className="investigation-detail-state">Loading investigation, evidence, and report...</div>}
          {detailError && <div className="connection-error action-error" role="alert">{detailError}</div>}
          {detailInvestigation && <div className="modal-detail"><span>Workflow</span><strong>{titleCase(detailInvestigation.status)} · {detailInvestigation.tool_call_count}/{detailInvestigation.max_tool_calls} calls</strong></div>}
          {detailInvestigation?.status === "queued" && <div className="investigation-detail-state">This record is queued. The backend does not yet have a worker to run it.</div>}
          {!detailLoading && !detailError && detailInvestigation && <div className="evidence-summary"><strong>Evidence ({detailEvidence.length})</strong>{detailEvidence.length ? detailEvidence.slice(0, 4).map((item) => <div className="evidence-item" key={item.id}><span>{item.source_type} · {titleCase(item.polarity)}</span><small>{item.source_ref}</small><p>{item.summary}</p></div>) : <span>No evidence returned for this investigation.</span>}</div>}
          {detailInvestigation && (detailReport ? <div className="report-summary"><strong>Report: {titleCase(detailReport.outcome)}</strong><p>{detailReport.root_cause_summary ?? "No root cause summary was returned."}</p>{detailReport.confidence !== null && <span>Confidence: {Math.round(detailReport.confidence * 100)}%</span>}</div> : !detailLoading && <div className="investigation-detail-state">No report is available yet.</div>)}
        </>}
        <div className="modal-readonly">Read-only connector access is enforced by the backend.</div>
        {actionError && <div className="connection-error action-error" role="alert">{actionError}</div>}
        {usingApi && apiConnected && !selectedAlert.investigationId && <button className="modal-primary" onClick={() => void startInvestigation()} disabled={creatingInvestigation}>{creatingInvestigation ? "Starting..." : "Start investigation"}<span>→</span></button>}
        {selectedAlert.investigationId && <button className="modal-primary" onClick={() => setSelectedAlert(null)}>Close details<span>→</span></button>}
        {!usingApi && <button className="modal-primary" onClick={() => setSelectedAlert(null)}>Preview alert<span>→</span></button>}
      </section></div>}
    </div>
  );
}

function MetricCard({ label, value, trend, detail, icon, tone }: { label: string; value: string; trend: string; detail: string; icon: string; tone: string }) {
  return <article className="metric-card"><div className={`metric-icon ${tone}`}>{icon}</div><div className="metric-label">{label}</div><div className="metric-value">{value}</div><div className="metric-foot"><strong className={tone}>{trend}</strong><span>{detail}</span></div></article>;
}

function OutcomeLine({ color, label, value }: { color: string; label: string; value: number }) {
  return <div className="outcome-line"><i style={{ backgroundColor: color }} /><span>{label}</span><strong>{value}</strong></div>;
}

function SeverityBadge({ severity }: { severity: AlertRecord["severity"] }) {
  return <span className={`severity-badge ${severity.toLowerCase()}`}><i />{severity}</span>;
}

function StatusBadge({ status }: { status: DashboardStatus }) {
  const statusClass = status.toLowerCase().replaceAll(" ", "-");
  return <span className={`status-badge ${statusClass}`}><i />{status}</span>;
}

export default App;
