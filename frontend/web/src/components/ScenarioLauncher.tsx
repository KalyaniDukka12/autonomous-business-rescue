import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowRight, Play, Radar, RotateCcw, Zap } from "lucide-react";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { SCENARIOS } from "@/config/scenarios";
import { useResetData, useRunWorkflow, useScan, useTriggerScenario } from "@/hooks/mutations";
import { useIncidents } from "@/hooks/queries";
import type { ScenarioTriggerResult } from "@/types/api";
import { StatusBadge } from "./StatusBadge";

export function ScenarioLauncher() {
  const navigate = useNavigate();
  const trigger = useTriggerScenario();
  const run = useRunWorkflow();
  const scan = useScan();
  const reset = useResetData();
  const incidents = useIncidents();
  const [result, setResult] = useState<ScenarioTriggerResult | null>(null);
  const [selected, setSelected] = useState<string>(SCENARIOS[0].id);

  const existing = (id: string) => incidents.data?.rows.filter((r) => r.scenario_id === id) ?? [];
  const busy = trigger.isPending || run.isPending || reset.isPending;

  const launch = (id: string) => {
    setSelected(id);
    trigger.mutate(id, { onSuccess: (r) => setResult(r) });
  };

  const lead = result?.incidents[0];

  return (
    <Card>
      <CardHeader className="flex-row items-start justify-between gap-4 space-y-0">
        <div>
          <CardTitle className="flex items-center gap-2"><Zap className="h-4 w-4 text-primary" /> Demo scenario launcher</CardTitle>
          <CardDescription className="mt-1">Inject one of the five synthetic disruptions through the backend, then run the real agent workflow.</CardDescription>
        </div>
        <div className="flex shrink-0 gap-2">
          <Button variant="outline" size="sm" onClick={() => scan.mutate()} loading={scan.isPending} title="POST /incidents/scan: monitoring scores and groups detected incidents">
            <Radar /> Scan
          </Button>
          <ConfirmDialog
            title="Reset all demo data?"
            confirmLabel="Reset demo data"
            confirmVariant="destructive"
            description={
              <span>
                This calls <span className="font-mono">POST /data/reset</span>. It <strong>deletes every incident, approval, execution and audit record</strong>,
                purges all saved LangGraph workflow checkpoints, and reseeds the synthetic database. This cannot be undone.
              </span>
            }
            onConfirm={() => reset.mutateAsync().then(() => setResult(null))}
            trigger={(open) => (
              <Button variant="outline" size="sm" onClick={open} disabled={busy} className="text-red-600 hover:text-red-700">
                <RotateCcw /> Reset
              </Button>
            )}
          />
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-5">
          {SCENARIOS.map((s, i) => {
            const rows = existing(s.id);
            const active = selected === s.id;
            return (
              <button
                key={s.id}
                onClick={() => setSelected(s.id)}
                className={`group flex flex-col rounded-lg border p-3 text-left transition-all hover:border-primary/40 hover:shadow-sm ${active ? "border-primary/60 bg-accent/60 ring-1 ring-primary/20" : "bg-card"}`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-primary">Scenario {i + 1}</span>
                  {rows.length > 0 && <StatusBadge status={rows[0].status} />}
                </div>
                <p className="mt-1 text-[13px] font-semibold text-foreground">{s.name}</p>
                <p className="mt-1 line-clamp-3 text-[11px] leading-snug text-muted-foreground">{s.description}</p>
              </button>
            );
          })}
        </div>
        <div className="flex flex-col gap-3 rounded-lg border bg-slate-50/70 p-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="text-xs text-muted-foreground">
            Selected: <span className="font-semibold text-foreground">{SCENARIOS.find((s) => s.id === selected)?.name}</span>
            {existing(selected).length > 0 && <span> · already triggered ({existing(selected).map((r) => r.id).join(", ")}); triggering again returns the existing incidents.</span>}
          </div>
          <Button size="sm" onClick={() => launch(selected)} loading={trigger.isPending} disabled={busy}>
            <Zap /> Trigger scenario
          </Button>
        </div>
        {result && lead && (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50/60 p-3">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="font-semibold text-emerald-900">{result.scenario_id} triggered:</span>
              {result.incidents.map((inc) => (
                <Badge key={inc.id} variant="success" className="cursor-pointer" onClick={() => navigate(`/incidents/${inc.id}`)}>{inc.id}</Badge>
              ))}
            </div>
            <div className="mt-2 flex flex-wrap gap-2">
              <Button size="sm" variant="success" loading={run.isPending} onClick={() => run.mutate({ incidentId: lead.id }, { onSuccess: () => navigate(`/incidents/${lead.id}`) })}>
                <Play /> Run rescue workflow
              </Button>
              <Button size="sm" variant="outline" onClick={() => navigate(`/incidents/${lead.id}`)}>
                Open incident <ArrowRight />
              </Button>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
