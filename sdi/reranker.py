from __future__ import annotations

from dataclasses import dataclass

from .models import Polarity, RetrievedChunk, SemanticAtom


@dataclass(slots=True)
class MatchResult:
    score: float
    match_type: str
    atom_id: str | None


class AtomSetReranker:
    def __init__(self, overlap_weight: float = 0.55, entail_weight: float = 0.15, polarity_weight: float = 0.30) -> None:
        self.overlap_weight = overlap_weight
        self.entail_weight = entail_weight
        self.polarity_weight = polarity_weight

    def rank(self, query_atoms: list[SemanticAtom], candidates: list[RetrievedChunk], top_k: int) -> list[RetrievedChunk]:
        rescored: list[RetrievedChunk] = []
        for chunk in candidates:
            overlap_score = 0.0
            entail_score = 0.0
            polarity_score = 0.0
            matched_atom_ids = set(chunk.matched_atoms)
            for query_atom in query_atoms:
                best_match = self._find_best_match(query_atom, chunk.atoms)
                if best_match.match_type == "EXACT":
                    overlap_score += best_match.score
                elif best_match.match_type == "ENTAILED":
                    entail_score += best_match.score * 0.7
                if best_match.atom_id:
                    matched_atom_ids.add(best_match.atom_id)

                matched_atom = next((atom for atom in chunk.atoms if atom.atom_id == best_match.atom_id), None)
                if matched_atom and query_atom.polarity == matched_atom.polarity:
                    polarity_score += 1.0
                elif matched_atom and query_atom.polarity != Polarity.UNCERTAIN.value and matched_atom.polarity != Polarity.UNCERTAIN.value:
                    polarity_score -= 2.0

            chunk.score = round(
                (chunk.score * 0.35)
                + (self.overlap_weight * overlap_score)
                + (self.entail_weight * entail_score)
                + (self.polarity_weight * polarity_score),
                4,
            )
            chunk.matched_atoms = sorted(matched_atom_ids)
            rescored.append(chunk)
        rescored.sort(key=lambda item: item.score, reverse=True)
        return rescored[:top_k]

    def _find_best_match(self, query_atom: SemanticAtom, candidate_atoms: list[SemanticAtom]) -> MatchResult:
        best = MatchResult(score=0.0, match_type="NONE", atom_id=None)
        for candidate in candidate_atoms:
            exact = (
                query_atom.entity.canonical_id == candidate.entity.canonical_id
                and query_atom.relation == candidate.relation
                and ((query_atom.target is None and candidate.target is None) or (
                    query_atom.target is not None and candidate.target is not None and query_atom.target.canonical_id == candidate.target.canonical_id
                ))
            )
            if exact:
                score = query_atom.confidence * candidate.confidence
                if score > best.score:
                    best = MatchResult(score=score, match_type="EXACT", atom_id=candidate.atom_id)
                continue

            partial = (
                query_atom.entity.canonical_id == candidate.entity.canonical_id
                and query_atom.relation == candidate.relation
            )
            if partial:
                score = query_atom.confidence * candidate.confidence * 0.6
                if score > best.score:
                    best = MatchResult(score=score, match_type="ENTAILED", atom_id=candidate.atom_id)
        return best
