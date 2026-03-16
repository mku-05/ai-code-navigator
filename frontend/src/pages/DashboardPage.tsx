import { useMemo, useState } from "react";
import { ComparisonBarChart } from "../components/ComparisonBarChart";
import { MetricCard } from "../components/MetricCard";
import { SectionPanel } from "../components/SectionPanel";
import { StatusBadge } from "../components/StatusBadge";
import { api, useRemoteData } from "../lib/api";
import { formatInteger, formatMetric, getNumberAtPath, titleCase } from "../lib/utils";

const benchmarkMetricOptions = [
  { label: "F1", path: "summary.f1" },
  { label: "Positive-only F1", path: "summary.positive_only.f1" },
  { label: "Negative-only exact match", path: "summary.negative_only.exact_match" },
  { label: "JSON valid", path: "summary.json_valid" },
  { label: "Planning score", path: "summary.planning_score" },
  { label: "File hit@1", path: "summary.file_hit_1" },
  { label: "Verification recall", path: "summary.verification_recall" },
];

const trainingMetricOptions = [
  { label: "Holdout F1", path: "holdout_summary.summary.f1" },
  { label: "Positive-only F1", path: "holdout_summary.summary.positive_only.f1" },
  { label: "Negative exact match", path: "holdout_summary.summary.negative_only.exact_match" },
  { label: "Eval loss", path: "evaluation_metrics.eval_loss" },
];

