from __future__ import annotations

import json
import mimetypes
import subprocess
import sys
import threading
from collections import Counter, deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4


WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
UI_ROOT = WORKSPACE_ROOT / "frontend" / "dist"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def iso_from_timestamp(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat()


def read_json(path: Path) -> dict[str, Any] | list[Any] | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def count_records(path: Path) -> int | None:
    if path.suffix.lower() != ".jsonl" or not path.exists():
        return None
    with path.open("r", encoding="utf-8") as handle:
        return sum(1 for _ in handle)


def format_size(size_bytes: int) -> str:
    units = ["B", "KB", "MB", "GB"]
    value = float(size_bytes)
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{int(size_bytes)} B"


def numeric_suffix(value: str) -> int:
    parts = value.rsplit("-", 1)
    if len(parts) == 2 and parts[1].isdigit():
        return int(parts[1])
    return -1


@dataclass(slots=True)
class UIJob:
    job_id: str
    action: str
    label: str
    command: list[str]
    params: dict[str, Any]
    log_path: str
    status: str = "queued"
    created_at: str = field(default_factory=now_iso)
    started_at: str | None = None
    finished_at: str | None = None
    return_code: int | None = None
    output_tail: deque[str] = field(default_factory=lambda: deque(maxlen=250), repr=False)
    process: subprocess.Popen[str] | None = field(default=None, repr=False)
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def append_output(self, line: str) -> None:
        with self.lock:
            self.output_tail.append(line.rstrip("\n"))

    def to_dict(self) -> dict[str, Any]:
        with self.lock:
            return {
                "job_id": self.job_id,
                "action": self.action,
                "label": self.label,
                "command": list(self.command),
                "command_preview": subprocess.list2cmdline(self.command),
                "params": dict(self.params),
                "status": self.status,
                "created_at": self.created_at,
                "started_at": self.started_at,
                "finished_at": self.finished_at,
                "return_code": self.return_code,
                "log_path": self.log_path,
                "output_tail": "\n".join(self.output_tail),
            }


class UIWorkbench:
    JOB_DEFINITIONS: list[dict[str, Any]] = [
        {
            "category": "data-prep",
            "action": "download_pubmed",
            "label": "Download PubMed",
            "description": "Fetch PubMed abstracts into JSONL with progress logs.",
            "fields": [
                {"name": "query", "label": "PubMed query", "type": "textarea", "required": True, "default": "metformin AND (type 2 diabetes OR hypoglycemia)"},
                {"name": "max_records", "label": "Max records", "type": "number", "required": True, "default": 500},
                {"name": "log_every", "label": "Log every N records", "type": "number", "required": True, "default": 25},
                {"name": "email", "label": "Contact email", "type": "text", "required": False, "default": ""},
                {"name": "output_path", "label": "Output path", "type": "text", "required": True, "default": "training/data/raw/pubmed_ui_download.jsonl"},
                {"name": "disable_ssl_verify", "label": "Disable SSL verify", "type": "checkbox", "required": False, "default": False},
                {"name": "ca_bundle", "label": "CA bundle", "type": "text", "required": False, "default": ""},
            ],
        },
        {
            "category": "data-prep",
            "action": "merge_jsonl_files",
            "label": "Merge JSONL Files",
            "description": "Combine multiple JSONL files into one merged output.",
            "fields": [
                {
                    "name": "input_paths",
                    "label": "Input paths",
                    "type": "textarea",
                    "required": True,
                    "default": "training/data/processed/coding_decomposer_swe200_clean_v3.jsonl\ntraining/data/processed/coding_decomposer_repo_aug_v3.jsonl",
                },
                {"name": "output_path", "label": "Output path", "type": "text", "required": True, "default": "training/data/processed/coding_decomposer_benchmarksafe_v3.jsonl"},
                {"name": "dedupe", "label": "Dedupe exact lines", "type": "checkbox", "required": False, "default": True},
            ],
        },
        {
            "category": "data-prep",
            "action": "build_negation_dataset",
            "label": "Build Negation Dataset",
            "description": "Mine negation-focused supervision from raw PubMed-like abstracts.",
            "fields": [
                {"name": "input_path", "label": "Input path", "type": "text", "required": True, "default": "training/data/raw/pubmed_large_v1_all.jsonl"},
                {"name": "output_path", "label": "Output path", "type": "text", "required": True, "default": "training/data/processed/pubmed_negation_large_v1.jsonl"},
                {"name": "domain_hint", "label": "Domain hint", "type": "text", "required": False, "default": "MEDICAL"},
                {"name": "require_negative_atom", "label": "Require NEG atom", "type": "checkbox", "required": False, "default": False},
            ],
        },
        {
            "category": "data-prep",
            "action": "build_curated_pubmed_dataset",
            "label": "Build Curated PubMed Dataset",
            "description": "Extract high-precision curated training examples from raw PubMed files.",
            "fields": [
                {
                    "name": "input_paths",
                    "label": "Input paths",
                    "type": "textarea",
                    "required": True,
                    "default": "training/data/raw/pubmed_large_v1_all.jsonl",
                },
                {"name": "output_path", "label": "Output path", "type": "text", "required": True, "default": "training/data/processed/pubmed_curated_patterns_large_v1.jsonl"},
                {"name": "domain_hint", "label": "Domain hint", "type": "text", "required": False, "default": "MEDICAL"},
            ],
        },
        {
            "category": "data-prep",
            "action": "build_hard_negative_dataset",
            "label": "Build Hard Negatives",
            "description": "Mine neutral co-occurrence negatives that currently trigger false positives.",
            "fields": [
                {
                    "name": "input_paths",
                    "label": "Input paths",
                    "type": "textarea",
                    "required": True,
                    "default": "training/data/raw/pubmed_large_v1_all.jsonl",
                },
                {"name": "output_path", "label": "Output path", "type": "text", "required": True, "default": "training/data/processed/pubmed_hard_negatives_large_v1.jsonl"},
                {"name": "domain_hint", "label": "Domain hint", "type": "text", "required": False, "default": "MEDICAL"},
                {"name": "max_records", "label": "Max records", "type": "number", "required": False, "default": 120},
            ],
        },
        {
            "category": "data-prep",
            "action": "augment_curated_examples",
            "label": "Augment Curated Examples",
            "description": "Generate templated paraphrases for strong positive seed examples.",
            "fields": [
                {
                    "name": "input_paths",
                    "label": "Input paths",
                    "type": "textarea",
                    "required": True,
                    "default": "training/data/examples/manual_gold.jsonl\ntraining/data/examples/bootstrap_seed.jsonl\ntraining/data/examples/manual_curated_train.jsonl\ntraining/data/processed/pubmed_curated_patterns_large_v1.jsonl",
                },
                {"name": "output_path", "label": "Output path", "type": "text", "required": True, "default": "training/data/processed/augmented_curated_positives_large_v1.jsonl"},
                {"name": "domain_hint", "label": "Domain hint", "type": "text", "required": False, "default": "MEDICAL"},
            ],
        },
        {
            "category": "data-prep",
            "action": "build_schema_curriculum",
            "label": "Build Schema Curriculum",
            "description": "Generate synthetic schema-following positives and negatives.",
            "fields": [
                {"name": "output_path", "label": "Output path", "type": "text", "required": True, "default": "training/data/processed/schema_curriculum_v1.jsonl"},
            ],
        },
        {
            "category": "data-prep",
            "action": "assemble_curated_training_set",
            "label": "Assemble Training Corpus",
            "description": "Assemble the final curated corpus from positives, negatives, and holdout exclusions.",
            "fields": [
                {"name": "manual_path", "label": "Manual path", "type": "text", "required": True, "default": "training/data/examples/manual_gold.jsonl"},
                {"name": "bootstrap_path", "label": "Bootstrap path", "type": "text", "required": True, "default": "training/data/examples/bootstrap_seed.jsonl"},
                {"name": "curated_path", "label": "Curated positives", "type": "text", "required": True, "default": "training/data/processed/pubmed_curated_patterns_large_v1.jsonl"},
                {
                    "name": "extra_positive_paths",
                    "label": "Extra positive paths",
                    "type": "textarea",
                    "required": False,
                    "default": "training/data/processed/augmented_curated_positives_large_v1.jsonl\ntraining/data/processed/schema_curriculum_v1.jsonl",
                },
                {
                    "name": "extra_negative_paths",
                    "label": "Extra negative paths",
                    "type": "textarea",
                    "required": False,
                    "default": "training/data/examples/manual_curated_negatives.jsonl\ntraining/data/examples/manual_false_positive_negatives.jsonl\ntraining/data/processed/pubmed_hard_negatives_large_v1.jsonl\ntraining/data/processed/schema_curriculum_v1.jsonl",
                },
                {"name": "negation_path", "label": "Negation dataset", "type": "text", "required": True, "default": "training/data/processed/pubmed_negation_large_v1.jsonl"},
                {"name": "eval_exclusion_path", "label": "Eval exclusion path", "type": "text", "required": False, "default": "training/data/examples/manual_eval_holdout.jsonl"},
                {"name": "output_path", "label": "Output path", "type": "text", "required": True, "default": "training/data/processed/curated_training_corpus_large_v2.jsonl"},
                {"name": "negative_ratio", "label": "Negative ratio", "type": "number", "required": False, "default": 0.5},
                {"name": "max_templated_positive_ratio", "label": "Max templated positive ratio", "type": "number", "required": False, "default": 1.0},
                {"name": "seed", "label": "Seed", "type": "number", "required": False, "default": 42},
            ],
        },
        {
            "category": "data-prep",
            "action": "split_dataset",
            "label": "Split Dataset",
            "description": "Create train, validation, and test JSONL files with optional stratification.",
            "fields": [
                {"name": "input_path", "label": "Input path", "type": "text", "required": True, "default": "training/data/processed/swe_bench_verified_200_decomposer.jsonl"},
                {"name": "train_output", "label": "Train output", "type": "text", "required": True, "default": "training/data/processed/swe_bench_verified_200_train.jsonl"},
                {"name": "validation_output", "label": "Validation output", "type": "text", "required": True, "default": "training/data/processed/swe_bench_verified_200_validation.jsonl"},
                {"name": "test_output", "label": "Test output", "type": "text", "required": True, "default": "training/data/processed/swe_bench_verified_200_unused_test.jsonl"},
                {"name": "validation_ratio", "label": "Validation ratio", "type": "number", "required": False, "default": 0.2},
                {"name": "test_ratio", "label": "Test ratio", "type": "number", "required": False, "default": 0.0},
                {"name": "seed", "label": "Seed", "type": "number", "required": False, "default": 42},
                {"name": "stratify", "label": "Stratify", "type": "select", "required": True, "default": "positive_negative", "options": ["positive_negative", "none"]},
            ],
        },
        {
            "category": "data-prep",
            "action": "audit_dataset",
            "label": "Audit Dataset",
            "description": "Audit label mix, polarity balance, and source balance for a dataset.",
            "fields": [
                {"name": "input_path", "label": "Input path", "type": "text", "required": True, "default": "training/data/processed/swe_bench_verified_200_decomposer.jsonl"},
                {"name": "summary_path", "label": "Summary path", "type": "text", "required": False, "default": "training/data/processed/swe_bench_verified_200_decomposer_audit.json"},
            ],
        },
        {
            "category": "data-prep",
            "action": "import_swe_bench_tasks",
            "label": "Import SWE-bench Tasks",
            "description": "Convert local or Hugging Face SWE-bench records into the coding benchmark task schema.",
            "fields": [
                {"name": "input_path", "label": "Local input path", "type": "text", "required": False, "default": ""},
                {"name": "hf_dataset_id", "label": "HF dataset id", "type": "text", "required": False, "default": "princeton-nlp/SWE-bench_Verified"},
                {"name": "hf_split", "label": "HF split", "type": "text", "required": False, "default": "test"},
                {"name": "hf_config_name", "label": "HF config", "type": "text", "required": False, "default": ""},
                {"name": "cache_dir", "label": "Cache dir", "type": "text", "required": False, "default": ""},
                {"name": "repo", "label": "Repo filter", "type": "text", "required": False, "default": ""},
                {"name": "max_records", "label": "Max records", "type": "number", "required": False, "default": 50},
                {"name": "output_path", "label": "Output path", "type": "text", "required": True, "default": "training/data/processed/swe_bench_verified_tasks.jsonl"},
                {"name": "disable_ssl_verify", "label": "Disable SSL verify", "type": "checkbox", "required": False, "default": False},
                {"name": "ca_bundle", "label": "CA bundle", "type": "text", "required": False, "default": ""},
            ],
        },
        {
            "category": "data-prep",
            "action": "prepare_coding_scale_run",
            "label": "Prepare Coding Scale Run",
            "description": "Lock a coding benchmark split, build augmented repo supervision, merge with SWE supervision, and split train/validation.",
            "fields": [
                {"name": "swe_supervision_path", "label": "SWE supervision", "type": "text", "required": True, "default": "training/data/processed/coding_decomposer_swe200_clean_v3.jsonl"},
                {"name": "benchmark_pool_path", "label": "Benchmark pool", "type": "text", "required": True, "default": "training/data/examples/coding_benchmark_pool_v3.jsonl"},
                {"name": "public_benchmark_path", "label": "Public benchmark", "type": "text", "required": True, "default": "training/data/examples/coding_benchmark_public_v3.jsonl"},
                {"name": "holdout_output_path", "label": "Locked holdout", "type": "text", "required": True, "default": "training/data/holdout/coding_holdout_locked_v3.jsonl"},
                {
                    "name": "repo_task_paths",
                    "label": "Repo task paths",
                    "type": "textarea",
                    "required": True,
                    "default": "training/data/examples/coding_repo_train_v1.jsonl\ntraining/data/examples/coding_repo_train_v2.jsonl\ntraining/data/examples/coding_repo_train_v3.jsonl",
                },
                {"name": "repo_aug_output_path", "label": "Repo supervision output", "type": "text", "required": True, "default": "training/data/processed/coding_decomposer_repo_aug_v3.jsonl"},
                {"name": "merged_output_path", "label": "Merged corpus output", "type": "text", "required": True, "default": "training/data/processed/coding_decomposer_benchmarksafe_v3.jsonl"},
                {"name": "train_output_path", "label": "Train output", "type": "text", "required": True, "default": "training/data/processed/coding_decomposer_benchmarksafe_v3_train.jsonl"},
                {"name": "validation_output_path", "label": "Validation output", "type": "text", "required": True, "default": "training/data/processed/coding_decomposer_benchmarksafe_v3_validation.jsonl"},
                {"name": "test_output_path", "label": "Test output", "type": "text", "required": True, "default": "training/data/processed/coding_decomposer_benchmarksafe_v3_unused_test.jsonl"},
                {"name": "holdout_ratio", "label": "Holdout ratio", "type": "number", "required": False, "default": 0.35},
                {"name": "validation_ratio", "label": "Validation ratio", "type": "number", "required": False, "default": 0.15},
                {"name": "test_ratio", "label": "Test ratio", "type": "number", "required": False, "default": 0.0},
                {"name": "seed", "label": "Seed", "type": "number", "required": False, "default": 42},
                {"name": "augment", "label": "Augment prompts", "type": "checkbox", "required": False, "default": True},
            ],
        },
        {
            "category": "data-prep",
            "action": "audit_coding_tasks",
            "label": "Audit Coding Tasks",
            "description": "Audit coding benchmark task coverage, difficulty mix, and repo distribution.",
            "fields": [
                {"name": "input_path", "label": "Input path", "type": "text", "required": True, "default": "training/data/examples/coding_benchmark_pool_v3.jsonl"},
            ],
        },
        {
            "category": "data-prep",
            "action": "lock_coding_holdout",
            "label": "Lock Coding Holdout",
            "description": "Split a coding task file into public and locked holdout JSONL files.",
            "fields": [
                {"name": "input_path", "label": "Input path", "type": "text", "required": True, "default": "training/data/examples/coding_benchmark_pool_v3.jsonl"},
                {"name": "public_output", "label": "Public output", "type": "text", "required": True, "default": "training/data/examples/coding_benchmark_public_v3.jsonl"},
                {"name": "holdout_output", "label": "Holdout output", "type": "text", "required": True, "default": "training/data/holdout/coding_holdout_locked_v3.jsonl"},
                {"name": "holdout_ratio", "label": "Holdout ratio", "type": "number", "required": False, "default": 0.35},
                {"name": "seed", "label": "Seed", "type": "number", "required": False, "default": 42},
            ],
        },
        {
            "category": "data-prep",
            "action": "build_coding_decomposer_dataset",
            "label": "Build Coding Training Dataset",
            "description": "Convert coding benchmark tasks into supervised decomposer records for model training.",
            "fields": [
                {
                    "name": "input_paths",
                    "label": "Input paths",
                    "type": "textarea",
                    "required": True,
                    "default": "training/data/examples/coding_benchmark_public_v3.jsonl\ntraining/data/examples/coding_repo_train_v1.jsonl\ntraining/data/examples/coding_repo_train_v2.jsonl\ntraining/data/examples/coding_repo_train_v3.jsonl",
                },
                {"name": "output_path", "label": "Output path", "type": "text", "required": True, "default": "training/data/processed/coding_decomposer_repo_aug_v3.jsonl"},
                {"name": "repo", "label": "Repo filter", "type": "text", "required": False, "default": ""},
                {"name": "max_records", "label": "Max records", "type": "number", "required": False, "default": ""},
                {"name": "augment", "label": "Augment prompts", "type": "checkbox", "required": False, "default": True},
            ],
        },
        {
            "category": "training",
            "action": "train_decomposer",
            "label": "Train Model",
            "description": "Launch LoRA training for the coding decomposer.",
            "fields": [
                {"name": "train_path", "label": "Train dataset", "type": "text", "required": True, "default": "training/data/processed/coding_decomposer_benchmarksafe_v3_train.jsonl"},
                {"name": "validation_path", "label": "Validation dataset", "type": "text", "required": True, "default": "training/data/processed/coding_decomposer_benchmarksafe_v3_validation.jsonl"},
                {"name": "output_dir", "label": "Output dir", "type": "text", "required": True, "default": "artifacts/coding-decomposer-qwen-benchsafe-v3-next"},
                {"name": "model_name", "label": "Base model", "type": "text", "required": True, "default": r"C:\models\Qwen2.5-0.5B"},
                {"name": "profile", "label": "Profile", "type": "select", "required": True, "default": "fast", "options": ["default", "fast", "faster"]},
                {"name": "use_lora", "label": "Use LoRA", "type": "checkbox", "required": False, "default": True},
                {"name": "epochs", "label": "Epoch override", "type": "number", "required": False, "default": ""},
                {"name": "max_length", "label": "Max length override", "type": "number", "required": False, "default": 448},
                {"name": "early_stopping_patience", "label": "Early stopping patience", "type": "number", "required": False, "default": 1},
                {"name": "disable_ssl_verify", "label": "Disable SSL verify", "type": "checkbox", "required": False, "default": False},
                {"name": "ca_bundle", "label": "CA bundle", "type": "text", "required": False, "default": ""},
            ],
        },
        {
            "category": "evaluation",
            "action": "evaluate_decomposer",
            "label": "Evaluate Model",
            "description": "Evaluate a rule-based or model-backed decomposer on a holdout set.",
            "fields": [
                {"name": "dataset_path", "label": "Dataset path", "type": "text", "required": True, "default": "training/data/examples/manual_eval_holdout.jsonl"},
                {"name": "backend", "label": "Backend", "type": "select", "required": True, "default": "model", "options": ["model", "rule-based"]},
                {"name": "model_path", "label": "Model path", "type": "text", "required": False, "default": "artifacts/decomposer-qwen-run9-curated-v3"},
                {"name": "base_model_name", "label": "Base model", "type": "text", "required": False, "default": r"C:\models\Qwen2.5-0.5B"},
                {"name": "summary_path", "label": "Summary output", "type": "text", "required": False, "default": "training/data/processed/ui_eval_summary.json"},
                {"name": "output_path", "label": "Predictions output", "type": "text", "required": False, "default": "training/data/processed/ui_eval_predictions.jsonl"},
                {"name": "disable_ssl_verify", "label": "Disable SSL verify", "type": "checkbox", "required": False, "default": False},
                {"name": "ca_bundle", "label": "CA bundle", "type": "text", "required": False, "default": ""},
            ],
        },
        {
            "category": "evaluation",
            "action": "benchmark_decomposers",
            "label": "Run Benchmark",
            "description": "Benchmark multiple decomposer backends on the same holdout.",
            "fields": [
                {"name": "dataset_path", "label": "Dataset path", "type": "text", "required": True, "default": "training/data/examples/manual_eval_holdout.jsonl"},
                {"name": "output_dir", "label": "Output dir", "type": "text", "required": True, "default": "artifacts/benchmark-ui-run"},
                {"name": "sort_metric", "label": "Sort metric", "type": "text", "required": False, "default": "f1"},
                {
                    "name": "specs",
                    "label": "Specs",
                    "type": "textarea",
                    "required": True,
                    "default": "\n".join(
                        [
                            "rules::rule-based",
                            r"base_qwen::model::C:\models\Qwen2.5-0.5B",
                            r"run9::model::artifacts\decomposer-qwen-run9-curated-v3::C:\models\Qwen2.5-0.5B",
                        ]
                    ),
                },
                {"name": "disable_ssl_verify", "label": "Disable SSL verify", "type": "checkbox", "required": False, "default": False},
                {"name": "ca_bundle", "label": "CA bundle", "type": "text", "required": False, "default": ""},
            ],
        },
        {
            "category": "evaluation",
            "action": "check_training_readiness",
            "label": "Check Readiness",
            "description": "Run the scale-readiness gate on the current corpus and holdout.",
            "fields": [
                {"name": "corpus_path", "label": "Corpus path", "type": "text", "required": True, "default": "training/data/processed/curated_training_corpus_large_v2.jsonl"},
                {"name": "holdout_path", "label": "Holdout path", "type": "text", "required": True, "default": "training/data/examples/manual_eval_holdout.jsonl"},
                {"name": "evaluation_summary_path", "label": "Evaluation summary", "type": "text", "required": True, "default": "training/data/processed/decomposer-qwen-large-v2-holdout-summary.json"},
            ],
        },
        {
            "category": "evaluation",
            "action": "package_coding_benchmark_bundle",
            "label": "Package Benchmark Bundle",
            "description": "Copy a locked benchmark dataset plus blank prediction template for external-agent comparisons.",
            "fields": [
                {"name": "dataset_path", "label": "Dataset path", "type": "text", "required": True, "default": "training/data/holdout/coding_holdout_locked_v3.jsonl"},
                {"name": "output_dir", "label": "Output dir", "type": "text", "required": True, "default": "artifacts/coding-benchmark-bundles/holdout_v3"},
                {"name": "template_label", "label": "Template label", "type": "text", "required": False, "default": "external-template"},
            ],
        },
        {
            "category": "evaluation",
            "action": "benchmark_coding_agents",
            "label": "Run Coding Benchmark",
            "description": "Benchmark decomposition-first planning against coding baselines on coding task datasets.",
            "fields": [
                {"name": "dataset_path", "label": "Dataset path", "type": "text", "required": True, "default": "training/data/examples/coding_benchmark_public_v3.jsonl"},
                {"name": "output_dir", "label": "Output dir", "type": "text", "required": True, "default": "artifacts/coding-benchmark-v3-ui-run"},
                {"name": "sort_metric", "label": "Sort metric", "type": "text", "required": False, "default": "planning_score"},
                {
                    "name": "specs",
                    "label": "Specs",
                    "type": "textarea",
                    "required": True,
                    "default": "\n".join(
                        [
                            "decomp::decomposition-first::.",
                            "search::search-only::.",
                            r"model::model-decomposer::artifacts/coding-decomposer-qwen-swe200-v2|C:\models\Qwen2.5-0.5B|.",
                            r"benchsafe_v3::model-decomposer::artifacts/coding-decomposer-qwen-benchsafe-v3|C:\models\Qwen2.5-0.5B|.",
                        ]
                    ),
                },
            ],
        },
        {
            "category": "evaluation",
            "action": "export_coding_predictions",
            "label": "Export Coding Predictions",
            "description": "Export a prediction-file JSONL for the coding benchmark or generate a blank template for external agents.",
            "fields": [
                {"name": "dataset_path", "label": "Dataset path", "type": "text", "required": True, "default": "training/data/holdout/coding_holdout_locked_v3.jsonl"},
                {"name": "output_path", "label": "Output path", "type": "text", "required": True, "default": "artifacts/coding-predictions/holdout_v3_template.jsonl"},
                {"name": "label", "label": "Label", "type": "text", "required": True, "default": "external-template"},
                {"name": "backend", "label": "Backend", "type": "select", "required": True, "default": "model-decomposer", "options": ["decomposition-first", "search-only", "model-decomposer", "template"]},
                {"name": "source", "label": "Source workspace", "type": "text", "required": False, "default": r"artifacts/coding-decomposer-qwen-benchsafe-v3|C:\models\Qwen2.5-0.5B|."},
            ],
        },
        {
            "category": "evaluation",
            "action": "export_ollama_coding_predictions",
            "label": "Export Ollama Predictions",
            "description": "Run a local Ollama model against the locked coding benchmark and save a prediction-file JSONL.",
            "fields": [
                {"name": "dataset_path", "label": "Dataset path", "type": "text", "required": True, "default": "training/data/holdout/coding_holdout_locked_v3.jsonl"},
                {"name": "output_path", "label": "Output path", "type": "text", "required": True, "default": "artifacts/coding-predictions/holdout_v3_ollama_qwen14b.jsonl"},
                {"name": "model", "label": "Ollama model", "type": "text", "required": True, "default": "qwen2.5:14b"},
                {"name": "label", "label": "Label", "type": "text", "required": True, "default": "ollama-qwen14b"},
                {"name": "workspace_root", "label": "Workspace root", "type": "text", "required": False, "default": "."},
                {"name": "candidate_file_limit", "label": "Candidate files", "type": "number", "required": False, "default": 8},
                {"name": "candidate_test_limit", "label": "Candidate tests", "type": "number", "required": False, "default": 4},
                {"name": "num_predict", "label": "Max generated tokens", "type": "number", "required": False, "default": 384},
                {"name": "temperature", "label": "Temperature", "type": "number", "required": False, "default": 0.0},
                {"name": "timeout_seconds", "label": "Timeout seconds", "type": "number", "required": False, "default": 180},
                {"name": "log_every", "label": "Log every N tasks", "type": "number", "required": False, "default": 1},
            ],
        },
    ]
    VISIBLE_JOB_ACTIONS = {
        "import_swe_bench_tasks",
        "audit_coding_tasks",
        "lock_coding_holdout",
        "prepare_coding_scale_run",
        "build_coding_decomposer_dataset",
        "merge_jsonl_files",
        "split_dataset",
        "audit_dataset",
        "train_decomposer",
        "package_coding_benchmark_bundle",
        "benchmark_coding_agents",
        "export_coding_predictions",
        "export_ollama_coding_predictions",
    }

    def __init__(
        self,
        app: Any,
        *,
        workspace_root: str | Path | None = None,
        ui_root: str | Path | None = None,
    ) -> None:
        self.app = app
        self.workspace_root = Path(workspace_root or WORKSPACE_ROOT)
        self.ui_root = Path(ui_root or UI_ROOT)
        self.artifacts_root = self.workspace_root / "artifacts"
        self.training_data_root = self.workspace_root / "training" / "data"
        self.job_logs_root = self.artifacts_root / "ui-jobs"
        self.python_executable = sys.executable
        self._jobs: dict[str, UIJob] = {}
        self._jobs_lock = threading.Lock()

    def dashboard(self) -> dict[str, Any]:
        benchmarks = self.list_benchmarks()
        training_runs = self.list_training_runs()
        jobs = self.list_jobs()
        return {
            "app_state": self.app.state(),
            "best_benchmark": benchmarks[0]["leaderboard"][0] if benchmarks and benchmarks[0]["leaderboard"] else None,
            "benchmarks": benchmarks[:3],
            "training_runs": training_runs[:8],
            "data_summary": self.data_summary(),
            "latest_holdout_summary": self.latest_holdout_summary(),
            "jobs": jobs[:10],
            "job_counts": dict(Counter(job["status"] for job in jobs)),
        }

    def list_benchmarks(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        if not self.artifacts_root.exists():
            return items
        for directory in sorted(self.artifacts_root.iterdir(), key=lambda entry: entry.stat().st_mtime, reverse=True):
            leaderboard_path = directory / "leaderboard.json"
            payload = read_json(leaderboard_path)
            if not isinstance(payload, dict) or "leaderboard" not in payload:
                continue
            items.append(
                {
                    "name": directory.name,
                    "path": self._relative(directory),
                    "modified_at": iso_from_timestamp(directory.stat().st_mtime),
                    "sort_metric": payload.get("sort_metric"),
                    "leaderboard": payload.get("leaderboard", []),
                }
            )
        return items

    def list_training_runs(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        if not self.artifacts_root.exists():
            return items
        for directory in sorted(self.artifacts_root.iterdir(), key=lambda entry: entry.stat().st_mtime, reverse=True):
            manifest = read_json(directory / "training_manifest.json")
            if not isinstance(manifest, dict):
                continue
            items.append(
                {
                    "name": directory.name,
                    "path": self._relative(directory),
                    "modified_at": iso_from_timestamp(directory.stat().st_mtime),
                    "manifest": manifest,
                    "training_metrics": read_json(directory / "training_metrics.json") or {},
                    "evaluation_metrics": read_json(directory / "evaluation_metrics.json") or {},
                    "environment_report": read_json(directory / "environment_report.json") or {},
                    "length_report": read_json(directory / "length_report.json") or {},
                    "holdout_summary": self._find_holdout_summary(directory.name),
                    "trainer_history": self._load_trainer_history(directory, manifest),
                }
            )
        return items

    def list_data_files(self) -> dict[str, list[dict[str, Any]]]:
        return {
            "examples": self._scan_data_directory(self.training_data_root / "examples", "examples"),
            "raw": self._scan_data_directory(self.training_data_root / "raw", "raw"),
            "processed": self._scan_data_directory(self.training_data_root / "processed", "processed"),
        }

    def inspect_data_file(self, relative_path: str, limit: int = 25) -> dict[str, Any]:
        path = self._resolve_workspace_file(relative_path)
        allowed_roots = [self.training_data_root.resolve(), self.artifacts_root.resolve()]
        if not any(path == root or root in path.parents for root in allowed_roots):
            raise FileNotFoundError(relative_path)
        if not path.exists() or not path.is_file():
            raise FileNotFoundError(relative_path)

        stat = path.stat()
        payload: dict[str, Any] = {
            "name": path.name,
            "path": self._relative(path),
            "suffix": path.suffix.lower(),
            "size_bytes": stat.st_size,
            "size_display": format_size(stat.st_size),
            "modified_at": iso_from_timestamp(stat.st_mtime),
            "record_count": count_records(path),
        }

        if path.suffix.lower() == ".json":
            payload["content"] = read_json(path)
            return payload

        if path.suffix.lower() != ".jsonl":
            payload["text_preview"] = path.read_text(encoding="utf-8")[:4000]
            return payload

        sample: list[Any] = []
        records: list[dict[str, Any]] = []
        with path.open("r", encoding="utf-8") as handle:
            for index, line in enumerate(handle):
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    record = json.loads(stripped)
                except json.JSONDecodeError:
                    record = {"raw": stripped}
                if len(sample) < limit:
                    sample.append(record)
                if isinstance(record, dict):
                    records.append(record)
                if index >= 2000 and len(sample) >= limit:
                    break
        payload["sample"] = sample
        if records:
            payload["summary"] = self._summarize_jsonl_records(records)
        return payload

    def data_summary(self) -> dict[str, Any]:
        files = self.list_data_files()
        return {
            category: {
                "file_count": len(entries),
                "record_count": sum(entry["record_count"] or 0 for entry in entries),
                "latest_files": entries[:5],
            }
            for category, entries in files.items()
        }

    def latest_holdout_summary(self) -> dict[str, Any] | None:
        processed_dir = self.training_data_root / "processed"
        if not processed_dir.exists():
            return None
        matches = sorted(processed_dir.glob("*holdout*_summary.json"), key=lambda path: path.stat().st_mtime, reverse=True)
        for path in matches:
            payload = read_json(path)
            if isinstance(payload, dict):
                return {
                    "path": self._relative(path),
                    "modified_at": iso_from_timestamp(path.stat().st_mtime),
                    "summary": payload,
                }
        return None

    def job_definitions(self) -> list[dict[str, Any]]:
        return [definition for definition in self.JOB_DEFINITIONS if definition["action"] in self.VISIBLE_JOB_ACTIONS]

    def list_jobs(self) -> list[dict[str, Any]]:
        with self._jobs_lock:
            jobs = [job.to_dict() for job in self._jobs.values()]
        return sorted(jobs, key=lambda payload: payload["created_at"], reverse=True)

    def get_job(self, job_id: str) -> dict[str, Any]:
        with self._jobs_lock:
            job = self._jobs.get(job_id)
        if job is None:
            raise KeyError(job_id)
        return job.to_dict()

    def start_job(self, action: str, params: dict[str, Any]) -> dict[str, Any]:
        definition = self._job_definition(action)
        command = self._build_command(action, params)
        job_id = str(uuid4())
        self.job_logs_root.mkdir(parents=True, exist_ok=True)
        log_path = self.job_logs_root / f"{job_id}_{action}.log"
        job = UIJob(
            job_id=job_id,
            action=action,
            label=definition["label"],
            command=command,
            params=params,
            log_path=self._relative(log_path),
        )
        process = subprocess.Popen(
            command,
            cwd=str(self.workspace_root),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        job.process = process
        job.status = "running"
        job.started_at = now_iso()
        with self._jobs_lock:
            self._jobs[job_id] = job
        worker = threading.Thread(target=self._collect_job_output, args=(job, log_path), daemon=True)
        worker.start()
        return job.to_dict()

    def stop_job(self, job_id: str) -> dict[str, Any]:
        with self._jobs_lock:
            job = self._jobs.get(job_id)
        if job is None:
            raise KeyError(job_id)
        if job.process is None or job.process.poll() is not None:
            return job.to_dict()
        with job.lock:
            job.status = "stopping"
        job.process.terminate()
        return job.to_dict()

    def coding_plan(self, request: str, workspace_root: str = ".", use_model: bool = False) -> dict[str, Any]:
        """Generate a coding plan for a given task."""
        from .coding_agent import CodingAgent
        from .model_coding_decomposer import ModelBackedCodeDecomposer

        # Initialize decomposer
        decomposer = None
        if use_model:
            model_path = self.artifacts_root / "coding-decomposer-qwen-swe200-v2"
            if model_path.exists():
                try:
                    decomposer = ModelBackedCodeDecomposer(
                        model_path=model_path,
                        base_model_name="C:/models/Qwen2.5-0.5B",  # TODO: Make configurable
                        max_new_tokens=384,
                        temperature=0.0,
                        fallback_to_rules=True,
                    )
                except Exception:
                    # Fall back to rule-based
                    pass

        # Create agent
        agent = CodingAgent(
            workspace_root=workspace_root,
            decomposer=decomposer,
        )

        # Generate plan
        plan = agent.plan_request(request)

        # Convert to dict
        return {
            "request": plan.request,
            "atoms": [
                {
                    "entity": atom.entity,
                    "relation": atom.relation,
                    "target": atom.target,
                    "confidence": atom.confidence,
                }
                for atom in plan.atoms
            ],
            "file_hits": [
                {
                    "path": hit.path,
                    "score": hit.score,
                    "reasons": hit.reasons,
                    "symbols": hit.symbols,
                }
                for hit in plan.file_hits
            ],
            "steps": [
                {
                    "title": step.title,
                    "detail": step.detail,
                    "files": step.files,
                    "verification": step.verification,
                }
                for step in plan.steps
            ],
            "metadata": plan.metadata,
        }

    def read_ui_asset(self, relative_path: str) -> tuple[bytes, str]:
        if not self.ui_root.exists():
            raise FileNotFoundError("Frontend build not found. Run `npm --prefix frontend run build` first.")

        relative = relative_path.strip("/")
        if relative.startswith("ui/"):
            relative = relative.removeprefix("ui/")
        if relative == "ui":
            relative = ""
        target_name = relative or "index.html"
        asset_path = (self.ui_root / target_name).resolve()
        ui_root = self.ui_root.resolve()
        if ui_root not in asset_path.parents and asset_path != ui_root:
            raise FileNotFoundError(relative_path)

        if asset_path.exists() and asset_path.is_file():
            content_type = mimetypes.guess_type(str(asset_path))[0] or "application/octet-stream"
            return asset_path.read_bytes(), content_type

        if Path(target_name).suffix:
            raise FileNotFoundError(relative_path)

        index_path = self.ui_root / "index.html"
        if not index_path.exists():
            raise FileNotFoundError("Frontend build is missing index.html. Run `npm --prefix frontend run build`.")
        return index_path.read_bytes(), "text/html"

    def _find_holdout_summary(self, run_name: str) -> dict[str, Any] | None:
        processed_dir = self.training_data_root / "processed"
        if not processed_dir.exists():
            return None
        variants = {
            run_name,
            run_name.replace("-", "_"),
            run_name.removeprefix("decomposer-qwen-"),
            run_name.removeprefix("decomposer-qwen-").replace("-", "_"),
            run_name.removeprefix("decomposer-"),
            run_name.removeprefix("decomposer-").replace("-", "_"),
        }
        for variant in variants:
            if not variant:
                continue
            matches = sorted(processed_dir.glob(f"*{variant}*summary.json"), key=lambda path: path.stat().st_mtime, reverse=True)
            for path in matches:
                payload = read_json(path)
                if isinstance(payload, dict):
                    return {
                        "path": self._relative(path),
                        "summary": payload,
                    }
        return None

    def _load_trainer_history(self, directory: Path, manifest: dict[str, Any]) -> dict[str, Any] | None:
        candidates: list[Path] = []
        best_checkpoint = manifest.get("best_model_checkpoint")
        if isinstance(best_checkpoint, str) and best_checkpoint.strip():
            best_path = Path(best_checkpoint)
            if not best_path.is_absolute():
                best_path = (self.workspace_root / best_path).resolve()
            candidates.append(best_path / "trainer_state.json" if best_path.is_dir() else best_path)

        candidates.append(directory / "trainer_state.json")
        candidates.extend(
            sorted(
                directory.glob("checkpoint-*/trainer_state.json"),
                key=lambda path: numeric_suffix(path.parent.name),
                reverse=True,
            )
        )

        seen: set[Path] = set()
        for candidate in candidates:
            resolved = candidate.resolve()
            if resolved in seen or not candidate.exists():
                continue
            seen.add(resolved)
            payload = read_json(candidate)
            if not isinstance(payload, dict):
                continue
            points = []
            for entry in payload.get("log_history", []):
                if not isinstance(entry, dict):
                    continue
                point = {
                    key: entry[key]
                    for key in ("step", "epoch", "loss", "eval_loss", "learning_rate", "grad_norm")
                    if key in entry
                }
                if "loss" in point or "eval_loss" in point:
                    points.append(point)
            if points:
                return {
                    "path": self._relative(candidate),
                    "points": points,
                }
        return None

    def _scan_data_directory(self, directory: Path, category: str) -> list[dict[str, Any]]:
        if not directory.exists():
            return []
        entries = []
        for path in sorted(directory.iterdir(), key=lambda item: item.stat().st_mtime, reverse=True):
            if not path.is_file():
                continue
            stat = path.stat()
            entries.append(
                {
                    "name": path.name,
                    "path": self._relative(path),
                    "category": category,
                    "record_count": count_records(path),
                    "size_bytes": stat.st_size,
                    "size_display": format_size(stat.st_size),
                    "modified_at": iso_from_timestamp(stat.st_mtime),
                }
            )
        return entries

    def _summarize_jsonl_records(self, records: list[dict[str, Any]]) -> dict[str, Any]:
        summary: dict[str, Any] = {"record_count": len(records)}
        if not records:
            return summary
        if all("atoms" in record and "text" in record for record in records):
            source_counts = Counter()
            relation_counts = Counter()
            polarity_counts = Counter()
            positive_records = 0
            negative_records = 0
            coding_schema_records = 0
            for record in records:
                atoms = record.get("atoms", [])
                if atoms:
                    positive_records += 1
                else:
                    negative_records += 1
                if str(record.get("task_schema") or "").lower() == "coding":
                    coding_schema_records += 1
                source_counts[record.get("metadata", {}).get("label_source", "unknown")] += 1
                for atom in atoms:
                    relation_counts[atom.get("relation", "UNKNOWN")] += 1
                    polarity_counts[atom.get("polarity", "UNKNOWN")] += 1
            summary.update(
                {
                    "kind": "coding-supervision" if coding_schema_records == len(records) else "sdi-supervision",
                    "positive_records": positive_records,
                    "negative_records": negative_records,
                    "source_counts": dict(source_counts),
                    "relation_counts": dict(relation_counts),
                    "polarity_counts": dict(polarity_counts),
                }
            )
            return summary
        if all("instruction" in record and "oracle_files" in record for record in records):
            repo_counts = Counter(record.get("repo", "unknown") for record in records)
            difficulty_counts = Counter(record.get("difficulty", "unspecified") or "unspecified" for record in records)
            tag_counts = Counter(tag for record in records for tag in record.get("tags", []))
            summary.update(
                {
                    "kind": "coding-tasks",
                    "repo_counts": dict(repo_counts),
                    "difficulty_counts": dict(difficulty_counts),
                    "tag_counts": dict(tag_counts),
                    "tasks_with_oracle_files": sum(1 for record in records if record.get("oracle_files")),
                    "tasks_with_oracle_symbols": sum(1 for record in records if record.get("oracle_symbols")),
                    "tasks_with_oracle_tests": sum(1 for record in records if record.get("oracle_test_files")),
                }
            )
            return summary
        if all("abstract" in record or "pmid" in record for record in records):
            summary.update(
                {
                    "kind": "pubmed-raw",
                    "pmid_count": sum(1 for record in records if record.get("pmid")),
                    "abstract_count": sum(1 for record in records if record.get("abstract")),
                }
            )
            return summary
        summary["kind"] = "jsonl"
        return summary

    def _job_definition(self, action: str) -> dict[str, Any]:
        for definition in self.JOB_DEFINITIONS:
            if definition["action"] == action:
                return definition
        raise ValueError(f"Unsupported action: {action}")

    def _build_command(self, action: str, params: dict[str, Any]) -> list[str]:
        if action == "download_pubmed":
            command = [
                self.python_executable,
                "training/scripts/download_real_data.py",
                "pubmed",
                "--query",
                self._required_text(params, "query"),
                "--max-records",
                self._required_number(params, "max_records"),
                "--log-every",
                self._required_number(params, "log_every"),
                "--output-path",
                self._required_text(params, "output_path"),
            ]
            self._append_optional(command, "--email", params.get("email"))
            self._append_optional(command, "--ca-bundle", params.get("ca_bundle"))
            if self._truthy(params.get("disable_ssl_verify")):
                command.append("--disable-ssl-verify")
            return command

        if action == "merge_jsonl_files":
            command = [self.python_executable, "training/scripts/merge_jsonl_files.py"]
            command.extend(["--input-path", *self._required_path_list(params, "input_paths")])
            command.extend(["--output-path", self._required_text(params, "output_path")])
            if self._truthy(params.get("dedupe")):
                command.append("--dedupe")
            return command

        if action == "build_negation_dataset":
            command = [
                self.python_executable,
                "training/scripts/build_negation_dataset.py",
                "--input-path",
                self._required_text(params, "input_path"),
                "--output-path",
                self._required_text(params, "output_path"),
            ]
            self._append_optional(command, "--domain-hint", params.get("domain_hint"))
            if self._truthy(params.get("require_negative_atom")):
                command.append("--require-negative-atom")
            return command

        if action == "build_curated_pubmed_dataset":
            command = [self.python_executable, "training/scripts/build_curated_pubmed_dataset.py"]
            command.extend(["--input-path", *self._required_path_list(params, "input_paths")])
            command.extend(["--output-path", self._required_text(params, "output_path")])
            self._append_optional(command, "--domain-hint", params.get("domain_hint"))
            return command

        if action == "build_hard_negative_dataset":
            command = [self.python_executable, "training/scripts/build_hard_negative_dataset.py"]
            command.extend(["--input-path", *self._required_path_list(params, "input_paths")])
            command.extend(["--output-path", self._required_text(params, "output_path")])
            self._append_optional(command, "--domain-hint", params.get("domain_hint"))
            self._append_optional(command, "--max-records", params.get("max_records"))
            return command

        if action == "augment_curated_examples":
            command = [self.python_executable, "training/scripts/augment_curated_examples.py"]
            command.extend(["--input-path", *self._required_path_list(params, "input_paths")])
            command.extend(["--output-path", self._required_text(params, "output_path")])
            self._append_optional(command, "--domain-hint", params.get("domain_hint"))
            return command

        if action == "build_schema_curriculum":
            return [
                self.python_executable,
                "training/scripts/build_schema_curriculum.py",
                "--output-path",
                self._required_text(params, "output_path"),
            ]

        if action == "assemble_curated_training_set":
            command = [
                self.python_executable,
                "training/scripts/assemble_curated_training_set.py",
                "--manual-path",
                self._required_text(params, "manual_path"),
                "--bootstrap-path",
                self._required_text(params, "bootstrap_path"),
                "--curated-path",
                self._required_text(params, "curated_path"),
                "--negation-path",
                self._required_text(params, "negation_path"),
                "--output-path",
                self._required_text(params, "output_path"),
            ]
            extra_positive = self._optional_path_list(params.get("extra_positive_paths"))
            if extra_positive:
                command.extend(["--extra-positive-paths", *extra_positive])
            extra_negative = self._optional_path_list(params.get("extra_negative_paths"))
            if extra_negative:
                command.extend(["--extra-negative-paths", *extra_negative])
            self._append_optional(command, "--eval-exclusion-path", params.get("eval_exclusion_path"))
            self._append_optional(command, "--negative-ratio", params.get("negative_ratio"))
            self._append_optional(command, "--max-templated-positive-ratio", params.get("max_templated_positive_ratio"))
            self._append_optional(command, "--seed", params.get("seed"))
            return command

        if action == "split_dataset":
            command = [
                self.python_executable,
                "training/scripts/split_dataset.py",
                "--input-path",
                self._required_text(params, "input_path"),
                "--train-output",
                self._required_text(params, "train_output"),
                "--validation-output",
                self._required_text(params, "validation_output"),
                "--test-output",
                self._required_text(params, "test_output"),
            ]
            self._append_optional(command, "--validation-ratio", params.get("validation_ratio"))
            self._append_optional(command, "--test-ratio", params.get("test_ratio"))
            self._append_optional(command, "--seed", params.get("seed"))
            self._append_optional(command, "--stratify", params.get("stratify"))
            return command

        if action == "audit_dataset":
            command = [
                self.python_executable,
                "training/scripts/audit_dataset.py",
                "--input-path",
                self._required_text(params, "input_path"),
            ]
            self._append_optional(command, "--summary-path", params.get("summary_path"))
            return command

        if action == "import_swe_bench_tasks":
            command = [
                self.python_executable,
                "training/scripts/import_swe_bench_tasks.py",
                "--output-path",
                self._required_text(params, "output_path"),
            ]
            self._append_optional(command, "--input-path", params.get("input_path"))
            self._append_optional(command, "--hf-dataset-id", params.get("hf_dataset_id"))
            self._append_optional(command, "--hf-split", params.get("hf_split"))
            self._append_optional(command, "--hf-config-name", params.get("hf_config_name"))
            self._append_optional(command, "--cache-dir", params.get("cache_dir"))
            self._append_optional(command, "--repo", params.get("repo"))
            self._append_optional(command, "--max-records", params.get("max_records"))
            self._append_optional(command, "--ca-bundle", params.get("ca_bundle"))
            if self._truthy(params.get("disable_ssl_verify")):
                command.append("--disable-ssl-verify")
            return command

        if action == "audit_coding_tasks":
            return [
                self.python_executable,
                "training/scripts/audit_coding_tasks.py",
                "--input-path",
                self._required_text(params, "input_path"),
            ]

        if action == "prepare_coding_scale_run":
            command = [
                self.python_executable,
                "training/scripts/prepare_coding_scale_run.py",
                "--swe-supervision-path",
                self._required_text(params, "swe_supervision_path"),
                "--benchmark-pool-path",
                self._required_text(params, "benchmark_pool_path"),
                "--public-benchmark-path",
                self._required_text(params, "public_benchmark_path"),
                "--holdout-output-path",
                self._required_text(params, "holdout_output_path"),
                "--repo-aug-output-path",
                self._required_text(params, "repo_aug_output_path"),
                "--merged-output-path",
                self._required_text(params, "merged_output_path"),
                "--train-output-path",
                self._required_text(params, "train_output_path"),
                "--validation-output-path",
                self._required_text(params, "validation_output_path"),
                "--test-output-path",
                self._required_text(params, "test_output_path"),
            ]
            for repo_task_path in self._required_path_list(params, "repo_task_paths"):
                command.extend(["--repo-task-path", repo_task_path])
            self._append_optional(command, "--holdout-ratio", params.get("holdout_ratio"))
            self._append_optional(command, "--validation-ratio", params.get("validation_ratio"))
            self._append_optional(command, "--test-ratio", params.get("test_ratio"))
            self._append_optional(command, "--seed", params.get("seed"))
            if self._truthy(params.get("augment")):
                command.append("--augment")
            return command

        if action == "lock_coding_holdout":
            command = [
                self.python_executable,
                "training/scripts/lock_coding_holdout.py",
                "--input-path",
                self._required_text(params, "input_path"),
                "--public-output",
                self._required_text(params, "public_output"),
                "--holdout-output",
                self._required_text(params, "holdout_output"),
            ]
            self._append_optional(command, "--holdout-ratio", params.get("holdout_ratio"))
            self._append_optional(command, "--seed", params.get("seed"))
            return command

        if action == "build_coding_decomposer_dataset":
            command = [
                self.python_executable,
                "training/scripts/build_coding_decomposer_dataset.py",
                "--output-path",
                self._required_text(params, "output_path"),
            ]
            input_paths = self._required_text(params, "input_paths").splitlines()
            for input_path in input_paths:
                value = input_path.strip()
                if value:
                    command.extend(["--input-path", value])
            self._append_optional(command, "--repo", params.get("repo"))
            self._append_optional(command, "--max-records", params.get("max_records"))
            if self._truthy(params.get("augment")):
                command.append("--augment")
            return command

        if action == "train_decomposer":
            command = [
                self.python_executable,
                "training/scripts/train_decomposer.py",
                "--train-path",
                self._required_text(params, "train_path"),
                "--validation-path",
                self._required_text(params, "validation_path"),
                "--output-dir",
                self._required_text(params, "output_dir"),
                "--model-name",
                self._required_text(params, "model_name"),
                "--profile",
                self._required_text(params, "profile"),
            ]
            if self._truthy(params.get("use_lora")):
                command.append("--use-lora")
            self._append_optional(command, "--epochs", params.get("epochs"))
            self._append_optional(command, "--max-length", params.get("max_length"))
            self._append_optional(command, "--early-stopping-patience", params.get("early_stopping_patience"))
            self._append_optional(command, "--ca-bundle", params.get("ca_bundle"))
            if self._truthy(params.get("disable_ssl_verify")):
                command.append("--disable-ssl-verify")
            return command

        if action == "evaluate_decomposer":
            backend = self._required_text(params, "backend")
            command = [
                self.python_executable,
                "training/scripts/evaluate_decomposer.py",
                "--dataset-path",
                self._required_text(params, "dataset_path"),
                "--backend",
                backend,
            ]
            if backend == "model":
                command.extend(["--model-path", self._required_text(params, "model_path")])
            self._append_optional(command, "--base-model-name", params.get("base_model_name"))
            self._append_optional(command, "--summary-path", params.get("summary_path"))
            self._append_optional(command, "--output-path", params.get("output_path"))
            self._append_optional(command, "--ca-bundle", params.get("ca_bundle"))
            if self._truthy(params.get("disable_ssl_verify")):
                command.append("--disable-ssl-verify")
            return command

        if action == "benchmark_decomposers":
            command = [
                self.python_executable,
                "training/scripts/benchmark_decomposers.py",
                "--dataset-path",
                self._required_text(params, "dataset_path"),
                "--output-dir",
                self._required_text(params, "output_dir"),
            ]
            sort_metric = self._optional_text(params.get("sort_metric"))
            if sort_metric:
                command.extend(["--sort-metric", sort_metric])
            for spec in self._required_path_list(params, "specs"):
                command.extend(["--spec", spec])
            self._append_optional(command, "--ca-bundle", params.get("ca_bundle"))
            if self._truthy(params.get("disable_ssl_verify")):
                command.append("--disable-ssl-verify")
            return command

        if action == "check_training_readiness":
            return [
                self.python_executable,
                "training/scripts/check_training_readiness.py",
                "--corpus-path",
                self._required_text(params, "corpus_path"),
                "--holdout-path",
                self._required_text(params, "holdout_path"),
                "--evaluation-summary-path",
                self._required_text(params, "evaluation_summary_path"),
            ]

        if action == "benchmark_coding_agents":
            command = [
                self.python_executable,
                "training/scripts/benchmark_coding_agents.py",
                "--dataset-path",
                self._required_text(params, "dataset_path"),
                "--output-dir",
                self._required_text(params, "output_dir"),
            ]
            self._append_optional(command, "--sort-metric", params.get("sort_metric"))
            for spec in self._required_path_list(params, "specs"):
                command.extend(["--spec", spec])
            return command

        if action == "package_coding_benchmark_bundle":
            command = [
                self.python_executable,
                "training/scripts/package_coding_benchmark_bundle.py",
                "--dataset-path",
                self._required_text(params, "dataset_path"),
                "--output-dir",
                self._required_text(params, "output_dir"),
            ]
            self._append_optional(command, "--template-label", params.get("template_label"))
            return command

        if action == "export_coding_predictions":
            command = [
                self.python_executable,
                "training/scripts/export_coding_predictions.py",
                "--dataset-path",
                self._required_text(params, "dataset_path"),
                "--output-path",
                self._required_text(params, "output_path"),
                "--label",
                self._required_text(params, "label"),
                "--backend",
                self._required_text(params, "backend"),
            ]
            self._append_optional(command, "--source", params.get("source"))
            return command

        if action == "export_ollama_coding_predictions":
            command = [
                self.python_executable,
                "training/scripts/export_ollama_coding_predictions.py",
                "--dataset-path",
                self._required_text(params, "dataset_path"),
                "--output-path",
                self._required_text(params, "output_path"),
                "--model",
                self._required_text(params, "model"),
                "--label",
                self._required_text(params, "label"),
            ]
            self._append_optional(command, "--workspace-root", params.get("workspace_root"))
            self._append_optional(command, "--candidate-file-limit", params.get("candidate_file_limit"))
            self._append_optional(command, "--candidate-test-limit", params.get("candidate_test_limit"))
            self._append_optional(command, "--num-predict", params.get("num_predict"))
            self._append_optional(command, "--temperature", params.get("temperature"))
            self._append_optional(command, "--timeout-seconds", params.get("timeout_seconds"))
            self._append_optional(command, "--log-every", params.get("log_every"))
            return command

        raise ValueError(f"Unsupported action: {action}")

    def _collect_job_output(self, job: UIJob, log_path: Path) -> None:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("w", encoding="utf-8") as log_handle:
            if job.process and job.process.stdout:
                for line in job.process.stdout:
                    log_handle.write(line)
                    log_handle.flush()
                    job.append_output(line)
            return_code = job.process.wait() if job.process else 1
        with job.lock:
            job.return_code = return_code
            job.finished_at = now_iso()
            if job.status == "stopping":
                job.status = "stopped"
            else:
                job.status = "completed" if return_code == 0 else "failed"

    def _resolve_workspace_file(self, relative_path: str) -> Path:
        candidate = (self.workspace_root / relative_path).resolve()
        workspace_root = self.workspace_root.resolve()
        if workspace_root not in candidate.parents and candidate != workspace_root:
            raise FileNotFoundError(relative_path)
        return candidate

    def _relative(self, path: Path) -> str:
        try:
            return str(path.relative_to(self.workspace_root))
        except ValueError:
            return str(path)

    @staticmethod
    def _optional_text(value: Any) -> str | None:
        if value is None:
            return None
        text = str(value).strip()
        return text or None

    def _required_text(self, params: dict[str, Any], key: str) -> str:
        value = self._optional_text(params.get(key))
        if not value:
            raise ValueError(f"Missing required field: {key}")
        return value

    def _required_number(self, params: dict[str, Any], key: str) -> str:
        value = self._optional_text(params.get(key))
        if value is None:
            raise ValueError(f"Missing required field: {key}")
        return value

    def _required_path_list(self, params: dict[str, Any], key: str) -> list[str]:
        values = self._optional_path_list(params.get(key))
        if not values:
            raise ValueError(f"Missing required field: {key}")
        return values

    @staticmethod
    def _optional_path_list(value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, list):
            items = value
        else:
            items = str(value).splitlines()
        return [str(item).strip() for item in items if str(item).strip()]

    @staticmethod
    def _append_optional(command: list[str], flag: str, value: Any) -> None:
        if value is None:
            return
        text = str(value).strip()
        if text:
            command.extend([flag, text])

    @staticmethod
    def _truthy(value: Any) -> bool:
        if isinstance(value, bool):
            return value
        if value is None:
            return False
        return str(value).strip().lower() in {"1", "true", "yes", "on"}
