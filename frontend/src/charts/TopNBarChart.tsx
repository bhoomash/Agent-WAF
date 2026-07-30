import * as React from "react";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { KeyCount } from "@/types";
import { formatNumber } from "@/lib/utils";

export interface TopNBarChartProps {
  data: KeyCount[];
  color?: string;
  height?: number;
  emptyLabel?: string;
}

function ChartTooltip({ active, payload }: any) {
  if (!active || !payload?.length) return null;
  const entry = payload[0];
  return (
    <div className="rounded-md border border-border bg-card px-3 py-2 text-xs shadow-md">
      <div className="font-medium text-foreground">{entry.payload.key}</div>
      <div className="tabular-nums text-muted-foreground">{formatNumber(entry.value)} events</div>
    </div>
  );
}

export function TopNBarChart({
  data,
  color = "var(--viz-series-1)",
  height = 240,
  emptyLabel = "No data yet",
}: TopNBarChartProps) {
  const sorted = React.useMemo(
    () => [...data].sort((a, b) => b.count - a.count).slice(0, 8),
    [data]
  );

  if (!sorted.length) {
    return (
      <div
        className="flex items-center justify-center text-sm text-muted-foreground"
        style={{ height }}
      >
        {emptyLabel}
      </div>
    );
  }

  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart
        data={sorted}
        layout="vertical"
        margin={{ top: 4, right: 24, left: 8, bottom: 4 }}
        barCategoryGap={10}
      >
        <CartesianGrid horizontal={false} stroke="var(--viz-grid)" />
        <XAxis
          type="number"
          allowDecimals={false}
          tick={{ fill: "var(--viz-text-muted)", fontSize: 11 }}
          axisLine={false}
          tickLine={false}
        />
        <YAxis
          type="category"
          dataKey="key"
          width={120}
          tick={{ fill: "var(--viz-text-secondary)", fontSize: 12 }}
          axisLine={false}
          tickLine={false}
        />
        <Tooltip content={<ChartTooltip />} cursor={{ fill: "var(--viz-grid)", opacity: 0.4 }} />
        <Bar dataKey="count" radius={[0, 4, 4, 0]} maxBarSize={18}>
          {sorted.map((entry) => (
            <Cell key={entry.key} fill={color} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
