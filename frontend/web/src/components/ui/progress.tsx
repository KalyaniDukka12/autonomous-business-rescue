import { cn } from "@/lib/utils";

/** Visual bar for a value the backend already computed (0–max). */
export function Progress({ value, max = 100, className, barClassName, color }: { value: number; max?: number; className?: string; barClassName?: string; color?: string }) {
  const width = Math.max(0, Math.min(100, (value / max) * 100));
  return (
    <div className={cn("h-1.5 w-full overflow-hidden rounded-full bg-slate-100", className)} role="progressbar" aria-valuenow={value} aria-valuemax={max}>
      <div className={cn("h-full rounded-full bg-primary transition-all", barClassName)} style={{ width: `${width}%`, background: color }} />
    </div>
  );
}
