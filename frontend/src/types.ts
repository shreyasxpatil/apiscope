export interface WindowSummary {
  total_requests: number;
  error_count: number;
  error_rate: number;
  avg_latency_ms: number;
  p50_ms: number;
  p95_ms: number;
  p99_ms: number;
}

export interface EndpointStats {
  service: string;
  method: string;
  path: string;
  summary: WindowSummary;
}

export interface TimeBucket {
  bucket_start: string;
  summary: WindowSummary;
}

export interface LatencySpike {
  service: string;
  method: string;
  path: string;
  baseline_p95_ms: number;
  recent_p95_ms: number;
  ratio: number;
  recent_requests: number;
}
