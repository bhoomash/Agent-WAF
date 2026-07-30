import * as React from "react";
import { ChevronDown, ChevronLeft, ChevronRight, ChevronUp } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useViolations } from "@/hooks/useViolations";
import { formatDateTime } from "@/lib/utils";
import type { Severity } from "@/types";

function severityVariant(severity: Severity): "good" | "warning" | "serious" | "critical" | "outline" {
  const s = String(severity).toLowerCase();
  if (s === "low") return "good";
  if (s === "medium") return "warning";
  if (s === "high") return "serious";
  if (s === "critical") return "critical";
  return "outline";
}

export default function ViolationsPage() {
  const [page, setPage] = React.useState(1);
  const pageSize = 25;
  const { data, isLoading, isError } = useViolations(page, pageSize);
  const [expanded, setExpanded] = React.useState<Set<string>>(new Set());

  function toggle(id: string) {
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-xl font-semibold">Violations</h1>
        <p className="text-sm text-muted-foreground">
          Policy and security rule violations raised by the firewall engine.
        </p>
      </div>

      <Card>
        <CardContent className="p-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-8" />
                <TableHead>Detected</TableHead>
                <TableHead>Rule</TableHead>
                <TableHead>Type</TableHead>
                <TableHead>Severity</TableHead>
                <TableHead>Agent</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {isLoading && (
                <TableRow>
                  <TableCell colSpan={6} className="py-8 text-center text-muted-foreground">
                    Loading violations…
                  </TableCell>
                </TableRow>
              )}
              {isError && (
                <TableRow>
                  <TableCell colSpan={6} className="py-8 text-center text-destructive">
                    Failed to load violations.
                  </TableCell>
                </TableRow>
              )}
              {!isLoading && !isError && (data?.length ?? 0) === 0 && (
                <TableRow>
                  <TableCell colSpan={6} className="py-8 text-center text-muted-foreground">
                    No violations recorded.
                  </TableCell>
                </TableRow>
              )}
              {data?.map((violation) => {
                const isOpen = expanded.has(violation.id);
                return (
                  <React.Fragment key={violation.id}>
                    <TableRow
                      className="cursor-pointer"
                      onClick={() => toggle(violation.id)}
                    >
                      <TableCell>
                        {isOpen ? (
                          <ChevronUp className="h-4 w-4 text-muted-foreground" />
                        ) : (
                          <ChevronDown className="h-4 w-4 text-muted-foreground" />
                        )}
                      </TableCell>
                      <TableCell className="tabular-nums text-muted-foreground">
                        {formatDateTime(violation.created_at)}
                      </TableCell>
                      <TableCell className="font-medium text-foreground">
                        {violation.rule_name}
                      </TableCell>
                      <TableCell className="text-muted-foreground">{violation.rule_type}</TableCell>
                      <TableCell>
                        <Badge variant={severityVariant(violation.severity)}>
                          {violation.severity}
                        </Badge>
                      </TableCell>
                      <TableCell className="font-mono text-xs">{violation.agent_id}</TableCell>
                    </TableRow>
                    {isOpen && (
                      <TableRow>
                        <TableCell colSpan={6} className="bg-muted/30">
                          <pre className="max-h-64 overflow-auto rounded-md bg-muted p-3 text-xs">
                            {JSON.stringify(violation.details ?? {}, null, 2)}
                          </pre>
                          <p className="mt-2 text-xs text-muted-foreground">
                            Correlation ID:{" "}
                            <span className="font-mono">{violation.correlation_id}</span>
                          </p>
                        </TableCell>
                      </TableRow>
                    )}
                  </React.Fragment>
                );
              })}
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
