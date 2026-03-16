import { useEffect, useMemo, useState } from "react";
import { api, useRemoteData } from "../lib/api";
import type { UIJob } from "../lib/types";
import { JsonPanel } from "./JsonPanel";
import { SectionPanel } from "./SectionPanel";
import { StatusBadge } from "./StatusBadge";

export function JobActivityPanel({
  title,
  subtitle,
  actions,
  selectedJobId,
  onJobSelected,
}: {
  title: string;
  subtitle: string;
  actions?: string[];
  selectedJobId?: string;
  onJobSelected?: (job: UIJob) => void;
}) {
  const { data: jobs, refresh, setData } = useRemoteData(api.jobs, []);
  const [localSelectedId, setLocalSelectedId] = useState<string | undefined>(selectedJobId);

  useEffect(() => {
    setLocalSelectedId(selectedJobId);
  }, [selectedJobId]);

  useEffect(() => {
    const timer = window.setInterval(() => {
      void refresh();
    }, 3000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  const filteredJobs = useMemo(() => {
    if (!jobs) {
      return [];
    }
    if (!actions?.length) {
      return jobs;
    }
    return jobs.filter((job) => actions.includes(job.action));
  }, [actions, jobs]);

  const selectedJob = filteredJobs.find((job) => job.job_id === localSelectedId) ?? filteredJobs[0] ?? null;

  async function handleStop(job: UIJob) {
    const updated = await api.stopJob(job.job_id);
    setLocalSelectedId(updated.job_id);
    onJobSelected?.(updated);
    setData((current) =>
      (current ?? []).map((entry) => (entry.job_id === updated.job_id ? updated : entry)),
    );
  }

  return (
    <div className="space-y-6">
      <SectionPanel title={title} subtitle={subtitle} actions={<button className="app-button-secondary" onClick={() => void refresh()}>Refresh</button>}>
        <div className="space-y-3">
          {filteredJobs.length ? (
            filteredJobs.map((job) => (
              <button
                key={job.job_id}
                className={`w-full rounded-2xl border p-4 text-left transition ${
                  selectedJob?.job_id === job.job_id ? "border-sky-500/50 bg-sky-500/10" : "border-slate-800 bg-slate-950/40 hover:border-slate-700"
                }`}
                onClick={() => {
                  setLocalSelectedId(job.job_id);
                  onJobSelected?.(job);
                }}
                type="button"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="font-medium text-white">{job.label}</div>
                    <div className="mt-1 truncate text-xs text-slate-400">{job.command_preview}</div>
                  </div>
                  <StatusBadge status={job.status} />
                </div>
              </button>
            ))
          ) : (
            <div className="rounded-2xl border border-slate-800 bg-slate-950/40 p-4 text-sm text-slate-400">No jobs yet.</div>
          )}
        </div>
      </SectionPanel>

      <SectionPanel
        title="Selected Job"
        subtitle={selectedJob ? selectedJob.log_path : "No job selected"}
        actions={
          selectedJob && ["running", "stopping"].includes(selectedJob.status) ? (
            <button className="app-button-secondary" onClick={() => void handleStop(selectedJob)}>
              Stop job
            </button>
          ) : null
        }
      >
        <JsonPanel title="Job payload" value={selectedJob ?? { status: "No job selected yet." }} />
      </SectionPanel>
    </div>
  );
}
