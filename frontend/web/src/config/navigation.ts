import {
  Activity, AlertTriangle, BrainCircuit, CheckSquare, ClipboardList, FlaskConical, LayoutDashboard, Mail, Scale, Search, type LucideIcon,
} from "lucide-react";

export interface NavItem {
  label: string;
  path: string;
  icon: LucideIcon;
  description: string;
}

export const NAV_ITEMS: NavItem[] = [
  { label: "Overview", path: "/", icon: LayoutDashboard, description: "Executive view of supply-chain disruptions and rescue activity" },
  { label: "Incidents", path: "/incidents", icon: AlertTriangle, description: "All detected disruptions, their status and workflow progress" },
  { label: "Investigation", path: "/investigation", icon: Search, description: "Evidence, root cause and shortage analysis from the Investigation agent" },
  { label: "Decision Center", path: "/decision", icon: Scale, description: "Recovery options scored deterministically by the Decision agent" },
  { label: "Approvals", path: "/approvals", icon: CheckSquare, description: "Human-in-the-loop gate: approve or reject recommended rescue plans" },
  { label: "Execution", path: "/execution", icon: Activity, description: "Simulated purchase orders, transfers and stock reservations" },
  { label: "Communications", path: "/communications", icon: Mail, description: "Stakeholder drafts. Review and edit only; nothing is ever sent" },
  { label: "Learning & Insights", path: "/learning", icon: BrainCircuit, description: "Historical outcomes, similar cases, supplier patterns and decision weights" },
  { label: "Audit Trail", path: "/audit", icon: ClipboardList, description: "Chronological record of every agent and human action" },
  { label: "What-if Analysis", path: "/what-if", icon: FlaskConical, description: "Deterministic cost comparison computed by the backend for your inputs" },
];

export function navForPath(pathname: string): NavItem | undefined {
  if (pathname === "/") return NAV_ITEMS[0];
  return NAV_ITEMS.filter((n) => n.path !== "/").find((n) => pathname === n.path || pathname.startsWith(n.path + "/"));
}
