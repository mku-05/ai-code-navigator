from __future__ import annotations

import re
from typing import Iterable

from .coding_models import CodeAtom

SUPPORTED_CODE_RELATIONS = (
    "IMPLEMENTS",
    "FIXES",
    "MODIFIES",
    "TESTS",
    "CONFIGURES",
    "INVESTIGATES",
    "PRESERVES",
)

RELATION_KEYWORDS = {
    "IMPLEMENTS": ("add", "implement", "build", "create", "introduce", "support", "serve", "expose", "wire", "integrate"),
    "FIXES": ("fix", "bug", "broken", "repair", "resolve"),
    "MODIFIES": ("update", "change", "modify", "refactor", "adjust", "rename", "migrate", "switch"),
    "TESTS": ("test", "tests", "coverage", "assert", "spec"),
    "CONFIGURES": ("config", "configuration", "flag", "setting", "env", "option"),
    "INVESTIGATES": ("investigate", "trace", "debug", "understand", "why", "analyze"),
    "PRESERVES": ("preserve", "keep", "without breaking", "backward compatibility", "do not break"),
}


def normalize_relation(relation: str) -> str:
    relation = relation.strip().upper()
    if relation in SUPPORTED_CODE_RELATIONS:
        return relation
    return "MODIFIES"


def normalize_surface(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = " ".join(value.strip().split())
    return cleaned or None


def is_plausible_code_surface(value: str | None) -> bool:
    normalized = normalize_surface(value)
    if not normalized:
        return False
    lowered = normalized.lower()
    if "http://" in lowered or "https://" in lowered or "github.com/" in lowered:
        return False
    if "<!--" in normalized or "```" in normalized:
        return False
    if len(normalized) > 120:
        return False
    alnum_count = sum(character.isalnum() for character in normalized)
    if alnum_count < 2:
        return False
    if normalized.startswith(("[", "{")):
        return False
    return True


def normalize_code_atom(atom: CodeAtom) -> CodeAtom:
    return CodeAtom(
        entity=normalize_surface(atom.entity) or "",
        relation=normalize_relation(atom.relation),
        target=normalize_surface(atom.target),
        confidence=float(atom.confidence),
        evidence=normalize_surface(atom.evidence),
        modifiers=dict(atom.modifiers),
    )


def filter_supported_code_atoms(atoms: Iterable[CodeAtom]) -> list[CodeAtom]:
    filtered: list[CodeAtom] = []
    seen: set[tuple[str, str, str | None]] = set()
    for atom in atoms:
        normalized = normalize_code_atom(atom)
        if not is_plausible_code_surface(normalized.entity):
            continue
        if normalized.target is not None and not is_plausible_code_surface(normalized.target):
            normalized = CodeAtom(
                entity=normalized.entity,
                relation=normalized.relation,
                target=None,
                confidence=normalized.confidence,
                evidence=normalized.evidence,
                modifiers=normalized.modifiers,
            )
        key = (normalized.entity, normalized.relation, normalized.target)
        if key in seen:
            continue
        filtered.append(normalized)
        seen.add(key)
    return filtered
