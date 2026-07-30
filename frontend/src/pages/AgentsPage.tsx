import * as React from "react";
import { Bot, Copy, Loader2, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useAgents, useRegisterAgent } from "@/hooks/useAgents";
import { useToast } from "@/components/ui/toast";
import { formatDateTime } from "@/lib/utils";

function statusVariant(status: string): "good" | "warning" | "critical" | "outline" {
  const s = status?.toLowerCase();
  if (s === "active" || s === "healthy" || s === "approved") return "good";
  if (s === "suspended" || s === "pending" || s === "review") return "warning";
  if (s === "blocked" || s === "revoked" || s === "disabled") return "critical";
  return "outline";
}

function trustVariant(score: number): "good" | "warning" | "critical" {
  if (score >= 70) return "good";
  if (score >= 40) return "warning";
  return "critical";
}

export default function AgentsPage() {
  const { data: agents, isLoading, isError } = useAgents();
  const registerAgent = useRegisterAgent();
  const { toast } = useToast();
  const [open, setOpen] = React.useState(false);
  const [form, setForm] = React.useState({ name: "", description: "", department: "" });
  const [issuedKey, setIssuedKey] = React.useState<string | null>(null);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    try {
      const result = await registerAgent.mutateAsync({
        name: form.name,
        description: form.description || undefined,
        department: form.department || undefined,
      });
      setIssuedKey(result.api_key);
      toast({
        title: "Agent registered",
        description: `${result.name} was registered successfully.`,
        variant: "success",
      });
    } catch {
      toast({
        title: "Registration failed",
        description: "Could not register the agent. Please try again.",
        variant: "error",
      });
    }
  }

  function closeDialog(next: boolean) {
    setOpen(next);
    if (!next) {
      setForm({ name: "", description: "", department: "" });
      setIssuedKey(null);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold">Agents</h1>
          <p className="text-sm text-muted-foreground">
            Registered AI agents, their department, and current trust posture.
          </p>
        </div>
        <Dialog open={open} onOpenChange={closeDialog}>
          <DialogTrigger asChild>
            <Button>
              <Plus className="h-4 w-4" />
              Register agent
            </Button>
          </DialogTrigger>
          <DialogContent>
            {issuedKey ? (
              <>
                <DialogHeader>
                  <DialogTitle>Agent registered</DialogTitle>
                  <DialogDescription>
                    Store this API key now — it will not be shown again.
                  </DialogDescription>
                </DialogHeader>
                <div className="flex items-center gap-2 rounded-md border border-border bg-muted px-3 py-2">
                  <code className="flex-1 truncate text-sm">{issuedKey}</code>
                  <Button
                    type="button"
                    size="icon"
                    variant="ghost"
                    onClick={() => navigator.clipboard?.writeText(issuedKey)}
                    aria-label="Copy API key"
                  >
                    <Copy className="h-4 w-4" />
                  </Button>
                </div>
                <DialogFooter>
                  <Button onClick={() => closeDialog(false)}>Done</Button>
                </DialogFooter>
              </>
            ) : (
              <form onSubmit={onSubmit}>
                <DialogHeader>
                  <DialogTitle>Register a new agent</DialogTitle>
                  <DialogDescription>
                    Issues a new agent identity and API key for the WAF to authenticate.
                  </DialogDescription>
                </DialogHeader>
                <div className="flex flex-col gap-4">
                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor="agent-name">Name</Label>
                    <Input
                      id="agent-name"
                      required
                      value={form.name}
                      onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
                      placeholder="billing-assistant"
                    />
                  </div>
                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor="agent-department">Department</Label>
                    <Input
                      id="agent-department"
                      value={form.department}
                      onChange={(e) => setForm((f) => ({ ...f, department: e.target.value }))}
                      placeholder="Finance"
                    />
                  </div>
                  <div className="flex flex-col gap-1.5">
                    <Label htmlFor="agent-description">Description</Label>
                    <Input
                      id="agent-description"
                      value={form.description}
                      onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))}
                      placeholder="Handles invoice lookups and refunds"
                    />
                  </div>
                </div>
                <DialogFooter>
                  <Button type="button" variant="outline" onClick={() => closeDialog(false)}>
                    Cancel
                  </Button>
                  <Button type="submit" disabled={registerAgent.isPending}>
                    {registerAgent.isPending && <Loader2 className="h-4 w-4 animate-spin" />}
                    Register
                  </Button>
                </DialogFooter>
              </form>
            )}
          </DialogContent>
        </Dialog>
      </div>

      <Card>
        <CardContent className="p-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Agent</TableHead>
                <TableHead>Department</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Trust score</TableHead>
                <TableHead>Registered</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {isLoading && (
                <TableRow>
                  <TableCell colSpan={5} className="py-8 text-center text-muted-foreground">
                    Loading agents…
                  </TableCell>
                </TableRow>
              )}
              {isError && (
                <TableRow>
                  <TableCell colSpan={5} className="py-8 text-center text-destructive">
                    Failed to load agents.
                  </TableCell>
                </TableRow>
              )}
              {!isLoading && !isError && (agents?.length ?? 0) === 0 && (
                <TableRow>
                  <TableCell colSpan={5} className="py-8 text-center text-muted-foreground">
                    No agents registered yet.
                  </TableCell>
                </TableRow>
              )}
              {agents?.map((agent) => (
                <TableRow key={agent.id}>
                  <TableCell>
                    <div className="flex items-center gap-2">
                      <span className="flex h-8 w-8 items-center justify-center rounded-full bg-primary/10">
                        <Bot className="h-4 w-4 text-primary" />
                      </span>
                      <div>
                        <div className="font-medium text-foreground">{agent.name}</div>
                        {agent.description && (
                          <div className="text-xs text-muted-foreground">{agent.description}</div>
                        )}
                      </div>
                    </div>
                  </TableCell>
                  <TableCell>{agent.department || "—"}</TableCell>
                  <TableCell>
                    <Badge variant={statusVariant(agent.status)}>{agent.status}</Badge>
                  </TableCell>
                  <TableCell>
                    <Badge variant={trustVariant(agent.trust_score)}>
                      {agent.trust_score}/100
                    </Badge>
                  </TableCell>
                  <TableCell className="tabular-nums text-muted-foreground">
                    {formatDateTime(agent.created_at)}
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
