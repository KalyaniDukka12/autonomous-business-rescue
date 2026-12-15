import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { FlaskConical, Info, Play, Plus, Trash2 } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { errorMessage } from "@/api/client";
import { Alert } from "@/components/Alert";
import { axisProps, gridProps, tooltipStyle } from "@/components/chartTheme";
import { KeyValue, KeyValueGrid } from "@/components/KeyValue";
import { PageHeader } from "@/components/PageHeader";
import { CardSkeleton, ErrorState } from "@/components/States";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { NAV_ITEMS } from "@/config/navigation";
import { useWhatIf } from "@/hooks/mutations";
import { useTable } from "@/hooks/queries";
import { compactMoney, money, num } from "@/lib/format";
import type { WhatIfRequest, WhatIfResult } from "@/types/api";

const MAX_SETS = 3;
const LABELS = ["A", "B", "C"];

// Mirrors the backend WhatIfRequest contract (non-negative integers / numbers).
const schema = z.object({
  product_id: z.string().min(1, "Select a product"),
  supplier_id: z.string().optional(),
  shortage_quantity: z.coerce.number().int("Whole units").min(0, "Must be ≥ 0"),
  warehouse_transfer_quantity: z.coerce.number().int("Whole units").min(0, "Must be ≥ 0"),
  delay_days: z.coerce.number().int("Whole days").min(0, "Must be ≥ 0"),
  split_quantity: z.coerce.number().int("Whole units").min(0, "Must be ≥ 0"),
  sla_penalty_per_day: z.coerce.number().min(0, "Must be ≥ 0"),
});
type FormValues = z.infer<typeof schema>;

interface SetState { key: number; result?: WhatIfResult; request?: WhatIfRequest }

