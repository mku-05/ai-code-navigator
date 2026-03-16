export type MetricSummary = {
  json_valid?: number;
  exact_match?: number;
  precision?: number;
  recall?: number;
  f1?: number;
  polarity_accuracy?: number;
  planning_score?: number;
  file_hit_1?: number;
  file_hit_3?: number;
  file_hit_5?: number;
  file_precision_5?: number;
  file_recall_5?: number;
  symbol_hit_1?: number;
  symbol_hit_3?: number;
  symbol_hit_5?: number;
  symbol_recall_5?: number;
  edit_file_precision?: number;
  edit_file_recall?: number;
  test_file_recall?: number;
  verification_recall?: number;
  gold_atom_count?: number;
  predicted_atom_count?: number;
  example_count?: number;
  positive_example_count?: number;
  negative_example_count?: number;
  positive_only?: MetricSummary;
  negative_only?: MetricSummary;
};

export type BenchmarkEntry = {
  label: string;
  backend: string;
  source?: string | null;
  model_path?: string | null;
  base_model_name?: string | null;
  summary?: MetricSummary;
};

export type BenchmarkArtifact = {
  name: string;
  path: string;
  modified_at: string;
  sort_metric?: string;
  leaderboard: BenchmarkEntry[];
};

export type TrainerHistoryPoint = {
  step?: number;
  epoch?: number;
  loss?: number;
  eval_loss?: number;
  learning_rate?: number;
  grad_norm?: number;
};

export type TrainerHistory = {
  path: string;
  points: TrainerHistoryPoint[];
};

export type TrainingRun = {
  name: string;
  path: string;
  modified_at: string;
  manifest?: Record<string, unknown>;
  training_metrics?: Record<string, number>;
  evaluation_metrics?: Record<string, number>;
  environment_report?: Record<string, unknown>;
  length_report?: Record<string, unknown>;
  holdout_summary?: {
    path: string;
    summary: MetricSummary;
  } | null;
  trainer_history?: TrainerHistory | null;
};

export type DataFileEntry = {
  name: string;
  path: string;
  category: string;
  record_count?: number | null;
  size_bytes: number;
  size_display: string;
  modified_at: string;
};

export type DataFilesResponse = {
  examples: DataFileEntry[];
  raw: DataFileEntry[];
  processed: DataFileEntry[];
};

export type DataSummaryEntry = {
  file_count: number;
  record_count: number;
  latest_files: DataFileEntry[];
};

export type DataFileInspectionSummary = {
  kind?: string;
  record_count?: number;
  positive_records?: number;
  negative_records?: number;
  source_counts?: Record<string, number>;
  relation_counts?: Record<string, number>;
  polarity_counts?: Record<string, number>;
  pmid_count?: number;
  abstract_count?: number;
  repo_counts?: Record<string, number>;
  difficulty_counts?: Record<string, number>;
  tag_counts?: Record<string, number>;
  tasks_with_oracle_files?: number;
  tasks_with_oracle_symbols?: number;
  tasks_with_oracle_tests?: number;
};

export type DataFileInspection = {
  name: string;
  path: string;
  suffix: string;
  size_bytes: number;
  size_display: string;
  modified_at: string;
  record_count?: number | null;
  sample?: unknown[];
  summary?: DataFileInspectionSummary;
  content?: unknown;
  text_preview?: string;
};

export type JobDefinitionField = {
  name: string;
  label: string;
  type: "text" | "number" | "textarea" | "select" | "checkbox";
  required?: boolean;
  default?: string | number | boolean;
  options?: string[];
};

export type JobDefinition = {
  category: "data-prep" | "training" | "evaluation" | string;
  action: string;
  label: string;
  description: string;
  fields: JobDefinitionField[];
};

export type UIJob = {
  job_id: string;
  action: string;
  label: string;
  command: string[];
  command_preview: string;
  params: Record<string, unknown>;
  status: string;
  created_at: string;
  started_at?: string | null;
  finished_at?: string | null;
  return_code?: number | null;
  log_path: string;
  output_tail: string;
};

export type DashboardResponse = {
  app_state: Record<string, unknown>;
  best_benchmark?: BenchmarkEntry | null;
  benchmarks: BenchmarkArtifact[];
  training_runs: TrainingRun[];
  data_summary: Record<string, DataSummaryEntry>;
  latest_holdout_summary?: {
    path: string;
    modified_at: string;
    summary: MetricSummary;
  } | null;
  jobs: UIJob[];
  job_counts?: Record<string, number>;
};

export type QueryResponse = {
  answer?: string;
  atoms?: unknown[];
  query_atoms?: unknown[];
  results?: unknown[];
  [key: string]: unknown;
};

export type CodingAtom = {
  entity: string;
  relation: string;
  target: string;
  confidence: number;
};

export type FileHit = {
  path: string;
  score: number;
  reasons: string[];
  symbols: string[];
};

export type PlanStep = {
  title: string;
  detail: string;
  files: string[];
  verification?: string[] | null;
};

export type CodingPlanResponse = {
  request: string;
  atoms: CodingAtom[];
  file_hits: FileHit[];
  steps: PlanStep[];
  metadata: Record<string, unknown>;
};
