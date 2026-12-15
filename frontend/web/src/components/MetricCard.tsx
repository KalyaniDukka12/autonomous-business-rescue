import type { LucideIcon } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

const TONES = {
  default: "bg-blue-50 text-blue-700",
  success: "bg-emerald-50 text-emerald-700",
  warning: "bg-amber-50 text-amber-700",
  danger: "bg-red-50 text-red-700",
  neutral: "bg-slate-100 text-slate-700",
  violet: "bg-violet-50 text-violet-700",
};

export function MetricCard({
  label, value, icon: Icon, hint, tone = "default", loading, onClick,
}: {
  label: string;
  value: React.ReactNode;
  icon?: LucideIcon;
  hint?: React.ReactNode;
  tone?: keyof typeof TONES;
  loading?: boolean;
  onClick?: () => void;
}) {
  return (
    <Card
      className={cn("flex h-full flex-col p-4 transition-shadow", onClick && "cursor-pointer hover:shadow-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring")}
      onClick={onClick}
      role={onClick ? "button" : undefined}
      tabIndex={onClick ? 0 : undefined}
      onKeyDown={onClick ? (e) => e.key === "Enter" && onClick() : undefined}
    >
      <div className="flex items-start justify-between gap-2">
        <p className="line-clamp-2 min-h-8 pt-0.5 text-xs font-medium leading-4 text-muted-foreground" title={label}>{label}</p>
        {Icon && (
          <div className={cn("flex h-8 w-8 shrink-0 items-center justify-center rounded-lg", TONES[tone])}>
            <Icon className="h-4 w-4" />
          </div>
        )}
      </div>
      <div className="mt-1 flex h-8 items-center">
        {loading ? <Skeleton className="h-6 w-20" /> : <p className="truncate text-2xl font-semibold leading-none tabular text-foreground">{value}</p>}
      </div>
      <div className="mt-1 min-h-[2rem]">
        {loading ? <Skeleton className="mt-1 h-3 w-28" /> : hint ? <p className="line-clamp-2 text-[11px] leading-4 text-muted-foreground">{hint}</p> : null}
      </div>
    </Card>
  );
}
