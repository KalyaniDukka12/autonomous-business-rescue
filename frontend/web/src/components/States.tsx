import { AlertCircle, Inbox, RefreshCw, WifiOff } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { ApiError } from "@/api/client";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

export function EmptyState({
  title, description, icon: Icon = Inbox, action, className,
}: { title: string; description?: React.ReactNode; icon?: LucideIcon; action?: React.ReactNode; className?: string }) {
  return (
    <div className={cn("flex flex-col items-center justify-center rounded-lg border border-dashed bg-card/60 px-6 py-10 text-center", className)}>
      <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-full bg-slate-100 text-slate-500">
        <Icon className="h-5 w-5" />
      </div>
      <p className="text-sm font-semibold text-foreground">{title}</p>
      {description && <p className="mt-1 max-w-md text-xs text-muted-foreground">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorState({ error, onRetry, className }: { error: unknown; onRetry?: () => void; className?: string }) {
  const api = error instanceof ApiError ? error : null;
  const network = api?.isNetwork;
  const Icon = network ? WifiOff : AlertCircle;
  return (
    <div className={cn("flex flex-col items-center justify-center rounded-lg border border-red-200 bg-red-50/60 px-6 py-8 text-center", className)}>
      <Icon className="mb-2 h-6 w-6 text-red-600" />
      <p className="text-sm font-semibold text-red-800">{network ? "Backend unreachable" : "Something went wrong"}</p>
      <p className="mt-1 max-w-lg text-xs text-red-700">{error instanceof Error ? error.message : "Unexpected error"}</p>
      {api && (api.code || api.requestId) && (
        <p className="mt-1 font-mono text-[10px] text-red-500">
          {api.status ? `HTTP ${api.status} · ` : ""}{api.code}{api.requestId ? ` · request ${api.requestId}` : ""}
        </p>
      )}
      {onRetry && (
        <Button variant="outline" size="sm" className="mt-4" onClick={onRetry}>
          <RefreshCw /> Retry
        </Button>
      )}
    </div>
  );
}

export function CardSkeleton({ rows = 3, className }: { rows?: number; className?: string }) {
  return (
    <Card className={cn("space-y-3 p-5", className)}>
      <Skeleton className="h-4 w-1/3" />
      {Array.from({ length: rows }).map((_, i) => <Skeleton key={i} className="h-3.5 w-full" />)}
    </Card>
  );
}

export function TableSkeleton({ rows = 6 }: { rows?: number }) {
  return (
    <div className="space-y-2 p-4">
      <Skeleton className="h-8 w-full" />
      {Array.from({ length: rows }).map((_, i) => <Skeleton key={i} className="h-10 w-full" />)}
    </div>
  );
}

export function PageSkeleton() {
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => <CardSkeleton key={i} rows={1} />)}
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <CardSkeleton rows={6} />
        <CardSkeleton rows={6} />
      </div>
    </div>
  );
}
