/**
 * Minimal, dependency-free SVG charts driven entirely by real data
 * passed in as props -- no fixtures, no fake series. Kept intentionally
 * simple (no animation/zoom library) so the bundle stays small and the
 * output is trivially inspectable/testable.
 */
import { toNumber } from "../../lib/format";

export interface ChartPoint {
  label: string;
  value: number;
}

const WIDTH = 640;
const HEIGHT = 220;
const PADDING = { top: 16, right: 12, bottom: 28, left: 12 };

export function LineChart({ points, valueFormatter }: { points: ChartPoint[]; valueFormatter?: (v: number) => string }) {
  if (points.length === 0) {
    return <div className="flex h-[220px] items-center justify-center text-sm text-ink-muted">No data for this period.</div>;
  }
  const values = points.map((p) => p.value);
  const max = Math.max(...values, 0);
  const min = Math.min(...values, 0);
  const range = max - min || 1;
  const innerWidth = WIDTH - PADDING.left - PADDING.right;
  const innerHeight = HEIGHT - PADDING.top - PADDING.bottom;

  const coords = points.map((p, i) => {
    const x = PADDING.left + (points.length === 1 ? innerWidth / 2 : (i / (points.length - 1)) * innerWidth);
    const y = PADDING.top + innerHeight - ((p.value - min) / range) * innerHeight;
    return { x, y, point: p };
  });

  const path = coords.map((c, i) => `${i === 0 ? "M" : "L"}${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(" ");
  const areaPath = `${path} L${coords[coords.length - 1].x.toFixed(1)},${PADDING.top + innerHeight} L${coords[0].x.toFixed(1)},${PADDING.top + innerHeight} Z`;

  const labelStep = Math.max(1, Math.ceil(points.length / 7));

  return (
    <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} className="h-[220px] w-full" role="img" aria-label="Line chart">
      <path d={areaPath} fill="var(--color-brand)" opacity="0.08" />
      <path d={path} fill="none" stroke="var(--color-brand)" strokeWidth="2" />
      {coords.map((c, i) => (
        <circle key={i} cx={c.x} cy={c.y} r="2.5" fill="var(--color-brand)">
          <title>
            {c.point.label}: {valueFormatter ? valueFormatter(c.point.value) : c.point.value}
          </title>
        </circle>
      ))}
      {coords
        .filter((_, i) => i % labelStep === 0 || i === coords.length - 1)
        .map((c, i) => (
          <text key={i} x={c.x} y={HEIGHT - 8} fontSize="10" textAnchor="middle" fill="var(--color-ink-muted)">
            {c.point.label}
          </text>
        ))}
    </svg>
  );
}

export function BarChart({ points, valueFormatter }: { points: ChartPoint[]; valueFormatter?: (v: number) => string }) {
  if (points.length === 0) {
    return <div className="flex h-[220px] items-center justify-center text-sm text-ink-muted">No data for this period.</div>;
  }
  const max = Math.max(...points.map((p) => p.value), 1);
  const innerWidth = WIDTH - PADDING.left - PADDING.right;
  const innerHeight = HEIGHT - PADDING.top - PADDING.bottom;
  const barGap = 6;
  const barWidth = Math.max(4, innerWidth / points.length - barGap);

  return (
    <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} className="h-[220px] w-full" role="img" aria-label="Bar chart">
      {points.map((p, i) => {
        const barHeight = (toNumber(p.value) / max) * innerHeight;
        const x = PADDING.left + i * (barWidth + barGap);
        const y = PADDING.top + innerHeight - barHeight;
        return (
          <g key={i}>
            <rect x={x} y={y} width={barWidth} height={Math.max(barHeight, 1)} fill="var(--color-brand)" rx="2">
              <title>
                {p.label}: {valueFormatter ? valueFormatter(p.value) : p.value}
              </title>
            </rect>
            <text
              x={x + barWidth / 2}
              y={HEIGHT - 8}
              fontSize="10"
              textAnchor="middle"
              fill="var(--color-ink-muted)"
            >
              {p.label}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
