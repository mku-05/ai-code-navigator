from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Polarity(str, Enum):
    POS = "POS"
    NEG = "NEG"
    UNCERTAIN = "UNCERTAIN"


class EntityType(str, Enum):
    DRUG = "DRUG"
    CONDITION = "CONDITION"
    ORG = "ORG"
    PERSON = "PERSON"
    LOCATION = "LOCATION"
    CONCEPT = "CONCEPT"
    MEASUREMENT = "MEASUREMENT"
    UNKNOWN = "UNKNOWN"


class DomainTag(str, Enum):
    MEDICAL = "MEDICAL"
    GEO = "GEO"
    GENERAL = "GENERAL"


@dataclass(slots=True)
class CanonicalEntity:
    canonical_id: str
    surface: str
    type: str
    aliases: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class SourceReference:
    doc_id: str
    chunk_id: str
    char_start: int = 0
    char_end: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class SemanticAtom:
    entity: CanonicalEntity
    relation: str
    target: CanonicalEntity | None
    polarity: str
    confidence: float
    modifiers: dict[str, str] = field(default_factory=dict)
    source_ref: SourceReference | None = None
    atom_id: str = field(default_factory=lambda: str(uuid4()))

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["entity"] = self.entity.to_dict()
        payload["target"] = self.target.to_dict() if self.target else None
        payload["source_ref"] = self.source_ref.to_dict() if self.source_ref else None
        return payload


@dataclass(slots=True)
class AtomSet:
    chunk_id: str
    doc_id: str
    atoms: list[SemanticAtom]
    raw_text: str
    domain_tags: list[str] = field(default_factory=list)
    extraction_ts: str = field(default_factory=now_iso)
    model_version: str = "rule-based-v0.1"
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["atoms"] = [atom.to_dict() for atom in self.atoms]
        return payload


@dataclass(slots=True)
class ReasoningChain:
    atoms: list[SemanticAtom]
    entry_keys: list[str]
    frequency: int
    domain: str
    source_chunks: list[str]
    chain_id: str = field(default_factory=lambda: str(uuid4()))

    def to_dict(self) -> dict[str, Any]:
        return {
            "chain_id": self.chain_id,
            "atoms": [atom.to_dict() for atom in self.atoms],
            "entry_keys": list(self.entry_keys),
            "frequency": self.frequency,
            "domain": self.domain,
            "source_chunks": list(self.source_chunks),
        }


@dataclass(slots=True)
class RetrievedChunk:
    chunk_id: str
    doc_id: str
    score: float
    matched_tier: str
    matched_atoms: list[str]
    raw_text: str
    chain_ids: list[str] = field(default_factory=list)
    atoms: list[SemanticAtom] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "doc_id": self.doc_id,
            "score": round(self.score, 4),
            "matched_tier": self.matched_tier,
            "matched_atoms": list(self.matched_atoms),
            "raw_text": self.raw_text,
            "chain_ids": list(self.chain_ids),
            "atoms": [atom.to_dict() for atom in self.atoms],
            "metadata": dict(self.metadata),
        }


@dataclass(slots=True)
class QueryConfig:
    max_candidates: int = 50
    top_k: int = 10
    domain_filter: str | None = None
    include_chains: bool = True
    confidence_threshold: float = 0.45
