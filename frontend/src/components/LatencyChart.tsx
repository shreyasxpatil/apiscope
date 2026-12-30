import type { TimeBucket } from "../types";

interface LatencyChartProps {
  buckets: TimeBucket[];
}

export function LatencyChart({ buckets }: LatencyChartProps) {
  if (buckets.length === 0) {
    return <p className="empty-state">No time-bucket data in this window yet.</p>;
  }

  const width = 760;
  const height = 210;
  const padX = 36;
  const padY = 20;
  const innerW = width - padX * 2;
  const innerH = height - padY * 2;

  const maxP99 = Math.max(10, ...buckets.map((b) => b.summary.p99_ms));

  const buildPolyline = (pick: (b: TimeBucket) => number): string =>
    buckets
      .map((bucket, idx) => {
        const x =
          buckets.length === 1
            ? padX + innerW / 2
            : padX + (idx / (buckets.length - 1)) * innerW;
        const y = padY + innerH - (pick(bucket) / maxP99) * innerH;
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(" ");

  const p50Points = buildPolyline((b) => b.summary.p50_ms);
  const p95Points = buildPolyline((b) => b.summary.p95_ms);
  const p99Points = buildPolyline((b) => b.summary.p99_ms);

  return (
    <div className="chart-wrap">
      <div className="chart-legend">
        <span><i className="dot p50" /> p50</span>
        <span><i className="dot p95" /> p95</span>
        <span><i className="dot p99" /> p99</span>
        <span className="chart-max">peak {maxP99.toFixed(1)} ms</span>
      </div>
      <svg viewBox={`0 0 ${width} ${height}`} className="latency-svg" role="img" aria-label="Latency percentiles over time">
        <line x1={padX} y1={padY + innerH} x2={width - padX} y2={padY + innerH} className="axis" />
        <line x1={padX} y1={padY} x2={padX} y2={padY + innerH} className="axis" />
        <polyline fill="none" stroke="#38bdf8" strokeWidth="2.5" points={p50Points} />
        <polyline fill="none" stroke="#f59e0b" strokeWidth="2.5" points={p95Points} />
        <polyline fill="none" stroke="#f43f5e" strokeWidth="2.5" points={p99Points} />
      </svg>
    </div>
  );
}