export default function WhatIfPage() {
  const products = useTable("products");
  const suppliers = useTable("suppliers");
  const catalog = useTable("supplier_products");
  const [sets, setSets] = useState<SetState[]>([{ key: 1 }]);
  const [nextKey, setNextKey] = useState(2);

  const loading = products.isLoading || suppliers.isLoading || catalog.isLoading;
  const error = products.error || suppliers.error || catalog.error;
  const results = sets.map((s, i) => ({ label: `Set ${LABELS[i]}`, result: s.result })).filter((r) => r.result) as { label: string; result: WhatIfResult }[];

  return (
    <div className="space-y-4">
      <PageHeader title="What-if Analysis" description={NAV_ITEMS[9].description} />
      <Alert tone="info" title="What this comparison is, and is not">
        Each input set is sent to <span className="font-mono">POST /simulation/what-if</span>, which returns <strong>one deterministic cost comparison</strong>: rescue cost (supplier + transfer) versus SLA penalty exposure for those inputs.
        It does not generate or rank recovery strategies, predict delays or make a recommendation. Use the Decision Center for the agent's scored options.
      </Alert>

      {loading ? <CardSkeleton rows={6} /> : error ? <ErrorState error={error} onRetry={() => { products.refetch(); suppliers.refetch(); catalog.refetch(); }} /> : (
        <>
          <div className="grid gap-4 lg:grid-cols-2 2xl:grid-cols-3">
            {sets.map((s, i) => (
              <InputSet
                key={s.key}
                label={LABELS[i]}
                products={products.data ?? []}
                suppliers={suppliers.data ?? []}
                catalog={catalog.data ?? []}
                result={s.result}
                canRemove={sets.length > 1}
                onRemove={() => setSets((all) => all.filter((x) => x.key !== s.key))}
                onResult={(request, result) => setSets((all) => all.map((x) => (x.key === s.key ? { ...x, request, result } : x)))}
              />
            ))}
            {sets.length < MAX_SETS && (
              <button onClick={() => { setSets((all) => [...all, { key: nextKey }]); setNextKey((k) => k + 1); }}
                className="flex min-h-[200px] flex-col items-center justify-center gap-2 rounded-lg border-2 border-dashed text-sm text-muted-foreground transition hover:border-primary/40 hover:text-primary">
                <Plus className="h-5 w-5" /> Add input set ({sets.length}/{MAX_SETS})
              </button>
            )}
          </div>

          {results.length > 0 && (
            <Card>
              <CardHeader><CardTitle>Side-by-side cost comparison</CardTitle><CardDescription>Values returned by the backend for each input set. No ranking is implied.</CardDescription></CardHeader>
              <CardContent className="grid gap-6 xl:grid-cols-[1.2fr_1fr]">
                <ResponsiveContainer width="100%" height={260}>
                  <BarChart data={results.map((r) => ({ name: r.label, supplier: r.result.supplier_cost, transfer: r.result.transfer_cost, exposure: r.result.sla_penalty_exposure }))} margin={{ left: 0, right: 8 }}>
                    <CartesianGrid {...gridProps} />
                    <XAxis dataKey="name" {...axisProps} />
                    <YAxis tickFormatter={(v) => compactMoney(v)} {...axisProps} width={60} />
                    <Tooltip {...tooltipStyle} formatter={(v: number) => money(v)} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar isAnimationActive={false} dataKey="supplier" name="Supplier cost" stackId="rescue" fill="#2563eb" maxBarSize={44} />
                    <Bar isAnimationActive={false} dataKey="transfer" name="Transfer cost" stackId="rescue" fill="#0d9488" radius={[4, 4, 0, 0]} maxBarSize={44} />
                    <Bar isAnimationActive={false} dataKey="exposure" name="SLA penalty exposure" fill="#f59e0b" radius={[4, 4, 0, 0]} maxBarSize={44} />
                  </BarChart>
                </ResponsiveContainer>
                <div className="overflow-x-auto">
                  <table className="w-full text-xs">
                    <thead><tr className="border-b text-left text-[11px] uppercase tracking-wide text-muted-foreground"><th className="py-2 pr-3">Metric</th>{results.map((r) => <th key={r.label} className="py-2 pr-3 text-right">{r.label}</th>)}</tr></thead>
                    <tbody className="tabular">
                      {([
                        ["Product", (r) => r.product_id],
                        ["Supplier", (r) => r.supplier_id ?? "None"],
                        ["Shortage", (r) => num(r.shortage_quantity)],
                        ["Supplier qty", (r) => num(r.supplier_quantity)],
                        ["Transfer qty", (r) => num(r.transfer_quantity)],
                        ["Split qty", (r) => num(r.split_quantity)],
                        ["Supplier lead time", (r) => (r.supplier_lead_days !== null ? `${r.supplier_lead_days} d` : "—")],
                        ["Capacity sufficient", (r) => (r.supplier_capacity_sufficient ? "Yes" : "No")],
                        ["Supplier cost", (r) => money(r.supplier_cost)],
                        ["Transfer cost", (r) => money(r.transfer_cost)],
                        ["Total rescue cost", (r) => money(r.total_rescue_cost)],
                        ["SLA penalty exposure", (r) => money(r.sla_penalty_exposure)],
                        ["Expedite beats penalty", (r) => (r.expedite_beats_penalty ? "Yes" : "No")],
                      ] as [string, (r: WhatIfResult) => string][]).map(([label, f]) => (
                        <tr key={label} className="border-b last:border-0"><td className="py-1.5 pr-3 text-muted-foreground">{label}</td>{results.map((r) => <td key={r.label} className="py-1.5 pr-3 text-right font-medium">{f(r.result)}</td>)}</tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>
          )}
        </>
      )}
    </div>
  );
}

function InputSet({ label, products, suppliers, catalog, result, canRemove, onRemove, onResult }: {
  label: string;
  products: { id: string; name: string }[];
  suppliers: { id: string; name: string }[];
  catalog: { supplier_id: string; product_id: string; available_capacity: number; lead_time_days: number }[];
  result?: WhatIfResult;
  canRemove: boolean;
  onRemove: () => void;
  onResult: (req: WhatIfRequest, res: WhatIfResult) => void;
}) {
  const whatIf = useWhatIf();
  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { product_id: products[0]?.id ?? "", supplier_id: "", shortage_quantity: 100, warehouse_transfer_quantity: 0, delay_days: 3, split_quantity: 0, sla_penalty_per_day: 0 },
  });
  const productId = form.watch("product_id");
  const offered = catalog.filter((c) => c.product_id === productId);
  const errors = form.formState.errors;

  const submit = form.handleSubmit(async (v) => {
    const req: WhatIfRequest = { ...v, supplier_id: v.supplier_id || null };
    const res = await whatIf.mutateAsync(req).catch(() => null);
    if (res) onResult(req, res);
  });

  const num_ = (name: keyof FormValues, text: string, hint?: string) => (
    <div className="grid gap-1">
      <Label htmlFor={`${label}-${name}`}>{text}</Label>
      <Input id={`${label}-${name}`} type="number" min={0} step={name === "sla_penalty_per_day" ? "100" : "1"} className="tabular" {...form.register(name)} />
      {errors[name] ? <p className="text-[11px] text-red-600">{errors[name]?.message}</p> : hint ? <p className="text-[10px] text-muted-foreground">{hint}</p> : null}
    </div>
  );

  return (
    <Card className="flex flex-col">
      <CardHeader className="flex-row items-center justify-between space-y-0">
        <CardTitle className="flex items-center gap-2"><span className="flex h-6 w-6 items-center justify-center rounded-md bg-primary/10 text-xs font-bold text-primary">{label}</span>Input set {label}</CardTitle>
        {canRemove && <Button variant="ghost" size="icon" className="h-8 w-8" onClick={onRemove} aria-label={`Remove set ${label}`}><Trash2 /></Button>}
      </CardHeader>
      <CardContent className="flex-1 space-y-4">
        <form onSubmit={submit} className="grid grid-cols-2 gap-3">
          <div className="col-span-2 grid gap-1">
            <Label htmlFor={`${label}-product`}>Product</Label>
            <Select id={`${label}-product`} {...form.register("product_id", { onChange: () => form.setValue("supplier_id", "") })}>
              {products.map((p) => <option key={p.id} value={p.id}>{p.id} · {p.name}</option>)}
            </Select>
            {errors.product_id && <p className="text-[11px] text-red-600">{errors.product_id.message}</p>}
          </div>
          <div className="col-span-2 grid gap-1">
            <Label htmlFor={`${label}-supplier`}>Rescue supplier (optional)</Label>
            <Select id={`${label}-supplier`} {...form.register("supplier_id")}>
              <option value="">No supplier (transfer only)</option>
              {offered.map((c) => {
                const s = suppliers.find((x) => x.id === c.supplier_id);
                return <option key={c.supplier_id} value={c.supplier_id}>{c.supplier_id} · {s?.name ?? ""} (capacity {c.available_capacity}, {c.lead_time_days} d)</option>;
              })}
            </Select>
            <p className="text-[10px] text-muted-foreground">{offered.length ? "Only suppliers whose catalog lists this product are shown." : "No supplier catalog entry exists for this product."}</p>
          </div>
          {num_("shortage_quantity", "Shortage quantity")}
          {num_("warehouse_transfer_quantity", "Transfer quantity", "Units from other warehouses")}
          {num_("delay_days", "Delay (days)")}
          {num_("sla_penalty_per_day", "SLA penalty / day ($)")}
          {num_("split_quantity", "Split quantity", "Echoed back, capped at shortage")}
          <div className="flex items-end">
            <Button type="submit" className="w-full" loading={whatIf.isPending}><Play /> Run comparison</Button>
          </div>
        </form>

        {whatIf.isError && <Alert tone="danger" title="The backend rejected these inputs">{errorMessage(whatIf.error)}</Alert>}

        {result && (
          <div className="rounded-lg border bg-slate-50/60 p-3">
            <div className="mb-3 flex items-center justify-between">
              <p className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">Backend result</p>
              <Badge variant={result.supplier_capacity_sufficient ? "success" : "danger"}>{result.supplier_capacity_sufficient ? "Capacity sufficient" : "Capacity insufficient"}</Badge>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-md bg-card p-2.5 shadow-card"><p className="text-[10px] text-muted-foreground">Total rescue cost</p><p className="text-lg font-semibold tabular">{money(result.total_rescue_cost)}</p></div>
              <div className="rounded-md bg-card p-2.5 shadow-card"><p className="text-[10px] text-muted-foreground">SLA penalty exposure</p><p className="text-lg font-semibold tabular">{money(result.sla_penalty_exposure)}</p></div>
            </div>
            <KeyValueGrid className="mt-3 grid-cols-2 sm:grid-cols-2">
              <KeyValue label="Supplier cost" value={money(result.supplier_cost)} />
              <KeyValue label="Transfer cost" value={money(result.transfer_cost)} />
              <KeyValue label="Supplier / transfer qty" value={`${num(result.supplier_quantity)} / ${num(result.transfer_quantity)}`} />
              <KeyValue label="Lead time" value={result.supplier_lead_days !== null ? `${result.supplier_lead_days} d` : "—"} />
            </KeyValueGrid>
            <p className="mt-3 flex items-start gap-1.5 text-xs text-slate-700">
              <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" />
              Backend flag <span className="font-mono">expedite_beats_penalty</span>: <strong>{result.expedite_beats_penalty ? "true" : "false"}</strong>
              {result.supplier_id ? ` (rescue cost ${result.expedite_beats_penalty ? "is below" : "is not below"} the SLA exposure)` : " (always false without a supplier)"}.
            </p>
          </div>
        )}
      </CardContent>
      {!result && !whatIf.isError && <CardFooter className="text-[11px] text-muted-foreground"><FlaskConical className="h-3.5 w-3.5" /> Fill in the inputs and run the comparison.</CardFooter>}
    </Card>
  );
}

