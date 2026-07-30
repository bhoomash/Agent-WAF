import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useSessions } from "@/hooks/useSessions";
import { formatDateTime } from "@/lib/utils";

function statusVariant(status?: string): "good" | "warning" | "critical" | "outline" {
  const s = (status ?? "").toLowerCase();
  if (s === "active" || s === "open") return "good";
  if (s === "idle" || s === "pending") return "warning";
  if (s === "closed" || s === "expired" || s === "terminated") return "critical";
  return "outline";
}

export default function SessionsPage() {
  const { data: sessions, isLoading, isError } = useSessions();

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-xl font-semibold">Sessions</h1>
        <p className="text-sm text-muted-foreground">
          Active agent and user sessions currently tracked by the firewall.
        </p>
      </div>

      <Card>
        <CardContent className="p-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Session</TableHead>
                <TableHead>Agent</TableHead>
                <TableHead>IP address</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Started</TableHead>
                <TableHead>Last active</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {isLoading && (
                <TableRow>
                  <TableCell colSpan={6} className="py-8 text-center text-muted-foreground">
                    Loading sessions…
                  </TableCell>
                </TableRow>
              )}
              {isError && (
                <TableRow>
                  <TableCell colSpan={6} className="py-8 text-center text-destructive">
                    Failed to load sessions.
                  </TableCell>
                </TableRow>
              )}
              {!isLoading && !isError && (sessions?.length ?? 0) === 0 && (
                <TableRow>
                  <TableCell colSpan={6} className="py-8 text-center text-muted-foreground">
                    No active sessions.
                  </TableCell>
                </TableRow>
              )}
              {sessions?.map((session) => (
                <TableRow key={session.id}>
                  <TableCell className="font-mono text-xs">{session.id}</TableCell>
                  <TableCell className="font-mono text-xs">{session.agent_id ?? "—"}</TableCell>
                  <TableCell className="text-muted-foreground">
                    {(session.ip_address as string) ?? "—"}
                  </TableCell>
                  <TableCell>
                    <Badge variant={statusVariant(session.status)}>
                      {session.status ?? "unknown"}
                    </Badge>
                  </TableCell>
                  <TableCell className="tabular-nums text-muted-foreground">
                    {session.started_at ? formatDateTime(session.started_at) : "—"}
                  </TableCell>
                  <TableCell className="tabular-nums text-muted-foreground">
                    {session.last_active_at ? formatDateTime(session.last_active_at) : "—"}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
