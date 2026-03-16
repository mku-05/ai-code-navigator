import { Suspense, lazy } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/AppShell";

const DashboardPage = lazy(() => import("./pages/DashboardPage").then((module) => ({ default: module.DashboardPage })));
const DataPrepPage = lazy(() => import("./pages/DataPrepPage").then((module) => ({ default: module.DataPrepPage })));
const TrainingPage = lazy(() => import("./pages/TrainingPage").then((module) => ({ default: module.TrainingPage })));
const EvaluationPage = lazy(() => import("./pages/EvaluationPage").then((module) => ({ default: module.EvaluationPage })));
const QueryPlaygroundPage = lazy(() =>
  import("./pages/QueryPlaygroundPage").then((module) => ({ default: module.QueryPlaygroundPage })),
);
const CodingAgentPage = lazy(() =>
  import("./pages/CodingAgentPage").then((module) => ({ default: module.CodingAgentPage })),
);

export default function App() {
  return (
    <AppShell>
      <Suspense
        fallback={
          <div className="app-panel p-8 text-sm text-slate-400">Loading workbench page…</div>
        }
      >
        <Routes>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/data-prep" element={<DataPrepPage />} />
          <Route path="/training" element={<TrainingPage />} />
          <Route path="/evaluation" element={<EvaluationPage />} />
          <Route path="/playground" element={<QueryPlaygroundPage />} />
          <Route path="/coding-agent" element={<CodingAgentPage />} />
          <Route path="/benchmarks" element={<Navigate to="/evaluation" replace />} />
          <Route path="/data" element={<Navigate to="/data-prep" replace />} />
        </Routes>
      </Suspense>
    </AppShell>
  );
}
