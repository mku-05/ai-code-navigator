import { useState } from "react";
import { JsonPanel } from "../components/JsonPanel";
import { MetricCard } from "../components/MetricCard";
import { SectionPanel } from "../components/SectionPanel";
import { api } from "../lib/api";
import type { CodingPlanResponse, FileHit, PlanStep } from "../lib/types";

export function CodingAgentPage() {
  const [request, setRequest] = useState("Add retry logic to API client");
  const [workspaceRoot, setWorkspaceRoot] = useState(".");
  const [useModel, setUseModel] = useState(false);
  const [result, setResult] = useState<CodingPlanResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handlePlan() {
    setLoading(true);
    setError(null);
    try {
      const plan = await api.codingPlan(request, workspaceRoot, useModel);
      setResult(plan);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="grid gap-4 xl:grid-cols-4">
        <MetricCard
          label="Atoms"
          value={result?.atoms.length ?? 0}
          detail="Semantic atoms extracted from the request"
        />
        <MetricCard
          label="File Hits"
          value={result?.file_hits.length ?? 0}
          detail="Ranked files for this coding task"
        />
        <MetricCard
          label="Steps"
          value={result?.steps.length ?? 0}
          detail="Execution steps in the plan"
        />
        <MetricCard
          label="Mode"
          value={useModel ? "Model" : "Rules"}
          detail={useModel ? "Using fine-tuned model (slower, more accurate)" : "Using rule-based decomposer (faster)"}
        />
      </div>

      <div className="grid gap-6 xl:grid-cols-[1fr_1fr]">
        <SectionPanel title="Coding Agent" subtitle="Generate navigation plans for coding tasks.">
          <div className="space-y-4">
            <label className="block">
              <span className="mb-2 block text-sm text-slate-400">Coding Task</span>
              <textarea
                className="app-input min-h-32"
                value={request}
                onChange={(event) => setRequest(event.target.value)}
                placeholder="Add retry logic to API client"
              />
            </label>

            <div className="grid gap-4 md:grid-cols-2">
              <label>
                <span className="mb-2 block text-sm text-slate-400">Workspace Root</span>
                <input
                  className="app-input"
                  type="text"
                  value={workspaceRoot}
                  onChange={(event) => setWorkspaceRoot(event.target.value)}
                  placeholder="."
                />
              </label>

              <label className="flex items-center gap-2 pt-8">
                <input
                  type="checkbox"
                  checked={useModel}
                  onChange={(event) => setUseModel(event.target.checked)}
                  className="h-4 w-4 rounded border-slate-600 bg-slate-800 text-blue-500 focus:ring-2 focus:ring-blue-500"
                />
                <span className="text-sm text-slate-300">Use ML Model (V2)</span>
              </label>
            </div>

            <button className="app-button w-full" disabled={loading} onClick={() => void handlePlan()}>
              {loading ? "Generating Plan..." : "Generate Plan"}
            </button>

            {error ? (
              <div className="rounded-2xl border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-200">{error}</div>
            ) : null}

            {result && !loading ? (
              <div className="space-y-3 rounded-2xl border border-emerald-500/30 bg-emerald-500/5 p-4">
                <div className="flex items-center gap-2">
                  <div className="h-2 w-2 rounded-full bg-emerald-400"></div>
                  <span className="text-sm font-medium text-emerald-200">Plan Generated</span>
                </div>
                <div className="text-sm text-slate-300">
                  Found <strong className="text-white">{result.file_hits.length}</strong> relevant files across{" "}
                  <strong className="text-white">{result.steps.length}</strong> execution steps
                </div>
              </div>
            ) : null}
          </div>
        </SectionPanel>

        <div className="space-y-6">
          {result?.atoms && result.atoms.length > 0 ? (
            <SectionPanel title="Semantic Atoms" subtitle={`${result.atoms.length} entity-relation-target triples`}>
              <div className="space-y-2">
                {result.atoms.slice(0, 10).map((atom, idx) => (
                  <div
                    key={idx}
                    className="flex items-center gap-3 rounded-lg border border-slate-700/50 bg-slate-800/50 p-3 text-sm"
                  >
                    <div className="flex-1">
                      <span className="font-mono text-blue-300">{atom.entity}</span>
                      <span className="mx-2 text-slate-500">{atom.relation}</span>
                      <span className="font-mono text-purple-300">{atom.target}</span>
                    </div>
                    <div className="text-xs text-slate-400">{(atom.confidence * 100).toFixed(0)}%</div>
                  </div>
                ))}
                {result.atoms.length > 10 ? (
                  <div className="pt-2 text-center text-xs text-slate-500">
                    + {result.atoms.length - 10} more atoms
                  </div>
                ) : null}
              </div>
            </SectionPanel>
          ) : null}

          {result?.file_hits && result.file_hits.length > 0 ? (
            <SectionPanel title="Ranked Files" subtitle={`Top ${Math.min(result.file_hits.length, 10)} file recommendations`}>
              <div className="space-y-2">
                {result.file_hits.slice(0, 10).map((hit: FileHit, idx: number) => (
                  <div
                    key={idx}
                    className="flex items-start gap-3 rounded-lg border border-slate-700/50 bg-slate-800/50 p-3 text-sm"
                  >
                    <div className="flex h-6 w-6 flex-shrink-0 items-center justify-center rounded-full bg-blue-500/20 text-xs font-bold text-blue-300">
                      {idx + 1}
                    </div>
                    <div className="flex-1 space-y-1">
                      <div className="font-mono text-slate-200">{hit.path}</div>
                      <div className="flex flex-wrap gap-2">
                        <span className="text-xs text-emerald-400">Score: {hit.score.toFixed(2)}</span>
                        {hit.reasons.length > 0 ? (
                          <span className="text-xs text-slate-500">
                            ({hit.reasons.join(", ")})
                          </span>
                        ) : null}
                      </div>
                      {hit.symbols.length > 0 ? (
                        <div className="flex flex-wrap gap-1">
                          {hit.symbols.slice(0, 5).map((sym, sidx) => (
                            <span
                              key={sidx}
                              className="rounded bg-purple-500/20 px-1.5 py-0.5 text-xs text-purple-300"
                            >
                              {sym}
                            </span>
                          ))}
                          {hit.symbols.length > 5 ? (
                            <span className="px-1.5 py-0.5 text-xs text-slate-500">+{hit.symbols.length - 5}</span>
                          ) : null}
                        </div>
                      ) : null}
                    </div>
                  </div>
                ))}
                {result.file_hits.length > 10 ? (
                  <div className="pt-2 text-center text-xs text-slate-500">
                    + {result.file_hits.length - 10} more files
                  </div>
                ) : null}
              </div>
            </SectionPanel>
          ) : null}
        </div>
      </div>

      {result?.steps && result.steps.length > 0 ? (
        <SectionPanel title="Execution Plan" subtitle={`${result.steps.length} recommended steps`}>
          <div className="space-y-4">
            {result.steps.map((step: PlanStep, idx: number) => (
              <div key={idx} className="rounded-lg border border-slate-700/50 bg-slate-800/30 p-4">
                <div className="mb-3 flex items-start gap-3">
                  <div className="flex h-7 w-7 flex-shrink-0 items-center justify-center rounded-full bg-blue-500/20 text-sm font-bold text-blue-300">
                    {idx + 1}
                  </div>
                  <div className="flex-1">
                    <h3 className="mb-1 font-medium text-slate-200">{step.title}</h3>
                    <p className="text-sm text-slate-400">{step.detail}</p>
                  </div>
                </div>

                {step.files.length > 0 ? (
                  <div className="mb-3 ml-10 space-y-1">
                    <div className="text-xs font-medium uppercase tracking-wide text-slate-500">Files</div>
                    {step.files.slice(0, 5).map((file, fidx) => (
                      <div key={fidx} className="font-mono text-sm text-slate-300">
                        {file}
                      </div>
                    ))}
                    {step.files.length > 5 ? (
                      <div className="text-xs text-slate-500">+ {step.files.length - 5} more files</div>
                    ) : null}
                  </div>
                ) : null}

                {step.verification && step.verification.length > 0 ? (
                  <div className="ml-10 space-y-1">
                    <div className="text-xs font-medium uppercase tracking-wide text-slate-500">Verification</div>
                    {step.verification.map((cmd, cidx) => (
                      <div key={cidx} className="font-mono text-sm text-emerald-300">
                        $ {cmd}
                      </div>
                    ))}
                  </div>
                ) : null}
              </div>
            ))}
          </div>
        </SectionPanel>
      ) : null}

      <JsonPanel title="Full Response" value={result ?? { status: "No plan generated yet." }} />
    </div>
  );
}
