import { Database, GitCommitVertical, HardDrive, Sparkles, Timer } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useHealth } from "@/hooks/useHealth";
import { API_BASE_URL } from "@/services/api";
import { WS_BASE_URL } from "@/services/websocket";

function statusVariant(status?: string): "good" | "warning" | "critical" | "outline" {
  const s = (status ?? "").toLowerCase();
  if (["ok", "healthy", "up", "connected", "ready"].includes(s)) return "good";
  if (["degraded", "warning"].includes(s)) return "warning";
  if (["down", "error", "unhealthy", "disconnected"].includes(s)) return "critical";
  return "outline";
}

function formatUptime(seconds?: number): string {
  if (!seconds) return "—";
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor((seconds % 86400) / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  return `${days}d ${hours}h ${minutes}m`;
}

export default function SettingsPage() {
  const { data: health, isLoading, isError } = useHealth();

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-xl font-semibold">Settings</h1>
        <p className="text-sm text-muted-foreground">
          System health, connectivity, and environment configuration.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="text-sm font-medium text-foreground">System health</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            {isLoading && <p className="text-sm text-muted-foreground">Checking health…</p>}
            {isError && (
              <p className="text-sm text-destructive">
                Unable to reach the health endpoint. The API may be offline.
              </p>
            )}
            {health && (
              <>
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-2 text-sm text-muted-foreground">
                    <Sparkles className="h-4 w-4" /> Overall status
                  </span>
                  <Badge variant={statusVariant(health.status)}>{health.status}</Badge>
                </div>
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-2 text-sm text-muted-foreground">
                    <Database className="h-4 w-4" /> Database
                  </span>
                  <Badge variant={statusVariant(health.database)}>{health.database}</Badge>
                </div>
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-2 text-sm text-muted-foreground">
                    <HardDrive className="h-4 w-4" /> Redis
                  </span>
                  <Badge variant={statusVariant(health.redis)}>{health.redis}</Badge>
                </div>
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-2 text-sm text-muted-foreground">
                    <Sparkles className="h-4 w-4" /> LLM
                  </span>
                  <Badge variant={statusVariant(health.llm)}>{health.llm}</Badge>
                </div>
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-2 text-sm text-muted-foreground">
                    <Timer className="h-4 w-4" /> Uptime
                  </span>
                  <span className="tabular-nums text-sm">{formatUptime(health.uptime_seconds)}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-2 text-sm text-muted-foreground">
                    <GitCommitVertical className="h-4 w-4" /> Version / build
                  </span>
                  <span className="text-sm text-muted-foreground">
                    {health.version} ({health.build})
                  </span>
                </div>
              </>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-sm font-medium text-foreground">Environment</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-3 text-sm">
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">API base URL</span>
              <span className="font-mono text-xs">{API_BASE_URL}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">WebSocket base URL</span>
              <span className="font-mono text-xs">{WS_BASE_URL}</span>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
