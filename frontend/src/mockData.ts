export type AlertSeverity = "Critical" | "High" | "Medium" | "Low";
export type AlertStatus = "Investigating" | "Inconclusive" | "Resolved";

export interface AlertRecord {
  id: string;
  title: string;
  service: string;
  severity: AlertSeverity;
  status: AlertStatus;
  time: string;
  source: string;
  summary: string;
}

export const alerts: AlertRecord[] = [
  {
    id: "RCA-2481",
    title: "Checkout API latency elevated",
    service: "checkout-api",
    severity: "Critical",
    status: "Investigating",
    time: "2 min ago",
    source: "Prometheus",
    summary: "p95 latency is 4.8× the 15 minute baseline, beginning at 10:42 UTC.",
  },
  {
    id: "RCA-2480",
    title: "Payment worker error rate increased",
    service: "payment-worker",
    severity: "High",
    status: "Investigating",
    time: "18 min ago",
    source: "Grafana Alerting",
    summary: "Timeouts increased after a retry queue backlog was observed.",
  },
  {
    id: "RCA-2479",
    title: "Inventory sync delayed",
    service: "inventory-sync",
    severity: "Medium",
    status: "Inconclusive",
    time: "46 min ago",
    source: "OpenTelemetry",
    summary: "Trace coverage was incomplete during the alert window.",
  },
  {
    id: "RCA-2478",
    title: "Search p95 latency above threshold",
    service: "search-service",
    severity: "High",
    status: "Resolved",
    time: "1 hr ago",
    source: "Prometheus",
    summary: "Latency returned to baseline; supporting evidence is attached to the report.",
  },
];

export const latencySeries = [
  { time: "09:45", baseline: 120, observed: 124 },
  { time: "10:00", baseline: 124, observed: 128 },
  { time: "10:15", baseline: 121, observed: 117 },
  { time: "10:30", baseline: 125, observed: 130 },
  { time: "10:45", baseline: 123, observed: 185 },
  { time: "11:00", baseline: 126, observed: 348 },
  { time: "11:15", baseline: 122, observed: 512 },
  { time: "11:30", baseline: 124, observed: 488 },
];
