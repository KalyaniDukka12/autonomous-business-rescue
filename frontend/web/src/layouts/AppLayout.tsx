import { useEffect, useState } from "react";
import { Outlet, useLocation } from "react-router-dom";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { cn } from "@/lib/utils";
import { Header } from "./Header";
import { Sidebar } from "./Sidebar";

const KEY = "rescue-ai.sidebar-collapsed";

export function AppLayout() {
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem(KEY) === "1");
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();

  // Effects must return nothing or a cleanup function. Braces matter: in Chromium,
  // window.scrollTo() returns a Promise, which React would try to call as a cleanup.
  useEffect(() => {
    localStorage.setItem(KEY, collapsed ? "1" : "0");
  }, [collapsed]);
  useEffect(() => {
    window.scrollTo({ top: 0 });
  }, [location.pathname]);

  return (
    <div className="min-h-screen">
      <Sidebar collapsed={collapsed} onToggle={() => setCollapsed((c) => !c)} mobileOpen={mobileOpen} onCloseMobile={() => setMobileOpen(false)} />
      <div className={cn("flex min-h-screen flex-col transition-[padding] duration-200", collapsed ? "lg:pl-[68px]" : "lg:pl-60")}>
        <Header onOpenMobile={() => setMobileOpen(true)} />
        <main className="mx-auto w-full min-w-0 max-w-[1500px] flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <ErrorBoundary resetKey={location.pathname}>
            {/* Fade only when the section changes, not when switching incidents within it. */}
            <div key={location.pathname.split("/")[1] || "home"} className="page-in min-w-0">
              <Outlet />
            </div>
          </ErrorBoundary>
        </main>
      </div>
    </div>
  );
}
