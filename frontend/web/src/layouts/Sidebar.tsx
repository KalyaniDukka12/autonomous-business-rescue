import { NavLink } from "react-router-dom";
import { ChevronsLeft, ChevronsRight, ShieldCheck, X } from "lucide-react";
import { NAV_ITEMS } from "@/config/navigation";
import { usePendingApprovals } from "@/hooks/queries";
import { cn } from "@/lib/utils";

export function Sidebar({ collapsed, onToggle, mobileOpen, onCloseMobile }: {
  collapsed: boolean; onToggle: () => void; mobileOpen: boolean; onCloseMobile: () => void;
}) {
  const pending = usePendingApprovals().data?.total ?? 0;
  return (
    <>
      {mobileOpen && <div className="fixed inset-0 z-40 bg-slate-950/50 lg:hidden" onClick={onCloseMobile} aria-hidden />}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-50 flex flex-col bg-sidebar text-sidebar-foreground transition-[width,transform] duration-200",
          collapsed ? "lg:w-[68px]" : "lg:w-60",
          "w-64 lg:translate-x-0",
          mobileOpen ? "translate-x-0" : "-translate-x-full",
        )}
      >
        <div className={cn("flex h-14 items-center gap-2.5 border-b border-white/5 px-4", collapsed && "lg:justify-center lg:px-0")}>
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-blue-500 to-indigo-600 shadow-sm">
            <ShieldCheck className="h-[18px] w-[18px] text-white" />
          </div>
          <div className={cn("min-w-0 leading-tight", collapsed && "lg:hidden")}>
            <p className="truncate text-sm font-semibold text-white">Business Rescue AI</p>
            <p className="truncate text-[10px] text-sidebar-muted">Autonomous Rescue Platform</p>
          </div>
          <button className="ml-auto rounded p-1 text-sidebar-muted hover:text-white lg:hidden" onClick={onCloseMobile} aria-label="Close navigation">
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav className="flex-1 space-y-0.5 overflow-y-auto px-2.5 py-4 scrollbar-thin">
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.path}
              to={item.path}
              end={item.path === "/"}
              onClick={onCloseMobile}
              title={collapsed ? item.label : undefined}
              className={({ isActive }) =>
                cn(
                  "group relative flex items-center gap-3 rounded-md px-2.5 py-2 text-[13px] font-medium transition-colors",
                  isActive ? "bg-sidebar-accent text-white" : "text-sidebar-foreground/75 hover:bg-white/5 hover:text-white",
                  collapsed && "lg:justify-center lg:px-0",
                )
              }
            >
              {({ isActive }) => (
                <>
                  {isActive && <span className="absolute left-0 top-1.5 h-[calc(100%-12px)] w-[3px] rounded-r bg-blue-400" />}
                  <item.icon className={cn("h-[18px] w-[18px] shrink-0", isActive ? "text-blue-300" : "text-sidebar-muted group-hover:text-white")} />
                  <span className={cn("truncate", collapsed && "lg:hidden")}>{item.label}</span>
                  {item.path === "/approvals" && pending > 0 && (
                    <span className={cn("ml-auto rounded-full bg-amber-500 px-1.5 text-[10px] font-semibold text-white tabular", collapsed && "lg:absolute lg:right-1.5 lg:top-1 lg:ml-0")}>
                      {pending}
                    </span>
                  )}
                </>
              )}
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-white/5 p-2.5">
          <button
            onClick={onToggle}
            className={cn("hidden w-full items-center gap-2 rounded-md px-2.5 py-2 text-xs text-sidebar-muted hover:bg-white/5 hover:text-white lg:flex", collapsed && "justify-center px-0")}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <ChevronsRight className="h-4 w-4" /> : <><ChevronsLeft className="h-4 w-4" /> Collapse</>}
          </button>
          <p className={cn("px-2.5 pt-1 text-[10px] text-sidebar-muted/70", collapsed && "lg:hidden")}>Local-first · simulated execution</p>
        </div>
      </aside>
    </>
  );
}
