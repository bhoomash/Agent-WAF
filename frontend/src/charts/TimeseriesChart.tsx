import * as React from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { RequestTimeseriesPoint } from "@/types";
import { formatTime } from "@/lib/utils";

export interface TimeseriesChartProps {
  data: RequestTimeseriesPoint[];
  bucketMs?: number;
  height?: number;
}

interface Bucket {
  timestamp: string;
  allow: number;
  confirm: number;
  block: number;
}

function bucketize(points: RequestTimeseriesPoint[], bucketMs: number): Bucket[] {
  if (!points.length) return [];
  const buckets = new Map<number, Bucket>();
  for (const p of points) {
    const t = new Date(p.timestamp).getTime();
    if (Number.isNaN(t)) continue;
    const key = Math.floor(t / bucketMs) * bucketMs;
    let bucket = buckets.get(key);
    if (!bucket) {
      bucket = { timestamp: new Date(key).toISOString(), allow: 0, confirm: 0, block: 0 };
      buckets.set(key, bucket);
    }
    const decision = (p.decision || "").toLowerCase();
    if (decision === "allow") bucket.allow += 1;
    else if (decision === "confirm") bucket.confirm += 1;
    else if (decision === "block") bucket.block += 1;
  }
  return Array.from(buckets.values()).sort(
    (a, b) => new Date(a.timestamp).getTime() - new Date(b.timestamp).getTime()
  );
}

const SERIES = [
  { key: "allow", label: "Allowed", color: "var(--viz-good)" },
  { key: "confirm", label: "Confirmation required", color: "var(--viz-warning)" },
  { key: "block", label: "Blocked", color: "var(--viz-critical)" },
] as const;

function ChartTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-md border border-border bg-card px-3 py-2 text-xs shadow-md">
      <div className="mb-1 font-medium text-foreground">{formatTime(label)}</div>
      {payload.map((entry: any) => (
        <div key={entry.dataKey} className="flex items-center justify-between gap-4">
          <span className="flex items-center gap-1.5 text-muted-foreground">
            <span
              className="h-2 w-2 rounded-full"
              style={{ backgroundColor: entry.color }}
              aria-hidden
            />
            {SERIES.find((s) => s.key === entry.dataKey)?.label ?? entry.dataKey}
          </span>
          <span className="tabular-nums font-medium text-foreground">{entry.value}</span>
        </div>
      ))}
    </div>
  );
}

export function TimeseriesChart({ data, bucketMs = 60_000, height = 280 }: TimeseriesChartProps) {
  const buckets = React.useMemo(() => bucketize(data, bucketMs), [data, bucketMs]);

  if (!buckets.length) {
    return (
      <div
        className="flex items-center justify-center text-sm text-muted-foreground"
        style={{ height }}
      >
        No request activity yet
      </div>
    );
  }

  return (
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={buckets} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
        <defs>
          {SERIES.map((s) => (
            <linearGradient key={s.key} id={`fill-${s.key}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={s.color} stopOpacity={0.28} />
              <stop offset="100%" stopColor={s.color} stopOpacity={0.02} />
            </linearGradient>
          ))}
        </defs>
        <CartesianGrid
          strokeDasharray="0"
          vertical={false}
          stroke="var(--viz-grid)"
        />
        <XAxis
          dataKey="timestamp"
          tickFormatter={(v) => formatTime(v)}
          tick={{ fill: "var(--viz-text-muted)", fontSize: 11 }}
          axisLine={{ stroke: "var(--viz-axis)" }}
          tickLine={false}
          minTickGap={32}
        />
        <YAxis
          allowDecimals={false}
          tick={{ fill: "var(--viz-text-muted)", fontSize: 11 }}
          axisLine={false}
          tickLine={false}
          width={32}
        />
        <Tooltip content={<ChartTooltip />} />
        <Legend
          iconType="circle"
          iconSize={8}
          wrapperStyle={{ fontSize: 12, color: "var(--viz-text-secondary)" }}
          formatter={(value) => SERIES.find((s) => s.label === value)?.label ?? value}
        />
        {SERIES.map((s) => (
          <Area
            key={s.key}
            type="monotone"
            dataKey={s.key}
            name={s.label}
            stackId="decisions"
            stroke={s.color}
            strokeWidth={2}
            fill={`url(#fill-${s.key})`}
            activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--viz-surface)" }}
          />
        ))}
      </AreaChart>
    </ResponsiveContainer>
  );
}
