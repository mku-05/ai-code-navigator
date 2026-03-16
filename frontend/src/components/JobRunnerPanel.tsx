import { useEffect, useMemo, useState } from "react";
import { api } from "../lib/api";
import type { JobDefinition, UIJob } from "../lib/types";
import { SectionPanel } from "./SectionPanel";

function initialParams(definition?: JobDefinition) {
  return Object.fromEntries((definition?.fields ?? []).map((field) => [field.name, field.default ?? ""]));
}

export function JobRunnerPanel({
  title,
  subtitle,
  definitions,
  defaultAction,
  onJobStarted,
}: {
  title: string;
  subtitle: string;
  definitions: JobDefinition[];
  defaultAction?: string;
  onJobStarted?: (job: UIJob) => void;
}) {
  const [selectedAction, setSelectedAction] = useState(defaultAction ?? definitions[0]?.action ?? "");
  const [params, setParams] = useState<Record<string, unknown>>({});
  const [status, setStatus] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const selectedDefinition = useMemo(
    () => definitions.find((definition) => definition.action === selectedAction) ?? definitions[0],
    [definitions, selectedAction],
  );

  useEffect(() => {
    setParams(initialParams(selectedDefinition));
  }, [selectedDefinition]);

  async function handleSubmit() {
    if (!selectedDefinition) {
      return;
    }
    setSubmitting(true);
    setStatus(null);
    try {
      const job = await api.startJob(selectedDefinition.action, params);
      setStatus(`Started ${job.label}`);
      onJobStarted?.(job);
    } catch (caught) {
      setStatus(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <SectionPanel title={title} subtitle={subtitle}>
      <div className="space-y-4">
        <label>
          <span className="mb-2 block text-sm text-slate-400">Action</span>
          <select className="app-input" value={selectedAction} onChange={(event) => setSelectedAction(event.target.value)}>
            {definitions.map((definition) => (
              <option key={definition.action} value={definition.action}>
                {definition.label}
              </option>
            ))}
          </select>
        </label>
        {selectedDefinition ? (
          <>
            <div className="rounded-2xl border border-slate-800 bg-slate-950/40 p-4 text-sm text-slate-400">
              {selectedDefinition.description}
            </div>
            <div className="grid gap-4 lg:grid-cols-2">
              {selectedDefinition.fields.map((field) => {
                const value = params[field.name];
                if (field.type === "checkbox") {
                  return (
                    <label key={field.name} className="flex items-center gap-3 rounded-2xl border border-slate-800 px-4 py-3 lg:col-span-2">
                      <input
                        type="checkbox"
                        checked={Boolean(value)}
                        onChange={(event) => setParams((current) => ({ ...current, [field.name]: event.target.checked }))}
                      />
                      <span className="text-sm text-slate-200">{field.label}</span>
                    </label>
                  );
                }
                if (field.type === "textarea") {
                  return (
                    <label key={field.name} className="lg:col-span-2">
                      <span className="mb-2 block text-sm text-slate-400">{field.label}</span>
                      <textarea
                        className="app-input min-h-32"
                        value={String(value ?? "")}
                        onChange={(event) => setParams((current) => ({ ...current, [field.name]: event.target.value }))}
                      />
                    </label>
                  );
                }
                if (field.type === "select") {
                  return (
                    <label key={field.name}>
                      <span className="mb-2 block text-sm text-slate-400">{field.label}</span>
                      <select
                        className="app-input"
                        value={String(value ?? "")}
                        onChange={(event) => setParams((current) => ({ ...current, [field.name]: event.target.value }))}
                      >
                        {field.options?.map((option) => (
                          <option key={option} value={option}>
                            {option}
                          </option>
                        ))}
                      </select>
                    </label>
                  );
                }
                return (
                  <label key={field.name}>
                    <span className="mb-2 block text-sm text-slate-400">{field.label}</span>
                    <input
                      className="app-input"
                      type={field.type === "number" ? "number" : "text"}
                      value={String(value ?? "")}
                      onChange={(event) => setParams((current) => ({ ...current, [field.name]: event.target.value }))}
                    />
                  </label>
                );
              })}
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <button className="app-button" onClick={() => void handleSubmit()} disabled={submitting}>
                {submitting ? "Starting..." : "Start job"}
              </button>
              {status ? <div className="rounded-2xl border border-slate-800 px-4 py-2 text-sm text-slate-300">{status}</div> : null}
            </div>
          </>
        ) : (
          <div className="text-sm text-slate-400">No actions available.</div>
        )}
      </div>
    </SectionPanel>
  );
}
