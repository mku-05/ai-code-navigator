from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class CodeAtom:
    entity: str
    relation: str
    target: str | None = None
    confidence: float = 0.5
    evidence: str | None = None
    modifiers: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class CodeFileHit:
    path: str
    score: float
    reasons: list[str] = field(default_factory=list)
    symbols: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["score"] = round(self.score, 4)
        return payload


@dataclass(slots=True)
class CodePlanStep:
    title: str
    detail: str
    files: list[str] = field(default_factory=list)
    verification: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class CodeTaskPlan:
    request: str
    atoms: list[CodeAtom]
    file_hits: list[CodeFileHit]
    steps: list[CodePlanStep]
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "request": self.request,
            "atoms": [atom.to_dict() for atom in self.atoms],
            "file_hits": [hit.to_dict() for hit in self.file_hits],
            "steps": [step.to_dict() for step in self.steps],
            "metadata": dict(self.metadata),
        }
