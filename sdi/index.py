from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from time import perf_counter

from .models import AtomSet, RetrievedChunk, SemanticAtom


@dataclass(slots=True)
class Posting:
    chunk_id: str
    doc_id: str
    atom_id: str
    atom_confidence: float
    score: float
    polarity: str
    target_id: str | None
    relation: str


@dataclass(slots=True)
class CandidateState:
    chunk_id: str
    doc_id: str
    score: float = 0.0
    matched_tier: str = "TIER_1"
    matched_atoms: set[str] = field(default_factory=set)
    chain_ids: set[str] = field(default_factory=set)


class TierSelector:
    @staticmethod
    def select(atom: SemanticAtom) -> str:
        if atom.target is not None and atom.polarity != "UNCERTAIN":
            return "TIER_3"
        if atom.relation:
            return "TIER_2"
        return "TIER_1"


class InMemoryTieredIndex:
    TIER_WEIGHT = {"TIER_1": 0.4, "TIER_2": 0.7, "TIER_3": 1.0, "CHAIN": 0.85}
    MIN_HITS = 3

    def __init__(self) -> None:
        self.tier1: dict[str, list[Posting]] = defaultdict(list)
        self.tier2: dict[str, list[Posting]] = defaultdict(list)
        self.tier3: dict[str, list[Posting]] = defaultdict(list)
        self.atom_sets: dict[str, AtomSet] = {}
        self.chains: dict[str, dict] = {}

    def index_atom_set(self, atom_set: AtomSet) -> None:
        self.atom_sets[atom_set.chunk_id] = atom_set
        for atom in atom_set.atoms:
            posting = Posting(
                chunk_id=atom_set.chunk_id,
                doc_id=atom_set.doc_id,
                atom_id=atom.atom_id,
                atom_confidence=atom.confidence,
                score=max(atom.confidence, 0.1),
                polarity=atom.polarity,
                target_id=atom.target.canonical_id if atom.target else None,
                relation=atom.relation,
            )
            self.tier1[atom.entity.canonical_id].append(posting)
            self.tier2[self._tier2_key(atom)].append(posting)
            self.tier3[self._tier3_key(atom)].append(posting)
        self._rebuild_chains_for(atom_set)

    def retrieve(
        self,
        query_atoms: list[SemanticAtom],
        max_candidates: int = 50,
        top_k: int = 10,
        domain_filter: str | None = None,
        include_chains: bool = True,
    ) -> tuple[list[RetrievedChunk], float, list[str]]:
        started = perf_counter()
        candidate_map: dict[str, CandidateState] = {}
        tiers_searched: list[str] = []

        for atom in query_atoms:
            entry_tier = TierSelector.select(atom)
            tier_hits: list[tuple[str, list[Posting]]] = []

            if entry_tier == "TIER_3":
                tier_hits.append(("TIER_3", self._search_tier3(atom)))
            elif entry_tier == "TIER_2":
                tier_hits.append(("TIER_2", self._search_tier2(atom)))
                if atom.target is not None:
                    tier_hits.append(("TIER_3", self._search_tier3(atom)))
            else:
                tier_hits.append(("TIER_1", self._search_tier1(atom)))

            merged_hit_count = sum(len(hits) for _, hits in tier_hits)
            if merged_hit_count < self.MIN_HITS and entry_tier == "TIER_3":
                tier_hits.append(("TIER_2", self._search_tier2(atom)))
                merged_hit_count = sum(len(hits) for _, hits in tier_hits)
            if merged_hit_count < self.MIN_HITS and entry_tier in {"TIER_2", "TIER_3"}:
                tier_hits.append(("TIER_1", self._search_tier1(atom)))

            for tier_name, hits in tier_hits:
                if tier_name not in tiers_searched:
                    tiers_searched.append(tier_name)
                for hit in hits:
                    atom_set = self.atom_sets.get(hit.chunk_id)
                    if atom_set is None:
                        continue
                    if domain_filter and domain_filter not in atom_set.domain_tags:
                        continue
                    weighted_score = self.TIER_WEIGHT[tier_name] * atom.confidence * hit.score
                    self._merge_candidate(candidate_map, hit, weighted_score, tier_name)

        if include_chains:
            for chunk_id, chain_score, chain_id in self._search_chains(query_atoms):
                atom_set = self.atom_sets.get(chunk_id)
                if atom_set is None:
                    continue
                if domain_filter and domain_filter not in atom_set.domain_tags:
                    continue
                state = candidate_map.setdefault(
                    chunk_id,
                    CandidateState(chunk_id=chunk_id, doc_id=atom_set.doc_id),
                )
                state.score = max(state.score, chain_score)
                state.chain_ids.add(chain_id)

        ordered = sorted(candidate_map.values(), key=lambda item: item.score, reverse=True)[:max_candidates]
        results = [self._to_retrieved_chunk(candidate) for candidate in ordered[:top_k]]
        elapsed_ms = round((perf_counter() - started) * 1000, 2)
        return results, elapsed_ms, tiers_searched

    def keyword_fallback_search(self, query: str, limit: int = 5) -> list[RetrievedChunk]:
        query_terms = {token for token in self._tokenize(query) if len(token) > 2}
        scored: list[tuple[float, AtomSet]] = []
        for atom_set in self.atom_sets.values():
            chunk_terms = set(self._tokenize(atom_set.raw_text))
            overlap = len(query_terms & chunk_terms)
            if overlap:
                scored.append((overlap / max(len(query_terms), 1), atom_set))
        scored.sort(key=lambda item: item[0], reverse=True)
        results: list[RetrievedChunk] = []
        for score, atom_set in scored[:limit]:
            results.append(
                RetrievedChunk(
                    chunk_id=atom_set.chunk_id,
                    doc_id=atom_set.doc_id,
                    score=round(score, 4),
                    matched_tier="FALLBACK",
                    matched_atoms=[atom.atom_id for atom in atom_set.atoms],
                    raw_text=atom_set.raw_text,
                    atoms=list(atom_set.atoms),
                    metadata=dict(atom_set.metadata),
                )
            )
        return results

    def stats(self) -> dict[str, int]:
        return {
            "document_count": len({atom_set.doc_id for atom_set in self.atom_sets.values()}),
            "chunk_count": len(self.atom_sets),
            "atom_count": sum(len(atom_set.atoms) for atom_set in self.atom_sets.values()),
            "chain_count": len(self.chains),
            "tier1_key_count": len(self.tier1),
            "tier2_key_count": len(self.tier2),
            "tier3_key_count": len(self.tier3),
        }

    def _search_tier1(self, atom: SemanticAtom) -> list[Posting]:
        return list(self.tier1.get(atom.entity.canonical_id, []))

    def _search_tier2(self, atom: SemanticAtom) -> list[Posting]:
        hits = list(self.tier2.get(self._tier2_key(atom), []))
        if atom.target is None:
            return hits
        boosted: list[Posting] = []
        for hit in hits:
            score = hit.score
            if hit.target_id == atom.target.canonical_id:
                score += 0.25
            boosted.append(
                Posting(
                    chunk_id=hit.chunk_id,
                    doc_id=hit.doc_id,
                    atom_id=hit.atom_id,
                    atom_confidence=hit.atom_confidence,
                    score=score,
                    polarity=hit.polarity,
                    target_id=hit.target_id,
                    relation=hit.relation,
                )
            )
        return boosted

    def _search_tier3(self, atom: SemanticAtom) -> list[Posting]:
        if atom.target is None:
            return []
        if atom.polarity == "UNCERTAIN":
            results: list[Posting] = []
            for polarity in ("POS", "NEG"):
                key = self._tier3_key(atom, polarity_override=polarity)
                results.extend(self.tier3.get(key, []))
            return results
        return list(self.tier3.get(self._tier3_key(atom), []))

    def _merge_candidate(self, candidate_map: dict[str, CandidateState], posting: Posting, score: float, tier_name: str) -> None:
        state = candidate_map.setdefault(
            posting.chunk_id,
            CandidateState(chunk_id=posting.chunk_id, doc_id=posting.doc_id),
        )
        state.score = max(state.score, score)
        if self.TIER_WEIGHT[tier_name] >= self.TIER_WEIGHT.get(state.matched_tier, 0.0):
            state.matched_tier = tier_name
        state.matched_atoms.add(posting.atom_id)

    def _to_retrieved_chunk(self, candidate: CandidateState) -> RetrievedChunk:
        atom_set = self.atom_sets[candidate.chunk_id]
        return RetrievedChunk(
            chunk_id=candidate.chunk_id,
            doc_id=candidate.doc_id,
            score=round(candidate.score, 4),
            matched_tier=candidate.matched_tier,
            matched_atoms=sorted(candidate.matched_atoms),
            raw_text=atom_set.raw_text,
            chain_ids=sorted(candidate.chain_ids),
            atoms=list(atom_set.atoms),
            metadata=dict(atom_set.metadata),
        )

    def _rebuild_chains_for(self, atom_set: AtomSet) -> None:
        for left in atom_set.atoms:
            if left.target is None:
                continue
            for right in atom_set.atoms:
                if left.atom_id == right.atom_id:
                    continue
                if left.target.canonical_id != right.entity.canonical_id:
                    continue
                chain_id = f"chain:{atom_set.chunk_id}:{left.atom_id[:8]}:{right.atom_id[:8]}"
                self.chains[chain_id] = {
                    "chunk_id": atom_set.chunk_id,
                    "entry_key": self._tier2_key(left),
                    "chain_id": chain_id,
                    "score": 0.72,
                }

    def _search_chains(self, query_atoms: list[SemanticAtom]) -> list[tuple[str, float, str]]:
        hits: list[tuple[str, float, str]] = []
        entry_keys = {self._tier2_key(atom) for atom in query_atoms if atom.relation}
        for chain in self.chains.values():
            if chain["entry_key"] in entry_keys:
                hits.append((chain["chunk_id"], chain["score"], chain["chain_id"]))
        return hits

    @staticmethod
    def _tier2_key(atom: SemanticAtom) -> str:
        return f"{atom.entity.canonical_id}::{atom.relation}"

    @staticmethod
    def _tier3_key(atom: SemanticAtom, polarity_override: str | None = None) -> str:
        target_id = atom.target.canonical_id if atom.target else "null"
        polarity = polarity_override or atom.polarity
        return f"{atom.entity.canonical_id}::{atom.relation}::{target_id}::{polarity}"

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        return [token for token in ''.join(ch.lower() if ch.isalnum() else ' ' for ch in text).split() if token]
