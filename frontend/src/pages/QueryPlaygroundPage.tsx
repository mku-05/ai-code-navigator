import { useMemo, useState } from "react";
import { JsonPanel } from "../components/JsonPanel";
import { MetricCard } from "../components/MetricCard";
import { SectionPanel } from "../components/SectionPanel";
import { api } from "../lib/api";
import type { QueryResponse } from "../lib/types";

export function QueryPlaygroundPage() {
  const [query, setQuery] = useState("Add retry logic to GitHubClient and update tests in tests/test_client.py");
  const [topK, setTopK] = useState(5);
  const [threshold, setThreshold] = useState(0.45);
  const [result, setResult] = useState<QueryResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const atomCount = useMemo(() => {
    const atoms = (result?.query_atoms ?? result?.atoms ?? []) as unknown[];
    return atoms.length;
  }, [result]);

  const resultCount = useMemo(() => {
    const results = (result?.results ?? []) as unknown[];
    return results.length;
  }, [result]);

  async function handleQuery(mode: "query" | "decompose") {
    setLoading(true);
    setError(null);
    try {
      const payload = mode === "query" ? await api.query(query, topK, threshold) : await api.decompose(query);
      setResult(payload);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="grid gap-4 xl:grid-cols-4">
        <MetricCard label="Current atoms" value={atomCount} detail="Decomposed structured atoms in the latest response" />
        <MetricCard label="Current retrievals" value={resultCount} detail="Ranked retrieval results in the latest query response" />
        <MetricCard label="Top K" value={topK} detail="Current live query retrieval depth" />
        <MetricCard label="Threshold" value={threshold.toFixed(2)} detail="Confidence threshold sent to `/api/v1/query`" />
      </div>

      <div className="grid gap-6 xl:grid-cols-[0.95fr_1.05fr]">
        <SectionPanel title="Query Playground" subtitle="Probe decomposition and retrieval behavior against the live backend.">
          <div className="space-y-4">
            <label className="block">
              <span className="mb-2 block text-sm text-slate-400">Sentence or query</span>
              <textarea className="app-input min-h-40" value={query} onChange={(event) => setQuery(event.target.value)} />
            </label>
            <div className="grid gap-4 md:grid-cols-2">
              <label>
                <span className="mb-2 block text-sm text-slate-400">Top K</span>
                <input className="app-input" type="number" value={topK} onChange={(event) => setTopK(Number(event.target.value) || 5)} />
              </label>
              <label>
                <span className="mb-2 block text-sm text-slate-400">Confidence threshold</span>
                <input
                  className="app-input"
                  type="number"
                  step="0.05"
                  value={threshold}
                  onChange={(event) => setThreshold(Number(event.target.value) || 0.45)}
                />
              </label>
            </div>
            <div className="flex flex-wrap gap-3">
              <button className="app-button" disabled={loading} onClick={() => void handleQuery("query")}>
                {loading ? "Running..." : "Run query"}
              </button>
              <button className="app-button-secondary" disabled={loading} onClick={() => void handleQuery("decompose")}>
                Decompose only
              </button>
            </div>
            {error ? <div className="rounded-2xl border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-200">{error}</div> : null}
          </div>
        </SectionPanel>

        <div className="grid gap-6">
          <JsonPanel title="Query Atoms" value={result?.query_atoms ?? result?.atoms ?? []} />
          <JsonPanel title="Retrieval Results" value={result?.results ?? []} />
        </div>
      </div>

      <JsonPanel title="Full Response" value={result ?? { status: "No request sent yet." }} />
    </div>
  );
}
