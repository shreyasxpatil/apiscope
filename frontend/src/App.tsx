import { useCallback, useEffect, useState } from "react";

import {
  fetchAnomalies,
  fetchEndpoints,
  fetchServices,
  fetchSummary,
  fetchTimeseries,
} from "./api";
import { LatencyChart } from "./components/LatencyChart";
import type { EndpointStats, LatencySpike, TimeBucket, WindowSummary } from "./types";

const WINDOW_OPTIONS = [
  { label: "Last 15m", value: 15 },
  { label: "Last 1h", value: 60 },
  { label: "Last 6h", value: 360 },
  { label: "Last 24h", value: 1440 },
];

export function App() {
  const [services, setServices] = useState<string[]>([]);
  const [selectedService, setSelectedService] = useState<string>("");
  const [windowMinutes, setWindowMinutes] = useState<number>(60);
  const [summary, setSummary] = useState<WindowSummary | null>(null);
  const [endpoints, setEndpoints] = useState<EndpointStats[]>([]);
  const [timeseries, setTimeseries] = useState<TimeBucket[]>([]);
  const [anomalies, setAnomalies] = useState<LatencySpike[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    const serviceFilter = selectedService || null;
    const bucketMinutes = windowMinutes >= 360 ? 30 : 5;

    try {
      const [svcList, sum, ep, ts, spikes] = await Promise.all([
        fetchServices(),
        fetchSummary(serviceFilter, windowMinutes),
        fetchEndpoints(serviceFilter, windowMinutes),
        fetchTimeseries(serviceFilter, windowMinutes, bucketMinutes),
        fetchAnomalies(serviceFilter),
      ]);
      setServices(svcList);
      setSummary(sum);
      setEndpoints(ep);
      setTimeseries(ts);
      setAnomalies(spikes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load telemetry");
    } finally {
      setLoading(false);
    }
  }, [selectedService, windowMinutes]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  return (
    <main className="page">
      <header className="topbar">
        <div>
          <h1>apiscope</h1>
          <p className="subtitle">API latency percentiles, error rate, and anomaly tracking</p>
        </div>

        <div className="controls">
          <select
            aria-label="Filter service"
            value={selectedService}
            onChange={(e) => setSelectedService(e.target.value)}
          >
            <option value="">All services</option>
            {services.map((svc) => (
              <option key={svc} value={svc}>
                {svc}
              </option>
            ))}
          </select>

          <select
            aria-label="Time window"
            value={windowMinutes}
            onChange={(e) => setWindowMinutes(Number(e.target.value))}
          >
            {WINDOW_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>

          <button type="button" onClick={() => void loadData()} disabled={loading}>
            {loading ? "Refreshing..." : "Refresh"}
          </button>
        </div>
      </header>

      {error && <div className="banner error">API error: {error}</div>}

      {anomalies.length > 0 && (
        <section className="banner alert">
          <strong>Latency spikes detected:</strong>{" "}
          {anomalies
            .map(
              (a) =>
                `${a.service} ${a.method} ${a.path} (${a.ratio}x baseline: ${a.baseline_p95_ms}ms -> ${a.recent_p95_ms}ms)`,
            )
            .join(" | ")}
        </section>
      )}

      <section className="kpi-grid">
        <article className="card">
          <span className="kpi-label">Requests</span>
          <strong className="kpi-value">{summary?.total_requests ?? 0}</strong>
        </article>
        <article className="card">
          <span className="kpi-label">Error Rate (5xx)</span>
          <strong className="kpi-value">
            {summary ? `${(summary.error_rate * 100).toFixed(2)}%` : "0.00%"}
          </strong>
        </article>
        <article className="card">
          <span className="kpi-label">p50 Latency</span>
          <strong className="kpi-value">{summary?.p50_ms.toFixed(1) ?? "0.0"} ms</strong>
        </article>
        <article className="card">
          <span className="kpi-label">p95 / p99</span>
          <strong className="kpi-value">
            {summary ? `${summary.p95_ms.toFixed(1)} / ${summary.p99_ms.toFixed(1)} ms` : "0.0 / 0.0 ms"}
          </strong>
        </article>
      </section>

      <section className="card panel">
        <h2>Latency Trend</h2>
        <LatencyChart buckets={timeseries} />
      </section>

      <section className="card panel">
        <h2>Endpoint Breakdown</h2>
        {endpoints.length === 0 ? (
          <p className="empty-state">No endpoints recorded in this time window.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Service</th>
                  <th>Endpoint</th>
                  <th>Requests</th>
                  <th>Errors</th>
                  <th>p50 (ms)</th>
                  <th>p95 (ms)</th>
                  <th>p99 (ms)</th>
                </tr>
              </thead>
              <tbody>
                {endpoints.map((ep) => (
                  <tr key={`${ep.service}-${ep.method}-${ep.path}`}>
                    <td>{ep.service}</td>
                    <td>
                      <code>
                        {ep.method} {ep.path}
                      </code>
                    </td>
                    <td>{ep.summary.total_requests}</td>
                    <td>{ep.summary.error_count}</td>
                    <td>{ep.summary.p50_ms.toFixed(1)}</td>
                    <td>{ep.summary.p95_ms.toFixed(1)}</td>
                    <td>{ep.summary.p99_ms.toFixed(1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </main>
  );
}
