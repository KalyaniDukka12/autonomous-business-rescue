import { Link, useLocation } from "react-router-dom";
import { Bell, ChevronRight, Cpu, Menu } from "lucide-react";
import { navForPath } from "@/config/navigation";
import { useHealth, usePendingApprovals } from "@/hooks/queries";
import { cn } from "@/lib/utils";

function useBreadcrumbs() {
  const { pathname } = useLocation();
  const nav = navForPath(pathname);
  const crumbs: { label: string; to?: string }[] = [{ label: "Business Rescue AI", to: "/" }];
  if (nav && nav.path !== "/") crumbs.push({ label: nav.label, to: nav.path });
  const rest = nav && nav.path !== "/" ? pathname.slice(nav.path.length + 1) : "";
  if (rest) crumbs.push({ label: decodeURIComponent(rest) });
  if (!nav) crumbs.push({ label: "Not found" });
  return { crumbs, title: nav?.label ?? "Not found" };
}

export function Header({ onOpenMobile }: { onOpenMobile: () => void }) {
  const { crumbs, title } = useBreadcrumbs();
  const health = useHealth();
  const pending = usePendingApprovals().data?.total ?? 0;
  const online = health.isSuccess && health.data.status === "ok";
  const llm = health.data?.llm;

  return (
    <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b bg-card/85 px-4 backdrop-blur supports-[backdrop-filter]:bg-card/75 sm:px-6">
      <button className="rounded-md p-1.5 text-slate-600 hover:bg-secondary lg:hidden" onClick={onOpenMobile} aria-label="Open navigation">
        <Menu className="h-5 w-5" />
      </button>
      <div className="min-w-0 flex-1">
        <nav aria-label="Breadcrumb" className="hidden items-center gap-1 text-[11px] text-muted-foreground sm:flex">
          {crumbs.map((c, i) => (
            <span key={i} className="flex items-center gap-1">
              {i > 0 && <ChevronRight className="h-3 w-3" />}
              {c.to && i < crumbs.length - 1 ? <Link to={c.to} className="hover:text-foreground">{c.label}</Link> : <span className="text-foreground/80">{c.label}</span>}
            </span>
          ))}
        </nav>
        <p className="truncate text-sm font-semibold text-foreground sm:text-[13px]">{title}</p>
      </div>

      <div className="flex items-center gap-2 sm:gap-3">
        <div
          className={cn(
            "hidden items-center gap-2 rounded-full border px-2.5 py-1 text-[11px] font-medium md:flex",
            health.isLoading ? "border-slate-200 text-slate-500" : online ? "border-emerald-200 bg-emerald-50 text-emerald-700" : "border-red-200 bg-red-50 text-red-700",
          )}
          title={health.error ? String((health.error as Error).message) : "GET /health (polled every 30 s)"}
        >
          <span className={cn("h-2 w-2 rounded-full", health.isLoading ? "bg-slate-400" : online ? "bg-emerald-500" : "animate-pulse bg-red-500")} />
          {health.isLoading ? "Connecting…" : online ? "Backend online" : "Backend offline"}
        </div>
        {llm && (
          <div className="hidden items-center gap-1.5 rounded-full border bg-card px-2.5 py-1 text-[11px] text-slate-600 lg:flex" title={`Configured: ${llm.configured_provider} · model ${llm.model}${llm.last_error ? ` · last error: ${llm.last_error}` : ""}`}>
            <Cpu className="h-3.5 w-3.5" /> LLM: <span className="font-medium">{llm.active_provider}</span>
          </div>
        )}
        <Link to="/approvals" className="relative rounded-md p-2 text-slate-600 hover:bg-secondary" aria-label={`${pending} pending approvals`} title={`${pending} pending approval(s)`}>
          <Bell className="h-[18px] w-[18px]" />
          {pending > 0 && <span className="absolute right-1 top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-amber-500 px-1 text-[9px] font-bold text-white">{pending}</span>}
        </Link>
        <div className="flex items-center gap-2 border-l pl-3">
          <div className="flex h-8 w-8 items-center justify-center rounded-full bg-gradient-to-br from-slate-700 to-slate-900 text-[11px] font-semibold text-white">DO</div>
          <div className="hidden leading-tight xl:block">
            <p className="text-xs font-medium">Demo Operator</p>
            <p className="text-[10px] text-muted-foreground">Supply-chain approver</p>
          </div>
        </div>
      </div>
    </header>
  );
}
