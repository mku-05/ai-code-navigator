from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

from .coding_models import CodeAtom
from .coding_schema import RELATION_KEYWORDS, filter_supported_code_atoms

FILE_PATTERN = re.compile(r"\b[\w./\\-]+\.(?:py|ts|tsx|js|jsx|java|json|yaml|yml|md|sql|sh)\b")
SYMBOL_PATTERN = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]{2,}\b")
WORD_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{2,}")
STOPWORDS = {
    "the",
    "and",
    "for",
    "with",
    "from",
    "into",
    "this",
    "that",
    "when",
    "then",
    "should",
    "would",
    "could",
    "please",
    "update",
    "change",
    "modify",
    "fix",
    "add",
    "build",
    "create",
    "logic",
    "tests",
    "test",
    "request",
    "tasks",
    "task",
    "files",
    "file",
    "code",
    "coding",
    "natural",
    "language",
    "print",
    "find",
    "relevant",
    "keep",
    "under",
    "against",
    "name",
    "simpler",
    "baselines",
}
PHRASE_HINTS = {
    "cli": ["cli", "command", "__main__", "main"],
    "benchmark": ["benchmark", "evaluation", "leaderboard", "metrics"],
    "harness": ["harness", "runner", "benchmark"],
    "retrieval": ["retrieval", "search", "index"],
    "symbol": ["symbol", "symbols"],
    "planning": ["plan", "planner", "planning"],
    "workspace": ["workspace"],
    "test": ["tests", "test"],
}


