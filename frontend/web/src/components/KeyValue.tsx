import { cn } from "@/lib/utils";

export function KeyValue({ label, value, mono, className }: { label: string; value: React.ReactNode; mono?: boolean; className?: string }) {
  return (
    <div className={cn("min-w-0", className)}>
      <dt className="text-[11px] font-medium uppercase tracking-wide text-muted-foreground">{label}</dt>
      <dd className={cn("mt-0.5 truncate text-sm text-foreground", mono && "font-mono text-[13px]")}>{value ?? "—"}</dd>
    </div>
  );
}

export function KeyValueGrid({ children, className }: { children: React.ReactNode; className?: string }) {
  return <dl className={cn("grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-3", className)}>{children}</dl>;
}

/** Collapsible JSON view for backend objects whose fields are open-ended (e.g. audit details). */
export function JsonBlock({ value, className }: { value: unknown; className?: string }) {
  return (
    <pre className={cn("max-h-72 overflow-auto rounded-md bg-slate-950 p-3 font-mono text-[11px] leading-relaxed text-slate-100 scrollbar-thin", className)}>
      {JSON.stringify(value, null, 2)}
    </pre>
  );
}

export function BulletList({ items, empty = "None", className, marker = "bg-slate-400" }: { items: string[] | undefined; empty?: string; className?: string; marker?: string }) {
  if (!items?.length) return <p className="text-xs italic text-muted-foreground">{empty}</p>;
  return (
    <ul className={cn("space-y-2", className)}>
      {items.map((item, i) => (
        <li key={i} className="flex gap-2.5 text-sm leading-relaxed text-slate-700">
          <span className={cn("mt-2 h-1.5 w-1.5 shrink-0 rounded-full", marker)} />
          <span>{item}</span>
        </li>
      ))}
    </ul>
  );
}
