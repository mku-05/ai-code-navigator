from __future__ import annotations

import re
from typing import Iterable

from .canonicalizer import EntityCatalog
from .models import AtomSet, DomainTag, Polarity, SemanticAtom, SourceReference


class RuleBasedDecomposer:
    MODEL_VERSION = "rule-based-v0.1"

    def __init__(self, catalog: EntityCatalog | None = None) -> None:
        self.catalog = catalog or EntityCatalog()

    def extract(
        self,
        text: str,
        mode: str = "INGEST",
        domain_hint: str | None = None,
        doc_id: str = "doc-local",
        chunk_id: str = "chunk-local",
        metadata: dict | None = None,
    ) -> AtomSet:
        atoms: list[SemanticAtom] = []
        for sentence, start, end in self._iter_sentences(text):
            atoms.extend(self._extract_sentence(sentence, mode, doc_id, chunk_id, start, end))

        if not atoms:
            atoms.extend(self._fallback_atoms(text, mode, doc_id, chunk_id))

        domain_tags = [domain_hint] if domain_hint else [self.classify_domain(text)]
        return AtomSet(
            chunk_id=chunk_id,
            doc_id=doc_id,
            atoms=atoms,
            raw_text=text.strip(),
            domain_tags=domain_tags,
            model_version=self.MODEL_VERSION,
            metadata=metadata or {},
        )

    def classify_domain(self, text: str) -> str:
        lowered = text.lower()
        medical_markers = [
            "metformin",
            "aspirin",
            "hypoglycemia",
            "diabetes",
            "renal",
            "egfr",
            "colorectal cancer",
        ]
        if any(marker in lowered for marker in medical_markers):
            return DomainTag.MEDICAL.value
        return DomainTag.GENERAL.value

    def _extract_sentence(
        self,
        sentence: str,
        mode: str,
        doc_id: str,
        chunk_id: str,
        char_start: int,
        char_end: int,
    ) -> list[SemanticAtom]:
        cleaned = self._clean(sentence)
        if not cleaned:
            return []

        extractors = [
            self._query_patterns,
            self._treatment_pattern,
            self._contrast_cause_pattern,
            self._negative_cause_pattern,
            self._no_evidence_pattern,
            self._risk_reduction_pattern,
            self._reduction_pattern,
            self._negative_use_pattern,
            self._generic_positive_relation_pattern,
            self._measurement_pattern,
        ]

        for extractor in extractors:
            atoms = extractor(cleaned, mode, doc_id, chunk_id, char_start, char_end)
            if atoms:
                return atoms
        return []

    def _iter_sentences(self, text: str) -> Iterable[tuple[str, int, int]]:
        for match in re.finditer(r"[^.!?]+[.!?]?", text, re.DOTALL):
            sentence = match.group(0).strip()
            if sentence:
                yield sentence, match.start(), match.end()

    def _query_patterns(
        self,
        sentence: str,
        mode: str,
        doc_id: str,
        chunk_id: str,
        char_start: int,
        char_end: int,
    ) -> list[SemanticAtom]:
        lowered = sentence.lower().strip()
        if mode.upper() != "QUERY":
            return []

        query_patterns = [
            (r"^(?:does|do|did) (?P<entity>.+?) (?P<verb>prevent|cause|treat|reduce) (?P<target>.+?)\??$", None),
            (r"^(?:can|should) (?P<entity>.+?) be used in patients with (?P<target>.+?)\??$", "USED_IN"),
            (r"^what does (?P<entity>.+?) (?P<verb>treat|cause|prevent)\??$", None),
        ]
        for pattern, forced_relation in query_patterns:
            match = re.match(pattern, lowered)
            if not match:
                continue
            groups = match.groupdict()
            relation = forced_relation or self._map_verb(groups.get("verb", "related"))
            return [
                self._atom(
                    entity_surface=groups["entity"],
                    relation=relation,
                    target_surface=groups.get("target"),
                    polarity=Polarity.UNCERTAIN.value,
                    confidence=0.88,
                    modifiers={},
                    doc_id=doc_id,
                    chunk_id=chunk_id,
                    char_start=char_start,
                    char_end=char_end,
                )
            ]
        return []

    def _treatment_pattern(self, sentence: str, mode: str, doc_id: str, chunk_id: str, char_start: int, char_end: int) -> list[SemanticAtom]:
        match = re.match(
            r"^(?P<entity>.+?) is the first-line (?:medication|treatment) for (?:the treatment of )?(?P<target>.+?)$",
            sentence,
            flags=re.IGNORECASE,
        )
        if not match:
            return []
        return [
            self._atom(
                entity_surface=match.group("entity"),
                relation="TREATS",
                target_surface=match.group("target"),
                polarity=Polarity.POS.value,
                confidence=0.97,
                modifiers={"RANK": "first-line"},
                doc_id=doc_id,
                chunk_id=chunk_id,
                char_start=char_start,
                char_end=char_end,
            )
        ]

    def _contrast_cause_pattern(self, sentence: str, mode: str, doc_id: str, chunk_id: str, char_start: int, char_end: int) -> list[SemanticAtom]:
        match = re.match(
            r"^Unlike (?P<contrast>[^,]+), (?P<entity>.+?) does not cause (?P<target>.+?)(?: in (?P<qualifier>.+))?$",
            sentence,
            flags=re.IGNORECASE,
        )
        if not match:
            return []
        qualifier = match.group("qualifier")
        atoms = [
            self._atom(
                entity_surface=match.group("entity"),
                relation="CAUSES",
                target_surface=match.group("target"),
                polarity=Polarity.NEG.value,
                confidence=0.95,
                modifiers={"QUALIFIER": qualifier} if qualifier else {},
                doc_id=doc_id,
                chunk_id=chunk_id,
                char_start=char_start,
                char_end=char_end,
            ),
            self._atom(
                entity_surface=match.group("contrast"),
                relation="CAUSES",
                target_surface=match.group("target"),
                polarity=Polarity.POS.value,
                confidence=0.88,
                modifiers={"INFERENCE": "implied_by_contrast"},
                doc_id=doc_id,
                chunk_id=chunk_id,
                char_start=char_start,
                char_end=char_end,
            ),
        ]
        return atoms

    def _negative_cause_pattern(self, sentence: str, mode: str, doc_id: str, chunk_id: str, char_start: int, char_end: int) -> list[SemanticAtom]:
        match = re.match(
            r"^(?P<entity>.+?) does not cause (?P<target>.+?)(?: in (?P<qualifier>.+))?$",
            sentence,
            flags=re.IGNORECASE,
        )
        if not match:
            return []
        modifiers = {}
        if match.group("qualifier"):
            modifiers["QUALIFIER"] = match.group("qualifier")
        return [
            self._atom(
                entity_surface=match.group("entity"),
                relation="CAUSES",
                target_surface=match.group("target"),
                polarity=Polarity.NEG.value,
                confidence=0.95,
                modifiers=modifiers,
                doc_id=doc_id,
                chunk_id=chunk_id,
                char_start=char_start,
                char_end=char_end,
            )
        ]

    def _no_evidence_pattern(self, sentence: str, mode: str, doc_id: str, chunk_id: str, char_start: int, char_end: int) -> list[SemanticAtom]:
        match = re.search(
            r"no evidence that (?P<entity>.+?) (?P<verb>prevents|causes|treats|reduces) (?P<target>.+?)(?: in (?P<population>.+))?$",
            sentence,
            flags=re.IGNORECASE,
        )
        if not match:
            return []
        relation = self._map_verb(match.group("verb"))
        modifiers = {}
        if match.group("population"):
            modifiers["POPULATION"] = match.group("population")
        modifiers["EVIDENCE"] = "no evidence"
        return [
            self._atom(
                entity_surface=match.group("entity"),
                relation=relation,
                target_surface=match.group("target"),
                polarity=Polarity.NEG.value,
                confidence=0.91,
                modifiers=modifiers,
                doc_id=doc_id,
                chunk_id=chunk_id,
                char_start=char_start,
                char_end=char_end,
            )
        ]

    def _risk_reduction_pattern(self, sentence: str, mode: str, doc_id: str, chunk_id: str, char_start: int, char_end: int) -> list[SemanticAtom]:
        match = re.match(
            r"^(?:Several studies suggest )?(?P<entity>.+?) may (?:reduce|lower) the risk of (?P<target>.+?)(?: in (?P<population>.+))?$",
            sentence,
            flags=re.IGNORECASE,
        )
        if not match:
            return []
        modifiers = {}
        if match.group("population"):
            modifiers["POPULATION"] = match.group("population")
        return [
            self._atom(
                entity_surface=match.group("entity"),
                relation="PREVENTS",
                target_surface=match.group("target"),
                polarity=Polarity.POS.value,
                confidence=0.78,
                modifiers=modifiers,
                doc_id=doc_id,
                chunk_id=chunk_id,
                char_start=char_start,
                char_end=char_end,
            )
        ]

    def _reduction_pattern(self, sentence: str, mode: str, doc_id: str, chunk_id: str, char_start: int, char_end: int) -> list[SemanticAtom]:
        match = re.match(
            r"^(?:A (?P<temporal>\d{4}) meta-analysis showed that )?(?P<entity>.+?) reduces (?P<target>.+?) by (?P<degree>.+?)(?: compared to (?P<comparator>.+))?$",
            sentence,
            flags=re.IGNORECASE,
        )
        if not match:
            return []
        modifiers = {"DEGREE": match.group("degree")}
        if match.group("temporal"):
            modifiers["TEMPORAL"] = match.group("temporal")
            modifiers["EVIDENCE"] = "meta-analysis"
        if match.group("comparator"):
            modifiers["COMPARATOR"] = match.group("comparator")
        return [
            self._atom(
                entity_surface=match.group("entity"),
                relation="REDUCES",
                target_surface=match.group("target"),
                polarity=Polarity.POS.value,
                confidence=0.94,
                modifiers=modifiers,
                doc_id=doc_id,
                chunk_id=chunk_id,
                char_start=char_start,
                char_end=char_end,
            )
        ]

    def _negative_use_pattern(self, sentence: str, mode: str, doc_id: str, chunk_id: str, char_start: int, char_end: int) -> list[SemanticAtom]:
        match = re.match(
            r"^(?:However, )?(?P<entity>.+?) should not be used in patients with (?P<target>.+?)(?: \((?P<threshold>[^)]+)\))?$",
            sentence,
            flags=re.IGNORECASE,
        )
        if not match:
            return []
        atoms = [
            self._atom(
                entity_surface=match.group("entity"),
                relation="USED_IN",
                target_surface=match.group("target"),
                polarity=Polarity.NEG.value,
                confidence=0.96,
                modifiers={"THRESHOLD": match.group("threshold")} if match.group("threshold") else {},
                doc_id=doc_id,
                chunk_id=chunk_id,
                char_start=char_start,
                char_end=char_end,
            )
        ]
        if match.group("threshold"):
            atoms.append(
                self._atom(
                    entity_surface=match.group("target"),
                    relation="MEASURED_AS",
                    target_surface=match.group("threshold"),
                    polarity=Polarity.POS.value,
                    confidence=0.93,
                    modifiers={"UNIT": "mL/min"} if "ml/min" in match.group("threshold").lower() else {},
                    doc_id=doc_id,
                    chunk_id=chunk_id,
                    char_start=char_start,
                    char_end=char_end,
                )
            )
        return atoms

    def _generic_positive_relation_pattern(self, sentence: str, mode: str, doc_id: str, chunk_id: str, char_start: int, char_end: int) -> list[SemanticAtom]:
        match = re.match(
            r"^(?P<entity>.+?) (?:commonly |may |can )?(?P<verb>causes|cause|prevents|prevent|treats|treat) (?P<target>.+?)(?:, especially in (?P<population>.+))?$",
            sentence,
            flags=re.IGNORECASE,
        )
        if not match:
            return []
        modifiers = {}
        if match.group("population"):
            modifiers["POPULATION"] = match.group("population")
        return [
            self._atom(
                entity_surface=match.group("entity"),
                relation=self._map_verb(match.group("verb")),
                target_surface=match.group("target"),
                polarity=Polarity.POS.value,
                confidence=0.84,
                modifiers=modifiers,
                doc_id=doc_id,
                chunk_id=chunk_id,
                char_start=char_start,
                char_end=char_end,
            )
        ]

    def _measurement_pattern(self, sentence: str, mode: str, doc_id: str, chunk_id: str, char_start: int, char_end: int) -> list[SemanticAtom]:
        match = re.match(
            r"^(?P<entity>.+?) (?:falls below|below) (?P<target>.+)$",
            sentence,
            flags=re.IGNORECASE,
        )
        if not match:
            return []
        return [
            self._atom(
                entity_surface=match.group("entity"),
                relation="MEASURED_AS",
                target_surface=match.group("target"),
                polarity=Polarity.POS.value,
                confidence=0.82,
                modifiers={},
                doc_id=doc_id,
                chunk_id=chunk_id,
                char_start=char_start,
                char_end=char_end,
            )
        ]

    def _fallback_atoms(self, text: str, mode: str, doc_id: str, chunk_id: str) -> list[SemanticAtom]:
        entities = self.catalog.find_known_surfaces(text)
        if not entities:
            return []
        return [
            self._atom(
                entity_surface=entities[0],
                relation="MENTIONS",
                target_surface=None,
                polarity=Polarity.UNCERTAIN.value if mode.upper() == "QUERY" else Polarity.POS.value,
                confidence=0.35,
                modifiers={},
                doc_id=doc_id,
                chunk_id=chunk_id,
                char_start=0,
                char_end=len(text),
            )
        ]

    def _atom(
        self,
        entity_surface: str,
        relation: str,
        target_surface: str | None,
        polarity: str,
        confidence: float,
        modifiers: dict[str, str],
        doc_id: str,
        chunk_id: str,
        char_start: int,
        char_end: int,
    ) -> SemanticAtom:
        entity = self.catalog.lookup(self._clean(entity_surface))
        target = self.catalog.lookup(self._clean(target_surface)) if target_surface else None
        return SemanticAtom(
            entity=entity,
            relation=relation,
            target=target,
            polarity=polarity,
            confidence=confidence,
            modifiers={key: value for key, value in modifiers.items() if value},
            source_ref=SourceReference(doc_id=doc_id, chunk_id=chunk_id, char_start=char_start, char_end=char_end),
        )

    @staticmethod
    def _clean(text: str | None) -> str:
        if not text:
            return ""
        value = text.strip().strip(".?!,;:")
        value = re.sub(r"\s+", " ", value)
        value = re.sub(r"^(the|a|an) ", "", value, flags=re.IGNORECASE)
        return value.strip()

    @staticmethod
    def _map_verb(verb: str) -> str:
        mapping = {
            "prevent": "PREVENTS",
            "prevents": "PREVENTS",
            "cause": "CAUSES",
            "causes": "CAUSES",
            "treat": "TREATS",
            "treats": "TREATS",
            "reduce": "REDUCES",
            "reduces": "REDUCES",
        }
        return mapping.get(verb.lower(), verb.upper())