class RuleBasedCodeDecomposer:
    def extract(self, request: str) -> list[CodeAtom]:
        lowered = request.lower()

        # PHASE 1 FIX: Handle location/question queries specially
        if self._is_location_query(request):
            return self._extract_location_atoms(request)

        relation_hits: dict[str, list[str]] = defaultdict(list)
        for relation, keywords in RELATION_KEYWORDS.items():
            for keyword in keywords:
                if keyword in lowered:
                    relation_hits[relation].append(keyword)

        files = FILE_PATTERN.findall(request)
        symbols = self._extract_symbols(request, files)
        support_terms = self.extract_support_terms(request)
        anchors = files + symbols
        if not anchors:
            anchors = [self._fallback_anchor(request)]

        atoms: list[CodeAtom] = []
        for relation, evidence_words in relation_hits.items() or {"MODIFIES": ["request"]}.items():
            feature = self._extract_feature_phrase(request, evidence_words[0])
            entity = self._entity_for_relation(relation, feature, files, symbols, anchors)
            target = self._target_for_relation(relation, request, files, symbols, entity)
            atoms.append(
                CodeAtom(
                    entity=entity,
                    relation=relation,
                    target=target,
                    confidence=0.9 if relation != "MODIFIES" else 0.75,
                    evidence=", ".join(evidence_words),
                    modifiers={"support_terms": support_terms[:12]},
                )
            )
        atoms.extend(self._support_atoms(request, files, symbols, support_terms))
        return filter_supported_code_atoms(atoms)

    def extract_support_terms(self, request: str) -> list[str]:
        lowered = request.lower()
        files = FILE_PATTERN.findall(request)
        symbols = self._extract_symbols(request, files)
        terms: list[str] = []

        for file_path in files:
            terms.append(file_path)
            path = Path(file_path.replace("\\", "/"))
            terms.append(path.stem)
            terms.extend(part for part in path.parts if part not in {"."})

        for symbol in symbols:
            terms.append(symbol)

        for phrase, hinted_terms in PHRASE_HINTS.items():
            if phrase in lowered:
                terms.extend(hinted_terms)

        for word in WORD_PATTERN.findall(request):
            lowered_word = word.lower()
            if lowered_word in STOPWORDS:
                continue
            terms.append(word)

        compacted: list[str] = []
        for term in terms:
            cleaned = " ".join(term.strip().split())
            if not cleaned:
                continue
            lowered_cleaned = cleaned.lower()
            if lowered_cleaned in STOPWORDS:
                continue
            if cleaned not in compacted:
                compacted.append(cleaned)
        return compacted

    def _extract_symbols(self, request: str, files: list[str]) -> list[str]:
        candidates = []
        for match in SYMBOL_PATTERN.findall(request):
            if match.lower() in STOPWORDS:
                continue
            if any(match in file_path for file_path in files):
                continue
            if match[0].islower() and match.lower() == match and "_" not in match:
                continue
            candidates.append(match)
        return sorted(set(candidates))

    def _extract_feature_phrase(self, request: str, keyword: str) -> str | None:
        pattern = re.compile(
            rf"\b{re.escape(keyword)}\b\s+(?P<phrase>.+?)(?=(?:\s+\b(?:to|in|for|with|without|on|at)\b|\s+\band\b|,|$))",
            flags=re.IGNORECASE,
        )
        match = pattern.search(request)
        if not match:
            return None
        phrase = " ".join(match.group("phrase").split())
        if phrase.lower() in STOPWORDS:
            return None
        return phrase

    def _entity_for_relation(
        self,
        relation: str,
        feature: str | None,
        files: list[str],
        symbols: list[str],
        anchors: list[str],
    ) -> str:
        if relation == "TESTS":
            if symbols:
                return symbols[0]
            if files:
                return files[0]
        if relation == "INVESTIGATES" and feature:
            return feature
        if feature:
            return feature
        if symbols:
            return symbols[0]
        if relation in {"CONFIGURES", "TESTS"} and files:
            return files[0]
        return anchors[0]

    def _target_for_relation(
        self,
        relation: str,
        request: str,
        files: list[str],
        symbols: list[str],
        entity: str,
    ) -> str | None:
        lowered = request.lower()
        if relation == "TESTS":
            for file_path in files:
                if "test" in file_path.lower():
                    return file_path
            return "tests"
        if relation == "CONFIGURES":
            for file_path in files:
                if any(token in file_path.lower() for token in ("config", "json", "yaml", "yml", "env")):
                    return file_path
            return "configuration"
        if relation == "PRESERVES":
            if "api" in lowered:
                return "public API"
            return "backward compatibility"
        if relation == "INVESTIGATES":
            return files[0] if files else (symbols[0] if symbols else None)
        for file_path in files:
            if file_path != entity:
                return file_path
        for symbol in symbols:
            if symbol != entity:
                return symbol
        return None

    def _support_atoms(
        self,
        request: str,
        files: list[str],
        symbols: list[str],
        support_terms: list[str],
    ) -> list[CodeAtom]:
        if "tests" not in {term.lower() for term in support_terms}:
            return []
        target = next((file_path for file_path in files if "test" in file_path.lower()), "tests")
        entity = symbols[0] if symbols else self._fallback_anchor(request)
        return [
            CodeAtom(
                entity=entity,
                relation="TESTS",
                target=target,
                confidence=0.65,
                evidence="support:test",
                modifiers={"support_terms": support_terms[:12]},
            )
        ]

    @staticmethod
    def _is_location_query(request: str) -> bool:
        """PHASE 1 FIX: Detect location/question queries like 'Where is X?' or 'What is Y?'"""
        lowered = request.lower().strip()
        question_words = ['where', 'what', 'which', 'who']
        return any(lowered.startswith(word) for word in question_words)

    def _extract_location_atoms(self, request: str) -> list[CodeAtom]:
        """
        PHASE 1 FIX: Extract atoms for location queries.

        Example: "Where is the model training loop implemented?"
        -> Extract: "model", "training", "loop" as search terms
        -> Relation: INVESTIGATES (looking for something)
        """
        # Remove question words and common filler words
        cleaned = request.lower()
        for word in ['where', 'what', 'which', 'who', 'is', 'are', 'the', 'a', 'an', 'implemented', 'defined', 'located']:
            cleaned = re.sub(rf'\b{word}\b', '', cleaned, flags=re.IGNORECASE)

        # Extract files and symbols
        files = FILE_PATTERN.findall(request)
        symbols = self._extract_symbols(request, files)
        support_terms = self.extract_support_terms(request)

        # For location queries, extract key nouns/phrases
        key_terms = []
        for word in WORD_PATTERN.findall(cleaned):
            word_clean = word.strip()
            if word_clean and word_clean.lower() not in STOPWORDS and len(word_clean) > 2:
                key_terms.append(word_clean)

        # Build entity from key terms (e.g., "model training loop" -> "training loop")
        if key_terms:
            # Take the most meaningful terms (usually last 1-3 words in the phrase)
            entity = " ".join(key_terms[-2:]) if len(key_terms) >= 2 else key_terms[-1]
        elif symbols:
            entity = symbols[0]
        elif files:
            entity = files[0]
        else:
            entity = self._fallback_anchor(request)

        # Use INVESTIGATES relation for location queries
        atom = CodeAtom(
            entity=entity,
            relation="INVESTIGATES",
            target=None,
            confidence=0.85,
            evidence="location_query",
            modifiers={"support_terms": support_terms[:12], "query_type": "location"},
        )

        return [atom]

    @staticmethod
    def _fallback_anchor(request: str) -> str:
        words = [word for word in re.findall(r"[A-Za-z0-9_.-]+", request) if word.lower() not in STOPWORDS]
        return words[0] if words else "workspace"
