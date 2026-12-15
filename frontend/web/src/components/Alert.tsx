import { AlertTriangle, CheckCircle2, Info, XCircle } from "lucide-react";
import { cn } from "@/lib/utils";

const STYLES = {
  info: { box: "border-blue-200 bg-blue-50/70 text-blue-900", icon: Info, iconClass: "text-blue-600" },
  warning: { box: "border-amber-200 bg-amber-50/70 text-amber-900", icon: AlertTriangle, iconClass: "text-amber-600" },
  danger: { box: "border-red-200 bg-red-50/70 text-red-900", icon: XCircle, iconClass: "text-red-600" },
  success: { box: "border-emerald-200 bg-emerald-50/70 text-emerald-900", icon: CheckCircle2, iconClass: "text-emerald-600" },
};

export function Alert({ tone = "info", title, children, className, action }: {
  tone?: keyof typeof STYLES; title?: React.ReactNode; children?: React.ReactNode; className?: string; action?: React.ReactNode;
}) {
  const s = STYLES[tone];
  const Icon = s.icon;
  return (
    <div className={cn("flex gap-3 rounded-lg border px-4 py-3", s.box, className)} role={tone === "danger" ? "alert" : "status"}>
      <Icon className={cn("mt-0.5 h-4 w-4 shrink-0", s.iconClass)} />
      <div className="min-w-0 flex-1 text-sm">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className={cn("text-[13px] leading-relaxed", title && "mt-0.5 opacity-90")}>{children}</div>}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
}
