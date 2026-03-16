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
import type { DataFileEntry, DataFileInspection } from "../lib/types";
import { flattenObjectValues, formatInteger, titleCase } from "../lib/utils";

const columnHelper = createColumnHelper<DataFileEntry>();
const visibleDataPrepActions = new Set([
  "import_swe_bench_tasks",
  "audit_coding_tasks",
  "lock_coding_holdout",
  "build_coding_decomposer_dataset",
  "split_dataset",
  "audit_dataset",
]);

export function DataPrepPage() {
  const { data: definitions } = useRemoteData(api.jobDefinitions, []);
  const { data: files, refresh: refreshFiles } = useRemoteData(api.dataFiles, []);
  const dataPrepDefinitions = useMemo(
    () => (definitions ?? []).filter((definition) => definition.category === "data-prep" && visibleDataPrepActions.has(definition.action)),
    [definitions],
  );
  const dataPrepActions = useMemo(() => dataPrepDefinitions.map((definition) => definition.action), [dataPrepDefinitions]);

  const allFiles = useMemo(() => flattenObjectValues(files), [files]);
  const [selectedFile, setSelectedFile] = useState<string>();
  const [inspection, setInspection] = useState<DataFileInspection | null>(null);
  const [inspectionError, setInspectionError] = useState<string | null>(null);
  const [inspectionLoading, setInspectionLoading] = useState(false);

  useEffect(() => {
    if (!selectedFile && allFiles.length) {
      setSelectedFile(allFiles[0].path);
    }
  }, [allFiles, selectedFile]);

  useEffect(() => {
    if (!selectedFile) {
      return;
    }
    const activePath = selectedFile;
    let cancelled = false;
    async function loadInspection() {
      setInspectionLoading(true);
      setInspectionError(null);
      try {
        const payload = await api.inspectDataFile(activePath, 15);
        if (!cancelled) {
          setInspection(payload);
        }
      } catch (caught) {
        if (!cancelled) {
          setInspection(null);
          setInspectionError(caught instanceof Error ? caught.message : String(caught));
        }
      } finally {
        if (!cancelled) {
          setInspectionLoading(false);
        }
      }
    }
    void loadInspection();
    return () => {
      cancelled = true;
    };
  }, [selectedFile]);

  const categoryChart = useMemo(
    () => [
      { name: "examples", value: files?.examples.length ?? 0 },
      { name: "raw", value: files?.raw.length ?? 0 },
      { name: "processed", value: files?.processed.length ?? 0 },
    ],
    [files],
  );

  const sourceChart = useMemo(() => {
    const sourceCounts = inspection?.summary?.source_counts;
    if (!sourceCounts) {
      return [];
    }
    return Object.entries(sourceCounts)
      .map(([name, value]) => ({ name, value }))
      .sort((left, right) => right.value - left.value)
      .slice(0, 8);
  }, [inspection]);

  const relationChart = useMemo(() => {
    const relationCounts = inspection?.summary?.relation_counts;
    if (!relationCounts) {
      return [];
    }
    return Object.entries(relationCounts).map(([name, value]) => ({ name, value }));
  }, [inspection]);

  const selectedSummary = inspection?.summary;

  const columns = useMemo(
    () => [
      columnHelper.accessor("category", {
        header: "Category",
        cell: (info) => <span className="rounded-full border border-slate-700 px-2 py-1 text-xs text-slate-300">{titleCase(info.getValue())}</span>,
      }),
      columnHelper.accessor("name", { header: "Name" }),
      columnHelper.accessor("record_count", { header: "Records" }),
      columnHelper.accessor("size_display", { header: "Size" }),
      columnHelper.accessor("modified_at", { header: "Modified" }),
      columnHelper.accessor("path", {
        header: "Path",
        cell: (info) => <span className="font-mono text-xs text-slate-300">{info.getValue()}</span>,
      }),
    ],
    [],
  );

  return (
    <div className="space-y-6">
      <div className="grid gap-4 xl:grid-cols-4">
        <MetricCard label="Example files" value={formatInteger(files?.examples.length)} detail="Seed tasks and locked holdouts" />
        <MetricCard label="Processed files" value={formatInteger(files?.processed.length)} detail="Imported tasks, supervision sets, and summaries" />
        <MetricCard
          label="Selected records"
          value={formatInteger(inspection?.record_count ?? selectedSummary?.record_count)}
          detail={inspection?.path ?? "Select a file below"}
        />
        <MetricCard
          label="Selected balance"
          value={`${formatInteger(selectedSummary?.positive_records)} / ${formatInteger(selectedSummary?.negative_records)}`}
          detail="Positive / empty supervision rows"
        />
      </div>

      <div className="grid gap-6 2xl:grid-cols-[1.15fr_0.85fr]">
        <JobRunnerPanel
          title="Data Prep Launcher"
          subtitle="Import coding tasks, lock holdouts, build supervision, split, and audit from the UI."
          definitions={dataPrepDefinitions}
          defaultAction="import_swe_bench_tasks"
          onJobStarted={() => {
            void refreshFiles();
          }}
        />
        <JobActivityPanel title="Data Prep Jobs" subtitle="Recent data-prep commands and live logs." actions={dataPrepActions} />
      </div>

      <div className="grid gap-6 xl:grid-cols-2">
        <SectionPanel title="Data Inventory" subtitle="Current dataset footprint across examples, raw inputs, and processed outputs.">
          <ComparisonBarChart data={categoryChart} valueLabel="Files" />
        </SectionPanel>
        <SectionPanel
          title="Selected File Summary"
          subtitle={inspection?.path ?? "Choose a file from the table"}
          actions={<button className="app-button-secondary" onClick={() => void refreshFiles()}>Refresh files</button>}
        >
          {inspectionLoading ? <div className="text-sm text-slate-400">Loading file summary...</div> : null}
          {inspectionError ? <div className="rounded-2xl border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-200">{inspectionError}</div> : null}
          {!inspectionLoading && !inspectionError ? (
            <div className="grid gap-4 md:grid-cols-2">
              <div className="app-card p-4">
                <div className="app-label">Kind</div>
                <div className="mt-2 text-lg font-semibold text-white">{selectedSummary?.kind ?? inspection?.suffix ?? "unknown"}</div>
                <div className="mt-2 text-sm text-slate-400">{inspection?.size_display ?? "n/a"} • {inspection?.modified_at ?? "n/a"}</div>
              </div>
              <div className="app-card p-4">
                <div className="app-label">Counts</div>
                <div className="mt-2 text-lg font-semibold text-white">
                  {formatInteger(selectedSummary?.positive_records)} positive / {formatInteger(selectedSummary?.negative_records)} negative
                </div>
                <div className="mt-2 text-sm text-slate-400">{formatInteger(inspection?.record_count)} total records</div>
              </div>
            </div>
          ) : null}
        </SectionPanel>
      </div>

      <SectionPanel title="Dataset Files" subtitle="Sortable, filterable inventory. Click a row to inspect it.">
        <DataTable
          data={allFiles}
          columns={columns}
          searchPlaceholder="Filter by name, category, or path"
          getRowId={(row) => row.path}
          selectedRowId={selectedFile}
          onRowClick={(row) => setSelectedFile(row.path)}
        />
      </SectionPanel>

      <div className="grid gap-6 xl:grid-cols-2">
        <SectionPanel title="Source Distribution" subtitle="Where the current selected supervision file gets its labels.">
          <ComparisonBarChart data={sourceChart} valueLabel="Records" />
        </SectionPanel>
        <SectionPanel title="Relation Distribution" subtitle="Atom relation mix in the selected supervision file.">
          <ComparisonBarChart data={relationChart} valueLabel="Atoms" />
        </SectionPanel>
      </div>

      <div className="grid gap-6 xl:grid-cols-2">
        <JsonPanel title="File Inspection" value={inspection ?? { status: "Select a file to inspect it." }} />
        <JsonPanel title="Sample Records" value={inspection?.sample ?? []} />
      </div>
    </div>
  );
}
