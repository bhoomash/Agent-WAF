import * as React from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useRealtimeAuditLogs } from "@/hooks/useAuditLogs";
import { formatDateTime } from "@/lib/utils";
import type { AuditLog, Decision } from "@/types";

function decisionVariant(decision: Decision): "good" | "warning" | "critical" | "outline" {
  const d = String(decision).toLowerCase();
  if (d === "allow") return "good";
  if (d === "confirm") return "warning";
  if (d === "block") return "critical";
  return "outline";
}

function RiskBar({ score }: { score: number }) {
  const pct = Math.max(0, Math.min(100, score));
  const color =
    pct >= 70 ? "var(--viz-critical)" : pct >= 40 ? "var(--viz-warning)" : "var(--viz-good)";
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-20 overflow-hidden rounded-full bg-muted">
        <div
          className="h-full rounded-full transition-all"
          style={{ width: `${pct}%`, backgroundColor: color }}
        />
      </div>
      <span className="tabular-nums text-xs text-muted-foreground">{Math.round(pct)}</span>
    </div>
  );
}

function dedupe(base: AuditLog[], live: AuditLog[]): AuditLog[] {
  const ids = new Set(base.map((b) => b.id));
  const extra = live.filter((l) => !ids.has(l.id));
  return [...extra, ...base];
}

export default function AuditLogsPage() {
  const [page, setPage] = React.useState(1);
  const pageSize = 25;
  const { data, isLoading, isError, liveEntries, connected } = useRealtimeAuditLogs(page, pageSize);

  const rows = React.useMemo(() => dedupe(data ?? [], page === 1 ? liveEntries : []), [
    data,
    liveEntries,
    page,
  ]);

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold">Audit Logs</h1>
          <p className="text-sm text-muted-foreground">
            Every request evaluated by the firewall, with decision and computed risk score.
          </p>
        </div>
        <div className="flex items-center gap-1.5 rounded-full border border-border px-3 py-1 text-xs font-medium text-muted-foreground">
          <span
            className="h-1.5 w-1.5 rounded-full"
            style={{ backgroundColor: connected ? "var(--viz-good)" : "var(--viz-critical)" }}
          />
          {connected ? "Streaming" : "Not streaming"}
        </div>
      </div>

      <Card>
        <CardContent className="p-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Timestamp</TableHead>
                <TableHead>Agent</TableHead>
                <TableHead>Action</TableHead>
                <TableHead>Tool</TableHead>
                <TableHead>Decision</TableHead>
                <TableHead>Risk score</TableHead>
                <TableHead>Latency</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {isLoading && (
                <TableRow>
                  <TableCell colSpan={7} className="py-8 text-center text-muted-foreground">
                    Loading audit logs…
                  </TableCell>
                </TableRow>
              )}
              {isError && (
                <TableRow>
                  <TableCell colSpan={7} className="py-8 text-center text-destructive">
                    Failed to load audit logs.
                  </TableCell>
                </TableRow>
              )}
              {!isLoading && !isError && rows.length === 0 && (
                <TableRow>
                  <TableCell colSpan={7} className="py-8 text-center text-muted-foreground">
                    No audit activity recorded yet.
                  </TableCell>
                </TableRow>
              )}
              {rows.map((log) => (
                <TableRow key={log.id}>
                  <TableCell className="tabular-nums text-muted-foreground">
                    {formatDateTime(log.timestamp)}
                  </TableCell>
                  <TableCell className="font-mono text-xs">{log.agent_id}</TableCell>
                  <TableCell>{log.action}</TableCell>
                  <TableCell className="text-muted-foreground">{log.tool}</TableCell>
                  <TableCell>
                    <Badge variant={decisionVariant(log.decision)}>{log.decision}</Badge>
                  </TableCell>
                  <TableCell>
                    <RiskBar score={log.risk_score} />
                  </TableCell>
                  <TableCell className="tabular-nums text-muted-foreground">
                    {log.execution_time_ms} ms
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <div className="flex items-center justify-between">
        <p className="text-xs text-muted-foreground">Page {page}</p>
        <div className="flex gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            disabled={page === 1}
          >
            <ChevronLeft className="h-4 w-4" />
            Previous
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => setPage((p) => p + 1)}
            disabled={(data?.length ?? 0) < pageSize}
          >
            Next
            <ChevronRight className="h-4 w-4" />
          </Button>
        </div>
      </div>
    </div>
  );
}
