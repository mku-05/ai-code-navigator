import { createColumnHelper } from "@tanstack/react-table";
import { useEffect, useMemo, useState } from "react";
import { ComparisonBarChart } from "../components/ComparisonBarChart";
import { DataTable } from "../components/DataTable";
import { JobActivityPanel } from "../components/JobActivityPanel";
import { JobRunnerPanel } from "../components/JobRunnerPanel";
import { JsonPanel } from "../components/JsonPanel";
import { MetricCard } from "../components/MetricCard";
import { SectionPanel } from "../components/SectionPanel";
import { api, useRemoteData } from "../lib/api";
import type { BenchmarkArtifact, BenchmarkEntry } from "../lib/types";
import { formatMetric, getNumberAtPath } from "../lib/utils";

const columnHelper = createColumnHelper<BenchmarkEntry>();

const metricOptions = [
  { label: "F1", path: "summary.f1" },
  { label: "Positive-only F1", path: "summary.positive_only.f1" },
  { label: "Negative-only exact match", path: "summary.negative_only.exact_match" },
  { label: "JSON valid", path: "summary.json_valid" },
  { label: "Planning score", path: "summary.planning_score" },
  { label: "File hit@1", path: "summary.file_hit_1" },
  { label: "File hit@5", path: "summary.file_hit_5" },
  { label: "Verification recall", path: "summary.verification_recall" },
];

export function EvaluationPage() {
  const { data: definitions } = useRemoteData(api.jobDefinitions, []);
  const { data: benchmarks, refresh } = useRemoteData(api.benchmarks, []);
  const evaluationDefinitions = useMemo(
    () =>
      (definitions ?? []).filter(
        (definition) =>
          definition.category === "evaluation" &&
          ["benchmark_coding_agents", "export_coding_predictions", "export_ollama_coding_predictions"].includes(definition.action),
      ),
    [definitions],
  );
  const evaluationActions = useMemo(() => evaluationDefinitions.map((definition) => definition.action), [evaluationDefinitions]);

  const [selectedArtifactName, setSelectedArtifactName] = useState<string>();
  const [metricPath, setMetricPath] = useState("summary.planning_score");

  useEffect(() => {
    if (!selectedArtifactName && benchmarks?.length) {
      setSelectedArtifactName(benchmarks[0].name);
    }
  }, [benchmarks, selectedArtifactName]);

  const selectedArtifact: BenchmarkArtifact | null =
    benchmarks?.find((artifact) => artifact.name === selectedArtifactName) ?? benchmarks?.[0] ?? null;

  const chartData = useMemo(
    () =>
      (selectedArtifact?.leaderboard ?? [])
        .map((entry) => ({ name: entry.label, value: getNumberAtPath(entry, metricPath) }))
        .filter((entry) => Number.isFinite(entry.value)),
    [metricPath, selectedArtifact],
  );

  const columns = useMemo(
    () => [
      columnHelper.accessor("label", { header: "Label" }),
      columnHelper.accessor("backend", { header: "Backend" }),
      columnHelper.accessor((row) => row.summary?.f1, { id: "f1", header: "F1" }),
      columnHelper.accessor((row) => row.summary?.positive_only?.f1, { id: "positiveF1", header: "Positive F1" }),
      columnHelper.accessor((row) => row.summary?.negative_only?.exact_match, { id: "negativeExact", header: "Negative Exact" }),
      columnHelper.accessor((row) => row.summary?.json_valid, { id: "jsonValid", header: "JSON valid" }),
      columnHelper.accessor((row) => row.summary?.planning_score, { id: "planningScore", header: "Planning" }),
      columnHelper.accessor((row) => row.summary?.file_hit_1, { id: "fileHit1", header: "File hit@1" }),
      columnHelper.accessor((row) => row.summary?.verification_recall, { id: "verifyRecall", header: "Verify recall" }),
      columnHelper.accessor("source", {
        header: "Source",
        cell: (info) => <span className="font-mono text-xs text-slate-300">{info.getValue() ?? "n/a"}</span>,
      }),
      columnHelper.accessor("model_path", {
        header: "Model path",
        cell: (info) => <span className="font-mono text-xs text-slate-300">{info.getValue() ?? "n/a"}</span>,
      }),
    ],
    [],
  );

  const leader = selectedArtifact?.leaderboard?.[0];
  const searchBaseline = selectedArtifact?.leaderboard.find((entry) => entry.label === "search");
  const leaderMetric = getNumberAtPath(leader ?? {}, metricPath);

  return (
    <div className="space-y-6">
      <div className="grid gap-4 xl:grid-cols-4">
        <MetricCard label="Benchmark leader" value={leader?.label ?? "n/a"} detail={selectedArtifact?.name ?? "No artifact selected"} />
        <MetricCard label="Leader metric" value={formatMetric(leaderMetric)} detail={`${leader?.backend ?? "n/a"} backend`} />
        <MetricCard
          label="Search baseline"
          value={formatMetric(searchBaseline?.summary?.planning_score)}
          detail="Lexical planning baseline"
        />
        <MetricCard
          label="Leader verify recall"
          value={formatMetric(leader?.summary?.verification_recall)}
          detail="Verification coverage for the selected leader"
        />
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.1fr_0.9fr]">
        <JobRunnerPanel
          title="Evaluation Launcher"
          subtitle="Run coding benchmarks and export prediction files from the UI."
          definitions={evaluationDefinitions}
          defaultAction="benchmark_coding_agents"
          onJobStarted={() => {
            void refresh();
          }}
        />
        <JobActivityPanel title="Evaluation Jobs" subtitle="Recent evaluation and benchmark commands." actions={evaluationActions} />
      </div>

      <div className="grid gap-6 xl:grid-cols-2">
        <SectionPanel
          title="Benchmark Comparison"
          subtitle={selectedArtifact?.path ?? "Select a benchmark artifact"}
          actions={
            <div className="flex flex-wrap gap-2">
              <select className="app-input w-56" value={selectedArtifact?.name ?? ""} onChange={(event) => setSelectedArtifactName(event.target.value)}>
                {(benchmarks ?? []).map((artifact) => (
                  <option key={artifact.name} value={artifact.name}>
                    {artifact.name}
                  </option>
                ))}
              </select>
              <select className="app-input w-56" value={metricPath} onChange={(event) => setMetricPath(event.target.value)}>
                {metricOptions.map((option) => (
                  <option key={option.path} value={option.path}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>
          }
        >
          <ComparisonBarChart data={chartData} valueLabel={metricOptions.find((option) => option.path === metricPath)?.label ?? "Metric"} />
        </SectionPanel>

        <JsonPanel title="Selected Benchmark Artifact" value={selectedArtifact ?? { status: "No benchmark artifact selected." }} />
      </div>

      <SectionPanel title="Leaderboard" subtitle="Sortable benchmark comparison for the selected artifact.">
        <DataTable
          data={selectedArtifact?.leaderboard ?? []}
          columns={columns}
          searchPlaceholder="Filter benchmark entries"
          getRowId={(row) => `${row.label}-${row.backend}`}
        />
      </SectionPanel>
    </div>
  );
}
