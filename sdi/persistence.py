from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from copy import deepcopy
from pathlib import Path
from typing import Any, Protocol


class DocumentStore(Protocol):
    path: Path

    def load_documents(self) -> list[dict[str, Any]]: ...

    def save_documents(self, documents: list[dict[str, Any]]) -> None: ...

    def upsert_document(self, document: dict[str, Any]) -> None: ...

    def clear(self) -> None: ...


class DocumentStoreMixin:
    @staticmethod
    def merge_documents(
        existing: list[dict[str, Any]],
        additions: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        by_id: dict[str, dict[str, Any]] = {}
        for document in existing:
            normalized = deepcopy(document)
            normalized.setdefault("domain_tags", [])
            normalized.setdefault("chunks", [])
            by_id[normalized["doc_id"]] = normalized

        for document in additions:
            normalized = deepcopy(document)
            normalized.setdefault("domain_tags", [])
            normalized.setdefault("chunks", [])
            current = by_id.get(normalized["doc_id"])
            if current is None:
                by_id[normalized["doc_id"]] = normalized
                continue

            current["domain_tags"] = sorted(
                set(current.get("domain_tags", [])) | set(normalized.get("domain_tags", []))
            )
            existing_chunks = {
                chunk.get("chunk_id"): deepcopy(chunk)
                for chunk in current.get("chunks", [])
            }
            for chunk in normalized.get("chunks", []):
                existing_chunks[chunk.get("chunk_id")] = deepcopy(chunk)
            current["chunks"] = list(existing_chunks.values())

        return list(by_id.values())


class JsonDocumentStore(DocumentStoreMixin):
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def load_documents(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        return payload.get("documents", [])

    def save_documents(self, documents: list[dict[str, Any]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": 1,
            "documents": self.merge_documents([], documents),
        }
        temp_path = self.path.with_suffix(f"{self.path.suffix}.tmp")
        temp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        temp_path.replace(self.path)

    def upsert_document(self, document: dict[str, Any]) -> None:
        merged = self.merge_documents(self.load_documents(), [document])
        self.save_documents(merged)

    def clear(self) -> None:
        if self.path.exists():
            self.path.unlink()


class SqliteDocumentStore(DocumentStoreMixin):
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._initialize()

    def load_documents(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        with closing(self._connect()) as connection:
            document_rows = connection.execute(
                "SELECT doc_id, domain_tags_json FROM documents ORDER BY doc_id"
            ).fetchall()
            chunk_rows = connection.execute(
                """
                SELECT doc_id, chunk_id, text, metadata_json
                FROM chunks
                ORDER BY doc_id, chunk_id
                """
            ).fetchall()

        chunks_by_doc: dict[str, list[dict[str, Any]]] = {}
        for row in chunk_rows:
            chunks_by_doc.setdefault(row["doc_id"], []).append(
                {
                    "chunk_id": row["chunk_id"],
                    "text": row["text"],
                    "metadata": json.loads(row["metadata_json"] or "{}"),
                }
            )

        documents: list[dict[str, Any]] = []
        for row in document_rows:
            documents.append(
                {
                    "doc_id": row["doc_id"],
                    "domain_tags": json.loads(row["domain_tags_json"] or "[]"),
                    "chunks": chunks_by_doc.get(row["doc_id"], []),
                }
            )
        return documents

    def save_documents(self, documents: list[dict[str, Any]]) -> None:
        normalized = self.merge_documents([], documents)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as connection:
            self._create_tables(connection)
            connection.execute("DELETE FROM chunks")
            connection.execute("DELETE FROM documents")
            for document in normalized:
                connection.execute(
                    """
                    INSERT INTO documents (doc_id, domain_tags_json)
                    VALUES (?, ?)
                    """,
                    (
                        document["doc_id"],
                        json.dumps(sorted(set(document.get("domain_tags", [])))),
                    ),
                )
                for chunk in document.get("chunks", []):
                    connection.execute(
                        """
                        INSERT INTO chunks (chunk_id, doc_id, text, metadata_json)
                        VALUES (?, ?, ?, ?)
                        """,
                        (
                            chunk.get("chunk_id"),
                            document["doc_id"],
                            chunk.get("text", ""),
                            json.dumps(chunk.get("metadata", {})),
                        ),
                    )
            connection.commit()

    def upsert_document(self, document: dict[str, Any]) -> None:
        merged = self.merge_documents(self.load_documents(), [document])
        self.save_documents(merged)

    def clear(self) -> None:
        if self.path.exists():
            self.path.unlink()

    def _initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as connection:
            self._create_tables(connection)
            connection.commit()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    @staticmethod
    def _create_tables(connection: sqlite3.Connection) -> None:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS documents (
                doc_id TEXT PRIMARY KEY,
                domain_tags_json TEXT NOT NULL DEFAULT '[]'
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS chunks (
                chunk_id TEXT PRIMARY KEY,
                doc_id TEXT NOT NULL,
                text TEXT NOT NULL,
                metadata_json TEXT NOT NULL DEFAULT '{}',
                FOREIGN KEY (doc_id) REFERENCES documents(doc_id) ON DELETE CASCADE
            )
            """
        )


def build_document_store(path: str | Path) -> DocumentStore:
    resolved = Path(path)
    if resolved.suffix.lower() in {".db", ".sqlite", ".sqlite3"}:
        return SqliteDocumentStore(resolved)
    return JsonDocumentStore(resolved)
