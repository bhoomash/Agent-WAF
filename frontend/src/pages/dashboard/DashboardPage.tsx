import {
  Activity,
  AlertTriangle,
  Ban,
  CheckCircle2,
  Gauge,
  HelpCircle,
  ShieldAlert,
  Timer,
  Users,
  Zap,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { StatTile } from "@/charts/StatTile";
import { TimeseriesChart } from "@/charts/TimeseriesChart";
import { TopNBarChart } from "@/charts/TopNBarChart";
import { useRealtimeDashboard } from "@/hooks/useDashboard";
import { formatNumber } from "@/lib/utils";

export default function DashboardPage() {
  const { data, isLoading, isError, connected, liveTimeseries } = useRealtimeDashboard();

  const summary = data?.summary;

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold">Security Dashboard</h1>
          <p className="text-sm text-muted-foreground">
            Live traffic, policy decisions, and threat activity across all registered agents.
          </p>
        </div>
        <div className="flex items-center gap-1.5 rounded-full border border-border px-3 py-1 text-xs font-medium">
          <span
            className="h-1.5 w-1.5 rounded-full"
            style={{ backgroundColor: connected ? "var(--viz-good)" : "var(--viz-critical)" }}
          />
          {connected ? "Realtime connected" : "Reconnecting…"}
        </div>
      </div>

      {isError && (
        <div className="rounded-md border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive">
          Failed to load dashboard data. Check that the backend API is reachable.
        </div>
      )}

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        <StatTile
          label="Total requests"
          value={isLoading ? "…" : formatNumber(summary?.total_requests ?? 0)}
          icon={<Activity className="h-4 w-4" />}
        />
        <StatTile
          label="Allowed"
          value={isLoading ? "…" : formatNumber(summary?.allowed ?? 0)}
          icon={<CheckCircle2 className="h-4 w-4" />}
          accent="good"
        />
        <StatTile
          label="Blocked"
          value={isLoading ? "…" : formatNumber(summary?.blocked ?? 0)}
          icon={<Ban className="h-4 w-4" />}
          accent="critical"
        />
        <StatTile
          label="Confirmations required"
          value={isLoading ? "…" : formatNumber(summary?.confirmations_required ?? 0)}
          icon={<HelpCircle className="h-4 w-4" />}
          accent="warning"
        />
        <StatTile
          label="Threats detected"
          value={isLoading ? "…" : formatNumber(summary?.threats_detected ?? 0)}
          icon={<ShieldAlert className="h-4 w-4" />}
          accent="critical"
        />
        <StatTile
          label="Rate limit violations"
          value={isLoading ? "…" : formatNumber(summary?.rate_limit_violations ?? 0)}
          icon={<Gauge className="h-4 w-4" />}
          accent="warning"
        />
        <StatTile
          label="Injection attempts"
          value={isLoading ? "…" : formatNumber(summary?.injection_attempts ?? 0)}
          icon={<AlertTriangle className="h-4 w-4" />}
          accent="critical"
        />
        <StatTile
          label="Avg response time"
          value={isLoading ? "…" : `${Math.round(summary?.average_response_time_ms ?? 0)} ms`}
          icon={<Timer className="h-4 w-4" />}
        />
        <StatTile
          label="Active sessions"
          value={isLoading ? "…" : formatNumber(summary?.active_sessions ?? 0)}
          icon={<Users className="h-4 w-4" />}
        />
        <StatTile
          label="Policy hits"
          value={isLoading ? "…" : formatNumber(summary?.policy_hits ?? 0)}
          icon={<Zap className="h-4 w-4" />}
        />
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-sm font-medium text-foreground">
            Requests over time by decision
          </CardTitle>
        </CardHeader>
        <CardContent>
          <TimeseriesChart data={liveTimeseries} />
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle className="text-sm font-medium text-foreground">Top agents</CardTitle>
          </CardHeader>
          <CardContent>
            <TopNBarChart data={data?.top_agents ?? []} color="var(--viz-series-1)" />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle className="text-sm font-medium text-foreground">Top tools</CardTitle>
          </CardHeader>
          <CardContent>
            <TopNBarChart data={data?.top_tools ?? []} color="var(--viz-series-3)" />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle className="text-sm font-medium text-foreground">Top violations</CardTitle>
          </CardHeader>
          <CardContent>
            <TopNBarChart data={data?.top_violations ?? []} color="var(--viz-critical)" />
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
