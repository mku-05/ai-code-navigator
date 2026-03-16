import { create } from "zustand";

type WorkbenchState = {
  benchmarkMetric: string;
  trainingMetric: string;
  benchmarkArtifact?: string;
  benchmarkLabel?: string;
  trainingRun?: string;
  setBenchmarkMetric: (value: string) => void;
  setTrainingMetric: (value: string) => void;
  setBenchmarkArtifact: (value?: string) => void;
  setBenchmarkLabel: (value?: string) => void;
  setTrainingRun: (value?: string) => void;
};

export const useWorkbenchStore = create<WorkbenchState>((set) => ({
  benchmarkMetric: "summary.f1",
  trainingMetric: "holdout_summary.summary.f1",
  benchmarkArtifact: undefined,
  benchmarkLabel: undefined,
  trainingRun: undefined,
  setBenchmarkMetric: (value) => set({ benchmarkMetric: value }),
  setTrainingMetric: (value) => set({ trainingMetric: value }),
  setBenchmarkArtifact: (value) => set({ benchmarkArtifact: value, benchmarkLabel: undefined }),
  setBenchmarkLabel: (value) => set({ benchmarkLabel: value }),
  setTrainingRun: (value) => set({ trainingRun: value }),
}));
