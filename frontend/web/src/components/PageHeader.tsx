import { useIsFetching, useQueryClient } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";

export function PageHeader({
  title, description, actions, refresh = true,
}: { title: string; description?: React.ReactNode; actions?: React.ReactNode; refresh?: boolean }) {
  const client = useQueryClient();
  const fetching = useIsFetching() > 0;
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        <h1 className="break-words text-xl font-semibold text-foreground sm:text-2xl">{title}</h1>
        {description && <p className="mt-1 text-sm text-muted-foreground">{description}</p>}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {actions}
        {refresh && (
          <Button variant="outline" size="sm" onClick={() => client.invalidateQueries()} disabled={fetching} title="Reload data from the backend">
            <RefreshCw className={fetching ? "animate-spin" : ""} /> Refresh
          </Button>
        )}
      </div>
    </div>
  );
}

export function SectionTitle({ children, action }: { children: React.ReactNode; action?: React.ReactNode }) {
  return (
    <div className="mb-3 mt-8 flex items-center justify-between first:mt-0">
      <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-500">{children}</h2>
      {action}
    </div>
  );
}
