import * as React from "react";
import { Card, CardContent } from "@/components/ui/card";
import { cn } from "@/lib/utils";

export interface StatTileProps {
  label: string;
  value: string | number;
  icon?: React.ReactNode;
  deltaLabel?: string;
  deltaDirection?: "up" | "down" | "flat";
  deltaGood?: boolean;
  accent?: "default" | "good" | "warning" | "critical";
}

const accentDot: Record<NonNullable<StatTileProps["accent"]>, string> = {
  default: "bg-[var(--viz-series-1)]",
  good: "bg-[var(--viz-good)]",
  warning: "bg-[var(--viz-warning)]",
  critical: "bg-[var(--viz-critical)]",
};

function formatCompact(value: string | number): string {
  if (typeof value === "string") return value;
  return new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 }).format(
    value
  );
}

export function StatTile({
  label,
  value,
  icon,
  deltaLabel,
  deltaDirection = "flat",
  deltaGood = true,
  accent = "default",
}: StatTileProps) {
  const deltaColor =
    deltaDirection === "flat"
      ? "text-muted-foreground"
      : deltaGood
        ? "text-[var(--viz-good)]"
        : "text-[var(--viz-critical)]";

  return (
    <Card>
      <CardContent className="p-4">
        <div className="flex items-center justify-between">
          <span className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
            <span className={cn("h-1.5 w-1.5 rounded-full", accentDot[accent])} aria-hidden />
            {label}
          </span>
          {icon && <span className="text-muted-foreground/70">{icon}</span>}
        </div>
        <div className="mt-2 text-2xl font-semibold text-foreground" title={String(value)}>
          {formatCompact(value)}
        </div>
        {deltaLabel && (
          <div className={cn("mt-1 text-xs font-medium", deltaColor)}>{deltaLabel}</div>
        )}
      </CardContent>
    </Card>
  );
}
