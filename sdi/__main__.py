from __future__ import annotations

import argparse
import json
from pathlib import Path

from .app import build_application
from .coding_agent import CodingAgent
from .cli_coding import run_interactive_fix
from .cli_client import run_fast_fix
from .models import QueryConfig
from .server import main as server_main


def run_demo(
    store_path: str | None,
    reset_store: bool,
    decomposer_backend: str,
    model_path: str | None,
    base_model_name: str | None,
) -> int:
    app = build_application(
        store_path=store_path,
        load_demo=True,
        reset_store=reset_store,
        decomposer_backend=decomposer_backend,
        model_path=model_path,
        base_model_name=base_model_name,
    )
    sample_queries = [
        "Does metformin cause hypoglycemia?",
        "Can metformin be used in patients with severe renal impairment?",
        "Does aspirin prevent colorectal cancer?",
    ]
    for query in sample_queries:
        response = app.query(query, config=QueryConfig(top_k=5))
        print(f"\n=== {query} ===")
        print(response["answer"])
    return 0


def run_query(
    text: str,
    load_demo: bool,
    store_path: str | None,
    decomposer_backend: str,
    model_path: str | None,
    base_model_name: str | None,
) -> int:
    app = build_application(
        store_path=store_path,
        load_demo=load_demo,
        decomposer_backend=decomposer_backend,
        model_path=model_path,
        base_model_name=base_model_name,
    )
    response = app.query(text, config=QueryConfig(top_k=5))
    print(json.dumps(response, indent=2))
    return 0


def run_state(
    load_demo: bool,
    store_path: str | None,
    decomposer_backend: str,
    model_path: str | None,
    base_model_name: str | None,
) -> int:
    app = build_application(
        store_path=store_path,
        load_demo=load_demo,
        decomposer_backend=decomposer_backend,
        model_path=model_path,
        base_model_name=base_model_name,
    )
    print(json.dumps(app.state(), indent=2))
    return 0


def run_coding_plan(text: str, workspace_root: str | None) -> int:
    agent = CodingAgent(workspace_root or Path.cwd())
    plan = agent.plan_request(text)
    print(json.dumps(plan.to_dict(), indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Semantic Decomposition Index MVP")
    subparsers = parser.add_subparsers(dest="command", required=True)

    demo_parser = subparsers.add_parser("demo", help="Load demo corpus and run sample queries")
    demo_parser.add_argument("--store-path", default=None)
    demo_parser.add_argument("--reset-store", action="store_true")
    demo_parser.add_argument("--decomposer-backend", default="rule-based", choices=["rule-based", "model"])
    demo_parser.add_argument("--model-path", default=None)
    demo_parser.add_argument("--base-model-name", default=None)

    query_parser = subparsers.add_parser("query", help="Run a local end-to-end query")
    query_parser.add_argument("text")
    query_parser.add_argument("--load-demo", action="store_true")
    query_parser.add_argument("--store-path", default=None)
    query_parser.add_argument("--decomposer-backend", default="rule-based", choices=["rule-based", "model"])
    query_parser.add_argument("--model-path", default=None)
    query_parser.add_argument("--base-model-name", default=None)

    state_parser = subparsers.add_parser("state", help="Show persisted index state")
    state_parser.add_argument("--load-demo", action="store_true")
    state_parser.add_argument("--store-path", default=None)
    state_parser.add_argument("--decomposer-backend", default="rule-based", choices=["rule-based", "model"])
    state_parser.add_argument("--model-path", default=None)
    state_parser.add_argument("--base-model-name", default=None)

    coding_parser = subparsers.add_parser("coding-plan", help="Decompose a coding request and build a workspace plan")
    coding_parser.add_argument("text")
    coding_parser.add_argument("--workspace-root", default=None)

    fix_parser = subparsers.add_parser("fix", help="Interactive coding fix with plan-confirm-execute flow")
    fix_parser.add_argument("text", help="Description of the coding task")
    fix_parser.add_argument("--workspace-root", default=".", help="Path to workspace root")
    fix_parser.add_argument("--use-model", action="store_true", help="Use ML model V2 (vs rule-based)")
    fix_parser.add_argument("--fast", action="store_true", help="Use server API (model stays loaded, much faster)")

    serve_parser = subparsers.add_parser("serve", help="Run the HTTP API")
    serve_parser.add_argument("--host", default="127.0.0.1")
    serve_parser.add_argument("--port", type=int, default=8080)
    serve_parser.add_argument("--load-demo", action="store_true")
    serve_parser.add_argument("--store-path", default=None)
    serve_parser.add_argument("--reset-store", action="store_true")
    serve_parser.add_argument("--no-auto-persist", action="store_true")
    serve_parser.add_argument("--decomposer-backend", default="rule-based", choices=["rule-based", "model"])
    serve_parser.add_argument("--model-path", default=None)
    serve_parser.add_argument("--base-model-name", default=None)
    serve_parser.add_argument("--no-fallback-to-rules", action="store_true")

    args = parser.parse_args(argv)

    if args.command == "demo":
        return run_demo(
            args.store_path,
            args.reset_store,
            args.decomposer_backend,
            args.model_path,
            args.base_model_name,
        )
    if args.command == "query":
        return run_query(
            args.text,
            load_demo=args.load_demo,
            store_path=args.store_path,
            decomposer_backend=args.decomposer_backend,
            model_path=args.model_path,
            base_model_name=args.base_model_name,
        )
    if args.command == "state":
        return run_state(
            load_demo=args.load_demo,
            store_path=args.store_path,
            decomposer_backend=args.decomposer_backend,
            model_path=args.model_path,
            base_model_name=args.base_model_name,
        )
    if args.command == "coding-plan":
        return run_coding_plan(args.text, args.workspace_root)
    if args.command == "fix":
        if args.fast:
            # Use server API (model stays loaded)
            run_fast_fix(
                request=args.text,
                workspace_root=args.workspace_root,
                use_model=args.use_model,
            )
        else:
            # Direct mode (loads model fresh each time)
            run_interactive_fix(
                request=args.text,
                workspace_root=args.workspace_root,
                use_model=args.use_model,
            )
        return 0
    if args.command == "serve":
        forward = []
        if args.host:
            forward.extend(["--host", args.host])
        if args.port:
            forward.extend(["--port", str(args.port)])
        if args.load_demo:
            forward.append("--load-demo")
        if args.store_path:
            forward.extend(["--store-path", args.store_path])
        if args.reset_store:
            forward.append("--reset-store")
        if args.no_auto_persist:
            forward.append("--no-auto-persist")
        if args.decomposer_backend:
            forward.extend(["--decomposer-backend", args.decomposer_backend])
        if args.model_path:
            forward.extend(["--model-path", args.model_path])
        if args.base_model_name:
            forward.extend(["--base-model-name", args.base_model_name])
        if args.no_fallback_to_rules:
            forward.append("--no-fallback-to-rules")
        return server_main(forward)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
