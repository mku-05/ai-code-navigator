from __future__ import annotations

from pathlib import Path
from typing import Any

from .decomposer import RuleBasedDecomposer
from .demo_data import DEMO_CORPUS
from .gateway import SDIGateway
from .model_decomposer import ModelBackedDecomposer
from .models import QueryConfig
from .persistence import JsonDocumentStore, build_document_store


DEFAULT_STORE_PATH = Path("data") / "sdi_store.db"
LEGACY_STORE_PATH = Path("data") / "sdi_store.json"


class SDIApplication:
    def __init__(
        self,
        store_path: str | Path | None = None,
        auto_persist: bool = True,
        decomposer_backend: str = "rule-based",
        model_path: str | None = None,
        base_model_name: str | None = None,
        fallback_to_rules: bool = True,
    ) -> None:
        self.gateway = SDIGateway(
            decomposer=self._build_decomposer(
                decomposer_backend=decomposer_backend,
                model_path=model_path,
                base_model_name=base_model_name,
                fallback_to_rules=fallback_to_rules,
            )
        )
        self.auto_persist = auto_persist
        self.store = build_document_store(store_path or DEFAULT_STORE_PATH)
        self.decomposer_backend = decomposer_backend
        self.model_path = model_path

    def boot(self, load_demo: bool = False, reset_store: bool = False) -> "SDIApplication":
        if reset_store:
            self.store.clear()

        self._migrate_legacy_store_if_needed()
        stored_documents = self.store.load_documents()
        if stored_documents:
            self.gateway.load_corpus(stored_documents)

        if load_demo:
            merged = JsonDocumentStore.merge_documents(stored_documents, DEMO_CORPUS)
            demo_only = self._diff_documents(stored_documents, merged)
            if demo_only:
                self.gateway.load_corpus(demo_only)
            if self.auto_persist:
                self.store.save_documents(merged)

        return self

    def decompose(self, text: str, mode: str = "QUERY", domain_hint: str | None = None) -> dict[str, Any]:
        return self.gateway.decompose(text=text, mode=mode, domain_hint=domain_hint)

    def ingest(
        self,
        doc_id: str,
        chunks: list[dict[str, Any]],
        domain_tags: list[str] | None = None,
        rebuild_chains: bool = False,
    ) -> dict[str, Any]:
        result = self.gateway.ingest(
            doc_id=doc_id,
            chunks=chunks,
            domain_tags=domain_tags,
            rebuild_chains=rebuild_chains,
        )
        if self.auto_persist:
            self.store.upsert_document(
                {
                    "doc_id": doc_id,
                    "domain_tags": list(domain_tags or []),
                    "chunks": chunks,
                }
            )
        result["persisted"] = self.auto_persist
        result["store_path"] = str(self.store.path)
        return result

    def retrieve(self, query_atoms_payload: list[dict[str, Any]], config: QueryConfig | None = None) -> dict[str, Any]:
        return self.gateway.retrieve(query_atoms_payload, config=config)

    def query(self, user_query: str, config: QueryConfig | None = None) -> dict[str, Any]:
        payload = self.gateway.query(user_query, config=config)
        payload["store_path"] = str(self.store.path)
        return payload

    def state(self) -> dict[str, Any]:
        stats = self.gateway.stats()
        stats["store_path"] = str(self.store.path)
        stats["persisted_documents"] = len(self.store.load_documents())
        stats["configured_decomposer_backend"] = self.decomposer_backend
        stats["configured_model_path"] = self.model_path
        return stats

    def _migrate_legacy_store_if_needed(self) -> None:
        if self.store.path != DEFAULT_STORE_PATH:
            return
        if not LEGACY_STORE_PATH.exists():
            return
        if self.store.load_documents():
            return
        legacy_documents = JsonDocumentStore(LEGACY_STORE_PATH).load_documents()
        if legacy_documents:
            self.store.save_documents(legacy_documents)

    @staticmethod
    def _diff_documents(
        original: list[dict[str, Any]],
        merged: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        original_keys = {
            (document["doc_id"], chunk.get("chunk_id"))
            for document in original
            for chunk in document.get("chunks", [])
        }
        diff: list[dict[str, Any]] = []
        for document in merged:
            new_chunks = [
                chunk
                for chunk in document.get("chunks", [])
                if (document["doc_id"], chunk.get("chunk_id")) not in original_keys
            ]
            if new_chunks:
                diff.append(
                    {
                        "doc_id": document["doc_id"],
                        "domain_tags": document.get("domain_tags", []),
                        "chunks": new_chunks,
                    }
                )
        return diff

    @staticmethod
    def _build_decomposer(
        *,
        decomposer_backend: str,
        model_path: str | None,
        base_model_name: str | None,
        fallback_to_rules: bool,
    ) -> RuleBasedDecomposer:
        if decomposer_backend == "model":
            if not model_path:
                raise ValueError("model_path is required when decomposer_backend='model'")
            return ModelBackedDecomposer(
                model_path=model_path,
                base_model_name=base_model_name,
                fallback_to_rules=fallback_to_rules,
            )
        return RuleBasedDecomposer()


def build_application(
    store_path: str | Path | None = None,
    load_demo: bool = False,
    reset_store: bool = False,
    auto_persist: bool = True,
    decomposer_backend: str = "rule-based",
    model_path: str | None = None,
    base_model_name: str | None = None,
    fallback_to_rules: bool = True,
) -> SDIApplication:
    return SDIApplication(
        store_path=store_path,
        auto_persist=auto_persist,
        decomposer_backend=decomposer_backend,
        model_path=model_path,
        base_model_name=base_model_name,
        fallback_to_rules=fallback_to_rules,
    ).boot(
        load_demo=load_demo,
        reset_store=reset_store,
    )