export function DashboardPage() {
  const { data: dashboard, loading, error, refresh } = useRemoteData(api.dashboard, []);
  const [benchmarkMetric, setBenchmarkMetric] = useState("summary.f1");
  const [trainingMetric, setTrainingMetric] = useState("holdout_summary.summary.f1");

  const benchmarkData = useMemo(
    () =>
      (dashboard?.benchmarks?.[0]?.leaderboard ?? [])
        .map((entry) => ({ name: entry.label, value: getNumberAtPath(entry, benchmarkMetric) }))
        .filter((entry) => Number.isFinite(entry.value)),
    [benchmarkMetric, dashboard],
  );

  const trainingData = useMemo(
    () =>
      (dashboard?.training_runs ?? [])
        .map((entry) => ({ name: entry.name, value: getNumberAtPath(entry, trainingMetric) }))
        .filter((entry) => Number.isFinite(entry.value))
        .slice(0, 8),
    [dashboard, trainingMetric],
  );

  const appState = dashboard?.app_state ?? {};
  const jobCounts = dashboard?.job_counts ?? {};

  return (
    <div className="space-y-6">
      <div className="grid gap-4 xl:grid-cols-4">
        <MetricCard
          label="Configured backend"
          value={String(appState.configured_decomposer_backend ?? "unknown")}
          detail={String(appState.configured_model_path ?? appState.store_path ?? "No model path configured")}
        />
        <MetricCard
          label="Best benchmark score"
          value={formatMetric(dashboard?.best_benchmark?.summary?.f1 ?? dashboard?.best_benchmark?.summary?.planning_score)}
          detail={dashboard?.best_benchmark ? `${dashboard.best_benchmark.label} • ${dashboard.best_benchmark.backend}` : "No benchmark yet"}
        />
        <MetricCard
          label="Latest holdout F1"
          value={formatMetric(dashboard?.latest_holdout_summary?.summary?.f1)}
          detail={dashboard?.latest_holdout_summary?.path ?? "No holdout summary yet"}
        />
        <MetricCard
          label="Indexed documents"
          value={formatInteger(Number(appState.document_count ?? 0))}
          detail={`Persisted ${formatInteger(Number(appState.persisted_documents ?? 0))} docs`}
        />
      </div>

      <div className="grid gap-6 xl:grid-cols-2">
        <SectionPanel
          title="Benchmark Snapshot"
          subtitle="Latest benchmark artifact, compared across the current leaderboard."
          actions={
            <select className="app-input w-52" value={benchmarkMetric} onChange={(event) => setBenchmarkMetric(event.target.value)}>
              {benchmarkMetricOptions.map((option) => (
                <option key={option.path} value={option.path}>
                  {option.label}
                </option>
              ))}
            </select>
          }
        >
          <ComparisonBarChart
            data={benchmarkData}
            valueLabel={benchmarkMetricOptions.find((option) => option.path === benchmarkMetric)?.label ?? "Metric"}
          />
        </SectionPanel>

        <SectionPanel
          title="Training Snapshot"
          subtitle="Current run artifacts compared by holdout quality and loss."
          actions={
            <select className="app-input w-56" value={trainingMetric} onChange={(event) => setTrainingMetric(event.target.value)}>
              {trainingMetricOptions.map((option) => (
                <option key={option.path} value={option.path}>
                  {option.label}
                </option>
              ))}
            </select>
          }
        >
          <ComparisonBarChart
            data={trainingData}
            valueLabel={trainingMetricOptions.find((option) => option.path === trainingMetric)?.label ?? "Metric"}
          />
        </SectionPanel>
      </div>

      <div className="grid gap-6 xl:grid-cols-[1.2fr_0.8fr]">
        <SectionPanel title="Workflow Status" subtitle="What is currently available in the stack.">
          <div className="grid gap-4 md:grid-cols-3">
            <div className="app-card p-4">
              <div className="app-label">Data prep</div>
              <div className="mt-2 text-lg font-semibold text-white">
                {formatInteger(dashboard?.data_summary?.raw?.file_count)} raw / {formatInteger(dashboard?.data_summary?.processed?.file_count)} processed
              </div>
              <div className="mt-2 text-sm text-slate-400">React UI can now launch download, merge, build, assemble, split, and audit jobs.</div>
            </div>
            <div className="app-card p-4">
              <div className="app-label">Training</div>
              <div className="mt-2 text-lg font-semibold text-white">{formatInteger(dashboard?.training_runs?.length)} tracked runs</div>
              <div className="mt-2 text-sm text-slate-400">Trainer history is exposed from `trainer_state.json` for real loss curves.</div>
            </div>
            <div className="app-card p-4">
              <div className="app-label">Evaluation</div>
              <div className="mt-2 text-lg font-semibold text-white">{formatInteger(dashboard?.benchmarks?.length)} benchmark artifacts</div>
              <div className="mt-2 text-sm text-slate-400">Coding benchmarks, prediction export, and training evaluation are available as UI jobs.</div>
            </div>
          </div>
        </SectionPanel>

        <SectionPanel
          title="Job Queue"
          subtitle="Backend job activity across data prep, training, and evaluation."
          actions={<button className="app-button-secondary" onClick={() => void refresh()}>Refresh</button>}
        >
          <div className="mb-4 flex flex-wrap gap-2">
            {Object.entries(jobCounts).map(([status, count]) => (
              <div key={status} className="rounded-full border border-slate-700 px-3 py-1 text-sm text-slate-300">
                {titleCase(status)} {count}
              </div>
            ))}
          </div>
          <div className="space-y-3">
            {(dashboard?.jobs ?? []).map((job) => (
              <div key={job.job_id} className="rounded-2xl border border-slate-800 bg-slate-950/40 p-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="font-medium text-white">{job.label}</div>
                    <div className="mt-1 truncate text-xs text-slate-400">{job.command_preview}</div>
                  </div>
                  <StatusBadge status={job.status} />
                </div>
              </div>
            ))}
          </div>
        </SectionPanel>
      </div>

      <SectionPanel title="System Notes" subtitle="Current backend and evaluation posture.">
        {loading ? <div className="text-sm text-slate-400">Loading dashboard...</div> : null}
        {error ? <div className="rounded-2xl border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-200">{error}</div> : null}
        {!loading && !error ? (
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="app-card p-4">
              <div className="app-label">Best benchmark</div>
              <div className="mt-2 text-lg font-semibold text-white">{dashboard?.best_benchmark?.label ?? "n/a"}</div>
              <div className="mt-2 text-sm text-slate-400">
                F1 {formatMetric(dashboard?.best_benchmark?.summary?.f1)} | Planning {formatMetric(dashboard?.best_benchmark?.summary?.planning_score)} | JSON valid {formatMetric(dashboard?.best_benchmark?.summary?.json_valid)}
              </div>
            </div>
            <div className="app-card p-4">
              <div className="app-label">Latest holdout</div>
              <div className="mt-2 text-lg font-semibold text-white">{dashboard?.latest_holdout_summary?.path ?? "n/a"}</div>
              <div className="mt-2 text-sm text-slate-400">
                Positive-only F1 {formatMetric(dashboard?.latest_holdout_summary?.summary?.positive_only?.f1)} | Negative exact match{" "}
                {formatMetric(dashboard?.latest_holdout_summary?.summary?.negative_only?.exact_match)}
              </div>
            </div>
          </div>
        ) : null}
      </SectionPanel>
    </div>
  );
}
