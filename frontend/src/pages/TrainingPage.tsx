import { createColumnHelper } from "@tanstack/react-table";
import { useEffect, useMemo, useState } from "react";
import { DataTable } from "../components/DataTable";
import { JobActivityPanel } from "../components/JobActivityPanel";
import { JobRunnerPanel } from "../components/JobRunnerPanel";
import { JsonPanel } from "../components/JsonPanel";
import { MetricCard } from "../components/MetricCard";
import { MetricLineChart } from "../components/MetricLineChart";
import { SectionPanel } from "../components/SectionPanel";
import { api, useRemoteData } from "../lib/api";
import type { TrainingRun } from "../lib/types";
import { formatMetric, getNumberAtPath } from "../lib/utils";

const columnHelper = createColumnHelper<TrainingRun>();

export function TrainingPage() {
  const { data: definitions } = useRemoteData(api.jobDefinitions, []);
  const { data: runs, refresh } = useRemoteData(api.runs, []);
  const trainingDefinitions = useMemo(
    () => (definitions ?? []).filter((definition) => definition.category === "training"),
    [definitions],
  );
  const trainingActions = useMemo(() => trainingDefinitions.map((definition) => definition.action), [trainingDefinitions]);

  const [selectedRunName, setSelectedRunName] = useState<string>();

  useEffect(() => {
    if (!selectedRunName && runs?.length) {
      setSelectedRunName(runs[0].name);
    }
  }, [runs, selectedRunName]);

  const selectedRun = useMemo(
    () => runs?.find((run) => run.name === selectedRunName) ?? runs?.[0] ?? null,
    [runs, selectedRunName],
  );

  const historyData = useMemo(
    () =>
      (selectedRun?.trainer_history?.points ?? []).map((point, index) => ({
        step: point.step ?? index,
        epoch: point.epoch,
        loss: point.loss,
        eval_loss: point.eval_loss,
        learning_rate: point.learning_rate,
      })),
    [selectedRun],
  );

  const columns = useMemo(
    () => [
      columnHelper.accessor("name", { header: "Run" }),
      columnHelper.accessor((row) => row.manifest?.profile as string | undefined, { id: "profile", header: "Profile" }),
      columnHelper.accessor((row) => row.holdout_summary?.summary?.f1, { id: "holdoutF1", header: "Holdout F1" }),
      columnHelper.accessor((row) => row.holdout_summary?.summary?.positive_only?.f1, { id: "positiveF1", header: "Positive F1" }),
      columnHelper.accessor((row) => row.holdout_summary?.summary?.negative_only?.exact_match, {
        id: "negativeExact",
        header: "Negative Exact",
      }),
      columnHelper.accessor((row) => row.evaluation_metrics?.eval_loss, { id: "evalLoss", header: "Eval loss" }),
      columnHelper.accessor("modified_at", { header: "Modified" }),
    ],
    [],
  );

  const bestHoldout = useMemo(
    () =>
      [...(runs ?? [])]
        .filter((run) => Number.isFinite(getNumberAtPath(run, "holdout_summary.summary.f1")))
        .sort((left, right) => getNumberAtPath(right, "holdout_summary.summary.f1") - getNumberAtPath(left, "holdout_summary.summary.f1"))[0],
    [runs],
  );

  return (
    <div className="space-y-6">
      <div className="grid gap-4 xl:grid-cols-4">
        <MetricCard
          label="Best holdout F1"
          value={formatMetric(bestHoldout?.holdout_summary?.summary?.f1)}
          detail={bestHoldout?.name ?? "No evaluated runs"}
        />
        <MetricCard
          label="Best positive F1"
          value={formatMetric(bestHoldout?.holdout_summary?.summary?.positive_only?.f1)}
          detail="Most useful current extraction signal"
        />
        <MetricCard
          label="Selected eval loss"
          value={formatMetric(selectedRun?.evaluation_metrics?.eval_loss)}
          detail={selectedRun?.name ?? "Select a run"}
        />
        <MetricCard
          label="Selected checkpoint"
          value={String(selectedRun?.manifest?.best_model_checkpoint ?? "n/a")}
          detail="Best checkpoint from the training manifest"
        />
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.1fr_0.9fr]">
        <JobRunnerPanel
          title="Training Launcher"
          subtitle="Start new training runs directly from the UI."
          definitions={trainingDefinitions}
          defaultAction="train_decomposer"
          onJobStarted={() => {
            void refresh();
          }}
        />
        <JobActivityPanel title="Training Jobs" subtitle="Current and recent training commands." actions={trainingActions} />
      </div>

      <div className="grid gap-6 xl:grid-cols-2">
        <SectionPanel
          title="Loss Curves"
          subtitle={selectedRun?.trainer_history?.path ?? "Select a run with trainer history"}
          actions={
            <select className="app-input w-72" value={selectedRun?.name ?? ""} onChange={(event) => setSelectedRunName(event.target.value)}>
              {(runs ?? []).map((run) => (
                <option key={run.name} value={run.name}>
                  {run.name}
                </option>
              ))}
            </select>
          }
        >
          <MetricLineChart
            data={historyData}
            xKey="step"
            series={[
              { key: "loss", label: "Train loss", color: "#38bdf8" },
              { key: "eval_loss", label: "Eval loss", color: "#f97316" },
            ]}
          />
        </SectionPanel>

        <SectionPanel title="Learning Rate Trace" subtitle="Per-step learning-rate schedule from trainer history.">
          <MetricLineChart
            data={historyData}
            xKey="step"
            series={[{ key: "learning_rate", label: "Learning rate", color: "#22c55e" }]}
          />
        </SectionPanel>
      </div>

      <SectionPanel title="Training Runs" subtitle="Sortable run inventory with holdout and training metrics.">
        <DataTable
          data={runs ?? []}
          columns={columns}
          searchPlaceholder="Filter runs by name or metric"
          getRowId={(row) => row.name}
          selectedRowId={selectedRun?.name}
          onRowClick={(row) => setSelectedRunName(row.name)}
        />
      </SectionPanel>

      <div className="grid gap-6 xl:grid-cols-2">
        <JsonPanel title="Selected Run Manifest" value={selectedRun?.manifest ?? { status: "No run selected." }} />
        <JsonPanel
          title="Selected Run Metrics"
          value={{
            training_metrics: selectedRun?.training_metrics ?? {},
            evaluation_metrics: selectedRun?.evaluation_metrics ?? {},
            holdout_summary: selectedRun?.holdout_summary ?? null,
            length_report: selectedRun?.length_report ?? {},
            environment_report: selectedRun?.environment_report ?? {},
          }}
        />
      </div>
    </div>
  );
}
