import { Loader2, RefreshCcw, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useReloadRules, useRules } from "@/hooks/useRules";
import { useToast } from "@/components/ui/toast";
import type { Severity } from "@/types";

function severityVariant(severity: Severity): "good" | "warning" | "serious" | "critical" | "outline" {
  const s = String(severity).toLowerCase();
  if (s === "low") return "good";
  if (s === "medium") return "warning";
  if (s === "high") return "serious";
  if (s === "critical") return "critical";
  return "outline";
}

export default function RulesPage() {
  const { data: rules, isLoading, isError } = useRules();
  const reloadRules = useReloadRules();
  const { toast } = useToast();

  async function onReload() {
    try {
      const result = await reloadRules.mutateAsync();
      toast({
        title: "Rules reloaded",
        description: `${result.rule_count} rules active — version ${result.version_hash.slice(0, 12)}`,
        variant: "success",
      });
    } catch {
      toast({
        title: "Reload failed",
        description: "Could not reload the rule set. Check the backend logs.",
        variant: "error",
      });
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold">Rules & Policies</h1>
          <p className="text-sm text-muted-foreground">
            Active detection and enforcement rules evaluated on every agent request.
          </p>
        </div>
        <Button onClick={onReload} disabled={reloadRules.isPending} variant="outline">
          {reloadRules.isPending ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            <RefreshCcw className="h-4 w-4" />
          )}
          Reload rules
        </Button>
      </div>

      <Card>
        <CardContent className="p-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Rule</TableHead>
                <TableHead>Type</TableHead>
                <TableHead>Severity</TableHead>
                <TableHead>Risk weight</TableHead>
                <TableHead>Status</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {isLoading && (
                <TableRow>
                  <TableCell colSpan={5} className="py-8 text-center text-muted-foreground">
                    Loading rules…
                  </TableCell>
                </TableRow>
              )}
              {isError && (
                <TableRow>
                  <TableCell colSpan={5} className="py-8 text-center text-destructive">
                    Failed to load rules.
                  </TableCell>
                </TableRow>
              )}
              {!isLoading && !isError && (rules?.length ?? 0) === 0 && (
                <TableRow>
                  <TableCell colSpan={5} className="py-8 text-center text-muted-foreground">
                    No rules configured.
                  </TableCell>
                </TableRow>
              )}
              {rules?.map((rule) => (
                <TableRow key={rule.id}>
                  <TableCell>
                    <div className="flex items-center gap-2">
                      <ShieldCheck className="h-4 w-4 text-muted-foreground" />
                      <div>
                        <div className="font-medium text-foreground">{rule.name}</div>
                        {rule.description && (
                          <div className="text-xs text-muted-foreground">{rule.description}</div>
                        )}
                      </div>
                    </div>
                  </TableCell>
                  <TableCell className="text-muted-foreground">{rule.rule_type}</TableCell>
                  <TableCell>
                    <Badge variant={severityVariant(rule.severity)}>{rule.severity}</Badge>
                  </TableCell>
                  <TableCell className="tabular-nums">{rule.risk_weight}</TableCell>
                  <TableCell>
                    <Badge variant={rule.is_active ? "good" : "outline"}>
                      {rule.is_active ? "Active" : "Inactive"}
                    </Badge>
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
