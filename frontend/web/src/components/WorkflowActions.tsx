import { Link } from "react-router-dom";
import { Activity, CheckSquare, Mail, Play, RotateCcw, Scale, Search } from "lucide-react";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Button } from "@/components/ui/button";
import { useRunWorkflow } from "@/hooks/mutations";

/** Run (POST /incidents/{id}/run) or restart (restart=true, confirmed) the real LangGraph workflow. */
export function WorkflowActions({ incidentId, workflow, size = "sm" }: { incidentId: string; workflow?: { exists: boolean; thread_id?: string }; size?: "sm" | "default" }) {
  const run = useRunWorkflow();
  const exists = workflow?.exists;
  return (
    <div className="flex flex-wrap gap-2">
      {!exists && (
        <Button size={size} onClick={() => run.mutate({ incidentId })} loading={run.isPending && !run.variables?.restart}>
          <Play /> Run rescue workflow
        </Button>
      )}
      {exists && (
        <ConfirmDialog
          title="Restart this workflow?"
          confirmLabel="Restart workflow"
          confirmVariant="destructive"
          description={
            <span>
              This calls <span className="font-mono">POST /incidents/{incidentId}/run?restart=true</span>. The saved LangGraph thread
              {workflow?.thread_id && <span className="font-mono"> {workflow.thread_id}</span>} is discarded, any pending approval is marked SUPERSEDED, and the agents run again up to the approval gate.
            </span>
          }
          onConfirm={() => run.mutateAsync({ incidentId, restart: true })}
          trigger={(open) => (
            <Button size={size} variant="outline" onClick={open} disabled={run.isPending}>
              <RotateCcw /> Restart workflow
            </Button>
          )}
        />
      )}
    </div>
  );
}

export function IncidentLinks({ incidentId, approvalId }: { incidentId: string; approvalId?: string | null }) {
  const links = [
    { to: `/investigation/${incidentId}`, label: "Investigation", icon: Search },
    { to: `/decision/${incidentId}`, label: "Decision", icon: Scale },
    { to: approvalId ? `/approvals/${approvalId}` : "/approvals", label: "Approval", icon: CheckSquare },
    { to: `/execution/${incidentId}`, label: "Execution", icon: Activity },
    { to: `/communications/${incidentId}`, label: "Communications", icon: Mail },
  ];
  return (
    <div className="flex flex-wrap gap-1.5">
      {links.map((l) => (
        <Button key={l.label} asChild variant="outline" size="sm">
          <Link to={l.to}><l.icon /> {l.label}</Link>
        </Button>
      ))}
    </div>
  );
}
