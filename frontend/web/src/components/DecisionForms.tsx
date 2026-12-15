import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { CheckCircle2, XCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { money } from "@/lib/format";
import type { DecisionOption } from "@/types/api";

const approveSchema = z.object({ notes: z.string().max(2000, "At most 2000 characters") });
// Mirrors the backend RejectionRequest contract: reason 3–2000 characters.
const rejectSchema = z.object({ reason: z.string().trim().min(3, "Enter a rejection reason of at least 3 characters").max(2000, "At most 2000 characters") });

export function ApproveDialog({ option, disabled, onSubmit }: { option: DecisionOption | null; disabled?: boolean; onSubmit: (notes: string) => Promise<unknown> }) {
  const [open, setOpen] = useState(false);
  const form = useForm<z.infer<typeof approveSchema>>({ resolver: zodResolver(approveSchema), defaultValues: { notes: "" } });
  const submit = form.handleSubmit(async ({ notes }) => {
    try { await onSubmit(notes); setOpen(false); form.reset(); } catch { /* error shown by page */ setOpen(false); }
  });
  return (
    <>
      <Button variant="success" size="lg" className="sm:flex-1" onClick={() => setOpen(true)} disabled={disabled}><CheckCircle2 /> Approve plan</Button>
      <Dialog open={open} onOpenChange={(v) => !form.formState.isSubmitting && setOpen(v)}>
        <DialogContent>
          <form onSubmit={submit} className="grid gap-4">
            <DialogHeader>
              <DialogTitle>Approve and resume the workflow?</DialogTitle>
              <DialogDescription>
                {option ? <>Approving <strong>{option.title}</strong> ({money(option.cost)}). </> : null}
                The decision is recorded and the paused LangGraph thread resumes: simulated execution, communication drafts and learning run now. This can take a while when the local LLM is active.
              </DialogDescription>
            </DialogHeader>
            <div className="grid gap-1.5">
              <Label htmlFor="notes">Reviewer notes (optional)</Label>
              <Textarea id="notes" rows={3} placeholder="Why this plan is acceptable…" {...form.register("notes")} />
              {form.formState.errors.notes && <p className="text-xs text-red-600">{form.formState.errors.notes.message}</p>}
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setOpen(false)} disabled={form.formState.isSubmitting}>Cancel</Button>
              <Button type="submit" variant="success" loading={form.formState.isSubmitting}>Confirm approval</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </>
  );
}

export function RejectDialog({ rejectionCount, disabled, onSubmit }: { rejectionCount: number; disabled?: boolean; onSubmit: (reason: string) => Promise<unknown> }) {
  const [open, setOpen] = useState(false);
  const form = useForm<z.infer<typeof rejectSchema>>({ resolver: zodResolver(rejectSchema), defaultValues: { reason: "" } });
  const submit = form.handleSubmit(async ({ reason }) => {
    try { await onSubmit(reason); setOpen(false); form.reset(); } catch { setOpen(false); }
  });
  const lastChance = rejectionCount >= 1;
  return (
    <>
      <Button variant="outline" size="lg" className="sm:flex-1 border-red-200 text-red-700 hover:bg-red-50 hover:text-red-800" onClick={() => setOpen(true)} disabled={disabled}><XCircle /> Reject</Button>
      <Dialog open={open} onOpenChange={(v) => !form.formState.isSubmitting && setOpen(v)}>
        <DialogContent>
          <form onSubmit={submit} className="grid gap-4">
            <DialogHeader>
              <DialogTitle>Reject this recommendation?</DialogTitle>
              <DialogDescription>
                {lastChance
                  ? "This incident has already been rejected once. The workflow allows two rejections, so this one will escalate the incident instead of re-scoring it."
                  : "The Decision agent will re-score the remaining options without the rejected one and create a new approval request."}
              </DialogDescription>
            </DialogHeader>
            <div className="grid gap-1.5">
              <Label htmlFor="reason">Rejection reason (required)</Label>
              <Textarea id="reason" rows={3} placeholder="e.g. Expedite premium is not justified for this customer" {...form.register("reason")} />
              {form.formState.errors.reason && <p className="text-xs text-red-600">{form.formState.errors.reason.message}</p>}
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setOpen(false)} disabled={form.formState.isSubmitting}>Cancel</Button>
              <Button type="submit" variant="destructive" loading={form.formState.isSubmitting}>Confirm rejection</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </>
  );
}
