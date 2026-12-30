import type { EndpointStats, LatencySpike, TimeBucket, WindowSummary } from "./types";

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "";

async function getJson<T>(path: string, params?: Record<string, string | number>): Promise<T> {
  const url = new URL(path, window.location.origin);
  if (BASE_URL) {
    url.href = `${BASE_URL.replace(/\/$/, "")}${path}`;
  }
  if (params) {
    for (const [key, value] of Object.entries(params)) {
      url.searchParams.set(key, String(value));
    }
  }

  const response = await fetch(BASE_URL ? url.toString() : `${path}${url.search}`);
  if (!response.ok) {
    throw new Error(`Request failed (${response.status})`);
  }
  return (await response.json()) as T;
}

export async function fetchServices(): Promise<string[]> {
  const data = await getJson<{ services: string[] }>("/v1/services");
  return data.services;
}

export function fetchSummary(service: string | null, windowMinutes: number): Promise<WindowSummary> {
  const params: Record<string, string | number> = { window_minutes: windowMinutes };
  if (service) params.service = service;
  return getJson<WindowSummary>("/v1/metrics/summary", params);
}

export function fetchEndpoints(
  service: string | null,
  windowMinutes: number,
): Promise<EndpointStats[]> {
  const params: Record<string, string | number> = { window_minutes: windowMinutes };
  if (service) params.service = service;
  return getJson<EndpointStats[]>("/v1/metrics/endpoints", params);
}

export function fetchTimeseries(
  service: string | null,
  windowMinutes: number,
  bucketMinutes: number,
): Promise<TimeBucket[]> {
  const params: Record<string, string | number> = {
    window_minutes: windowMinutes,
    bucket_minutes: bucketMinutes,
  };
  if (service) params.service = service;
  return getJson<TimeBucket[]>("/v1/metrics/timeseries", params);
}

export function fetchAnomalies(service: string | null): Promise<LatencySpike[]> {
  const params: Record<string, string | number> = { recent_minutes: 15, baseline_minutes: 120 };
  if (service) params.service = service;
  return getJson<LatencySpike[]>("/v1/anomalies", params);
}
