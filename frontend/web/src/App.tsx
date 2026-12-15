import { Route, Routes } from "react-router-dom";
import { AppLayout } from "@/layouts/AppLayout";
import ApprovalsPage from "@/pages/Approvals";
import AuditTrailPage from "@/pages/AuditTrail";
import CommunicationsPage from "@/pages/Communications";
import DashboardPage from "@/pages/Dashboard";
import DecisionCenterPage from "@/pages/DecisionCenter";
import ExecutionPage from "@/pages/Execution";
import IncidentDetailPage from "@/pages/IncidentDetail";
import IncidentsPage from "@/pages/Incidents";
import InvestigationPage from "@/pages/Investigation";
import LearningPage from "@/pages/Learning";
import NotFoundPage from "@/pages/NotFound";
import WhatIfPage from "@/pages/WhatIf";

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<DashboardPage />} />
        <Route path="incidents" element={<IncidentsPage />} />
        <Route path="incidents/:incidentId" element={<IncidentDetailPage />} />
        <Route path="investigation/:incidentId?" element={<InvestigationPage />} />
        <Route path="decision/:incidentId?" element={<DecisionCenterPage />} />
        <Route path="approvals/:approvalId?" element={<ApprovalsPage />} />
        <Route path="execution/:incidentId?" element={<ExecutionPage />} />
        <Route path="communications/:incidentId?" element={<CommunicationsPage />} />
        <Route path="learning" element={<LearningPage />} />
        <Route path="audit" element={<AuditTrailPage />} />
        <Route path="what-if" element={<WhatIfPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
