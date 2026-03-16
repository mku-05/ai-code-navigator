from __future__ import annotations

import argparse
import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .app import build_application
from .models import QueryConfig
from .ui_backend import UIWorkbench


class SDIRequestHandler(BaseHTTPRequestHandler):
    app = None
    ui = None

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        if path == "/health":
            self._send_json(HTTPStatus.OK, {"status": "ok"})
            return
        if path == "/api/v1/state":
            self._send_json(HTTPStatus.OK, self.app.state())
            return
        if path == "/api/v1/ui/dashboard":
            self._send_json(HTTPStatus.OK, self.ui.dashboard())
            return
        if path == "/api/v1/ui/artifacts":
            self._send_json(HTTPStatus.OK, self.ui.list_training_runs())
            return
        if path == "/api/v1/ui/benchmarks":
            self._send_json(HTTPStatus.OK, self.ui.list_benchmarks())
            return
        if path == "/api/v1/ui/data":
            self._send_json(HTTPStatus.OK, self.ui.list_data_files())
            return
        if path == "/api/v1/ui/data/inspect":
            relative_path = (query.get("path") or [""])[0]
            limit = int((query.get("limit") or ["25"])[0])
            if not relative_path:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Missing query parameter: path"})
                return
            try:
                self._send_json(HTTPStatus.OK, self.ui.inspect_data_file(relative_path, limit=limit))
            except FileNotFoundError:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "File not found"})
            return
        if path == "/api/v1/ui/job-definitions":
            self._send_json(HTTPStatus.OK, self.ui.job_definitions())
            return
        if path == "/api/v1/ui/jobs":
            self._send_json(HTTPStatus.OK, self.ui.list_jobs())
            return
        if path.startswith("/api/v1/ui/jobs/"):
            job_id = path.removeprefix("/api/v1/ui/jobs/").strip("/")
            if job_id:
                try:
                    self._send_json(HTTPStatus.OK, self.ui.get_job(job_id))
                except KeyError:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Job not found"})
                return
        self._send_ui_asset(path)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        payload = self._read_json()
        if payload is None:
            return

        try:
            if path == "/api/v1/decompose":
                result = self.app.decompose(
                    text=payload["text"],
                    mode=payload.get("mode", "QUERY"),
                    domain_hint=payload.get("domain_hint"),
                )
                self._send_json(HTTPStatus.OK, result)
                return

            if path == "/api/v1/ingest":
                result = self.app.ingest(
                    doc_id=payload["doc_id"],
                    chunks=payload.get("chunks", []),
                    domain_tags=payload.get("domain_tags"),
                    rebuild_chains=bool(payload.get("rebuild_chains", False)),
                )
                self._send_json(HTTPStatus.OK, result)
                return

            if path == "/api/v1/retrieve":
                config = QueryConfig(
                    max_candidates=int(payload.get("max_candidates", 50)),
                    top_k=int(payload.get("top_k", 10)),
                    domain_filter=payload.get("domain_filter"),
                    include_chains=bool(payload.get("include_chains", True)),
                )
                result = self.app.retrieve(payload.get("query_atoms", []), config=config)
                self._send_json(HTTPStatus.OK, result)
                return

            if path == "/api/v1/query":
                config = QueryConfig(
                    max_candidates=int(payload.get("max_candidates", 50)),
                    top_k=int(payload.get("top_k", 10)),
                    domain_filter=payload.get("domain_filter"),
                    include_chains=bool(payload.get("include_chains", True)),
                    confidence_threshold=float(payload.get("confidence_threshold", 0.45)),
                )
                result = self.app.query(payload["query"], config=config)
                self._send_json(HTTPStatus.OK, result)
                return

            if path == "/api/v1/coding-plan":
                result = self.ui.coding_plan(
                    request=payload["request"],
                    workspace_root=payload.get("workspace_root", "."),
                    use_model=payload.get("use_model", False),
                )
                self._send_json(HTTPStatus.OK, result)
                return

            if path == "/api/v1/ui/jobs":
                result = self.ui.start_job(payload["action"], payload.get("params") or {})
                self._send_json(HTTPStatus.ACCEPTED, result)
                return
            if path.startswith("/api/v1/ui/jobs/") and path.endswith("/stop"):
                job_id = path.removeprefix("/api/v1/ui/jobs/").removesuffix("/stop").strip("/")
                result = self.ui.stop_job(job_id)
                self._send_json(HTTPStatus.OK, result)
                return
        except KeyError as error:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Missing field: {error.args[0]}"})
            return
        except ValueError as error:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
            return
        except FileNotFoundError as error:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": str(error)})
            return
        except Exception as error:  # pragma: no cover
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(error)})
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    def log_message(self, format: str, *args) -> None:  # noqa: A003
        return

    def _read_json(self) -> dict | None:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            return json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body"})
            return None

    def _send_json(self, status: HTTPStatus, payload: dict) -> None:
        body = json.dumps(payload, indent=2).encode("utf-8")
        self._send_bytes(status, body, "application/json; charset=utf-8")

    def _send_ui_asset(self, relative_path: str) -> None:
        try:
            body, content_type = self.ui.read_ui_asset(relative_path)
        except FileNotFoundError:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        if content_type.startswith("text/"):
            content_type = f"{content_type}; charset=utf-8"
        self._send_bytes(HTTPStatus.OK, body, content_type)

    def _send_bytes(self, status: HTTPStatus, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def build_server(
    host: str,
    port: int,
    load_demo: bool = False,
    store_path: str | None = None,
    reset_store: bool = False,
    auto_persist: bool = True,
    decomposer_backend: str = "rule-based",
    model_path: str | None = None,
    base_model_name: str | None = None,
    fallback_to_rules: bool = True,
) -> ThreadingHTTPServer:
    app = build_application(
        store_path=store_path,
        load_demo=load_demo,
        reset_store=reset_store,
        auto_persist=auto_persist,
        decomposer_backend=decomposer_backend,
        model_path=model_path,
        base_model_name=base_model_name,
        fallback_to_rules=fallback_to_rules,
    )
    ui = UIWorkbench(app)
    handler = type("ConfiguredSDIRequestHandler", (SDIRequestHandler,), {"app": app, "ui": ui})
    return ThreadingHTTPServer((host, port), handler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the SDI MVP HTTP server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--load-demo", action="store_true")
    parser.add_argument("--store-path", default=None)
    parser.add_argument("--reset-store", action="store_true")
    parser.add_argument("--no-auto-persist", action="store_true")
    parser.add_argument("--decomposer-backend", default="rule-based", choices=["rule-based", "model"])
    parser.add_argument("--model-path", default=None)
    parser.add_argument("--base-model-name", default=None)
    parser.add_argument("--no-fallback-to-rules", action="store_true")
    args = parser.parse_args(argv)

    server = build_server(
        args.host,
        args.port,
        load_demo=args.load_demo,
        store_path=args.store_path,
        reset_store=args.reset_store,
        auto_persist=not args.no_auto_persist,
        decomposer_backend=args.decomposer_backend,
        model_path=args.model_path,
        base_model_name=args.base_model_name,
        fallback_to_rules=not args.no_fallback_to_rules,
    )
    print(f"SDI server listening on http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
