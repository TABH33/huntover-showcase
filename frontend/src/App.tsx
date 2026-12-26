import { Route, Routes } from "react-router-dom";

import { ActionCountProvider } from "./components/ActionCount";
import { AutopilotProvider } from "./components/Autopilot";
import { Layout } from "./components/Layout";
import { ActionCenterPage } from "./pages/ActionCenterPage";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { AnswersPage } from "./pages/AnswersPage";
import { ApplicationsPage } from "./pages/ApplicationsPage";
import { JobDetailPage } from "./pages/JobDetailPage";
import { JobsPage } from "./pages/JobsPage";
import { TodayPage } from "./pages/TodayPage";
import { UsagePage } from "./pages/UsagePage";

export function App() {
  return (
    <ActionCountProvider>
      <AutopilotProvider>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<TodayPage />} />
          <Route path="action-center" element={<ActionCenterPage />} />
          <Route path="analytics" element={<AnalyticsPage />} />
          <Route path="jobs" element={<JobsPage />} />
          <Route path="jobs/:jobId" element={<JobDetailPage />} />
          <Route path="applications" element={<ApplicationsPage />} />
          <Route path="answers" element={<AnswersPage />} />
          <Route path="usage" element={<UsagePage />} />
        </Route>
      </Routes>
      </AutopilotProvider>
    </ActionCountProvider>
  );
}
