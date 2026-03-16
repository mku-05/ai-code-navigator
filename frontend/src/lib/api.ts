import { useCallback, useEffect, useState } from "react";
import type {
  BenchmarkArtifact,
  DashboardResponse,
  DataFileInspection,
  DataFilesResponse,
  JobDefinition,
  QueryResponse,
  TrainingRun,
  UIJob,
} from "./types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  const text = await response.text();
  const payload = text ? JSON.parse(text) : {};
  if (!response.ok) {
    throw new Error(payload.error ?? `Request failed: ${response.status}`);
  }
  return payload as T;
}

export const api = {
  dashboard: () => request<DashboardResponse>("/api/v1/ui/dashboard"),
  benchmarks: () => request<BenchmarkArtifact[]>("/api/v1/ui/benchmarks"),
  runs: () => request<TrainingRun[]>("/api/v1/ui/artifacts"),
  dataFiles: () => request<DataFilesResponse>("/api/v1/ui/data"),
  inspectDataFile: (path: string, limit = 25) =>
    request<DataFileInspection>(`/api/v1/ui/data/inspect?path=${encodeURIComponent(path)}&limit=${limit}`),
  jobDefinitions: () => request<JobDefinition[]>("/api/v1/ui/job-definitions"),
  jobs: () => request<UIJob[]>("/api/v1/ui/jobs"),
  startJob: (action: string, params: Record<string, unknown>) =>
    request<UIJob>("/api/v1/ui/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action, params }),
    }),
  stopJob: (jobId: string) =>
    request<UIJob>(`/api/v1/ui/jobs/${encodeURIComponent(jobId)}/stop`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    }),
  query: (query: string, topK: number, confidenceThreshold: number) =>
    request<QueryResponse>("/api/v1/query", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query,
        top_k: topK,
        confidence_threshold: confidenceThreshold,
      }),
    }),
  decompose: (text: string) =>
    request<QueryResponse>("/api/v1/decompose", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, mode: "QUERY" }),
    }),
  codingPlan: (requestText: string, workspaceRoot: string, useModel: boolean) =>
    request<import("./types").CodingPlanResponse>("/api/v1/coding-plan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        request: requestText,
        workspace_root: workspaceRoot,
        use_model: useModel,
      }),
    }),
};

export function useRemoteData<T>(loader: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await loader();
      setData(result);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setLoading(false);
    }
  }, deps); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return { data, loading, error, refresh, setData };
}
