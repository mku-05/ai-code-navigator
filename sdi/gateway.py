from __future__ import annotations

from time import perf_counter
from uuid import uuid4

from .decomposer import RuleBasedDecomposer
from .index import InMemoryTieredIndex
from .models import AtomSet, QueryConfig, RetrievedChunk, SemanticAtom
from .reranker import AtomSetReranker


class SDIGateway:
    def __init__(self, decomposer: RuleBasedDecomposer | None = None) -> None:
        self.decomposer = decomposer or RuleBasedDecomposer()
        self.index = InMemoryTieredIndex()
        self.reranker = AtomSetReranker()

    def decompose(self, text: str, mode: str = "QUERY", domain_hint: str | None = None, doc_id: str | None = None, chunk_id: str | None = None) -> dict:
        started = perf_counter()
        atom_set = self.decomposer.extract(
            text=text,
            mode=mode,
            domain_hint=domain_hint,
            doc_id=doc_id or "doc-query",
            chunk_id=chunk_id or "chunk-query",
        )
        elapsed_ms = round((perf_counter() - started) * 1000, 2)
        return {
            "atoms": [atom.to_dict() for atom in atom_set.atoms],
            "decompose_time_ms": elapsed_ms,
            "model_version": atom_set.model_version,
        }

    def ingest(self, doc_id: str, chunks: list[dict], domain_tags: list[str] | None = None, rebuild_chains: bool = False) -> dict:
        started = perf_counter()
        atoms_extracted = 0
        for chunk in chunks:
            atom_set = self.decomposer.extract(
                text=chunk["text"],
                mode="INGEST",
                domain_hint=(domain_tags or [None])[0],
                doc_id=doc_id,
                chunk_id=chunk.get("chunk_id") or str(uuid4()),
                metadata=chunk.get("metadata") or {},
            )
            if domain_tags:
                atom_set.domain_tags = list(domain_tags)
            self.index.index_atom_set(atom_set)
            atoms_extracted += len(atom_set.atoms)
        elapsed_ms = round((perf_counter() - started) * 1000, 2)
        return {
            "status": "ACCEPTED",
            "atoms_extracted": atoms_extracted,
            "chunks_indexed": len(chunks),
            "ingestion_time_ms": elapsed_ms,
            "chains_rebuilt": rebuild_chains,
        }

    def retrieve(self, query_atoms_payload: list[dict], config: QueryConfig | None = None) -> dict:
        config = config or QueryConfig()
        query_atoms = [self._atom_from_payload(payload) for payload in query_atoms_payload]
        results, retrieval_time_ms, tiers = self.index.retrieve(
            query_atoms=query_atoms,
            max_candidates=config.max_candidates,
            top_k=config.top_k,
            domain_filter=config.domain_filter,
            include_chains=config.include_chains,
        )
        return {
            "results": [result.to_dict() for result in results],
            "retrieval_time_ms": retrieval_time_ms,
            "tiers_searched": tiers,
        }

    def query(self, user_query: str, config: QueryConfig | None = None) -> dict:
        config = config or QueryConfig()
        started = perf_counter()
        query_atom_set = self.decomposer.extract(text=user_query, mode="QUERY", doc_id="query", chunk_id="query")
        inferred_domain = config.domain_filter or (query_atom_set.domain_tags[0] if query_atom_set.domain_tags else None)
        retrieval_results, retrieval_time_ms, tiers = self.index.retrieve(
            query_atoms=query_atom_set.atoms,
            max_candidates=config.max_candidates,
            top_k=config.max_candidates,
            domain_filter=inferred_domain,
            include_chains=config.include_chains,
        )
        reranked = self.reranker.rank(query_atom_set.atoms, retrieval_results, config.top_k)
        fallback_used = False
        if not reranked or (reranked and reranked[0].score < config.confidence_threshold):
            fallback = self.index.keyword_fallback_search(user_query, limit=config.top_k)
            if fallback:
                reranked = fallback
                fallback_used = True

        context = self._build_context(reranked)
        answer = self._generate_answer(user_query, query_atom_set, reranked)
        total_ms = round((perf_counter() - started) * 1000, 2)
        return {
            "query": user_query,
            "query_atoms": [atom.to_dict() for atom in query_atom_set.atoms],
            "domain": inferred_domain,
            "results": [chunk.to_dict() for chunk in reranked],
            "retrieval_time_ms": retrieval_time_ms,
            "total_time_ms": total_ms,
            "tiers_searched": tiers,
            "fallback_used": fallback_used,
            "context": context,
            "answer": answer,
        }

    def load_corpus(self, documents: list[dict]) -> list[dict]:
        receipts = []
        for document in documents:
            receipts.append(
                self.ingest(
                    doc_id=document["doc_id"],
                    chunks=document["chunks"],
                    domain_tags=document.get("domain_tags"),
                )
            )
        return receipts

    def stats(self) -> dict:
        stats = self.index.stats()
        stats["decomposer_backend"] = type(self.decomposer).__name__
        return stats

    def _build_context(self, chunks: list[RetrievedChunk]) -> str:
        lines: list[str] = []
        for index, chunk in enumerate(chunks, start=1):
            facts = []
            for atom in chunk.atoms[:4]:
                target = atom.target.surface if atom.target else "?"
                sign = "+" if atom.polarity == "POS" else "-" if atom.polarity == "NEG" else "?"
                facts.append(f"{atom.entity.surface} {atom.relation} {target} ({sign})")
            lines.append(
                f"[Passage {index} | score={chunk.score} | source={chunk.doc_id}/{chunk.chunk_id}]\n"
                f"{chunk.raw_text}\n"
                f"[KEY FACTS: {'; '.join(facts)}]"
            )
        return "\n---\n".join(lines)

    def _generate_answer(self, query: str, query_atom_set: AtomSet, chunks: list[RetrievedChunk]) -> str:
        if not chunks:
            return "I could not find enough indexed evidence to answer the question."

        query_atom = query_atom_set.atoms[0] if query_atom_set.atoms else None
        if query_atom and query.strip().lower().startswith(("does ", "do ", "did ", "can ", "should ")):
            pos_score = 0.0
            neg_score = 0.0
            best_pos = None
            best_neg = None
            for chunk in chunks:
                for atom in chunk.atoms:
                    if atom.entity.canonical_id != query_atom.entity.canonical_id:
                        continue
                    if atom.relation != query_atom.relation:
                        continue
                    if query_atom.target and atom.target and atom.target.canonical_id != query_atom.target.canonical_id:
                        continue
                    if atom.polarity == "POS":
                        pos_score += chunk.score
                        if best_pos is None or chunk.score > best_pos[0]:
                            best_pos = (chunk.score, atom, chunk)
                    elif atom.polarity == "NEG":
                        neg_score += chunk.score
                        if best_neg is None or chunk.score > best_neg[0]:
                            best_neg = (chunk.score, atom, chunk)

            if best_pos and best_neg:
                ratio = min(pos_score, neg_score) / max(pos_score, neg_score, 0.0001)
                if ratio >= 0.35:
                    return (
                        f"The evidence is mixed. I found both supporting and contradicting passages for '{query}'. "
                        f"Best positive source: {best_pos[2].doc_id}/{best_pos[2].chunk_id}. "
                        f"Best negative source: {best_neg[2].doc_id}/{best_neg[2].chunk_id}."
                    )
            if neg_score > pos_score * 1.15 and best_neg:
                _, atom, chunk = best_neg
                qualifier = atom.modifiers.get("QUALIFIER") or atom.modifiers.get("THRESHOLD")
                detail = f" {qualifier}." if qualifier else "."
                return f"No. Indexed evidence says {atom.entity.surface} {self._natural_language_relation(atom.relation, atom.polarity)} {atom.target.surface}{detail} Source: {chunk.doc_id}/{chunk.chunk_id}."
            if pos_score > neg_score * 1.15 and best_pos:
                _, atom, chunk = best_pos
                qualifier = atom.modifiers.get("POPULATION") or atom.modifiers.get("DEGREE")
                detail = f" {qualifier}." if qualifier else "."
                return f"Yes. Indexed evidence says {atom.entity.surface} {self._natural_language_relation(atom.relation, atom.polarity)} {atom.target.surface}{detail} Source: {chunk.doc_id}/{chunk.chunk_id}."
            if best_pos and best_neg:
                return (
                    f"The evidence is mixed. I found both supporting and contradicting passages for '{query}'. "
                    f"Best positive source: {best_pos[2].doc_id}/{best_pos[2].chunk_id}. "
                    f"Best negative source: {best_neg[2].doc_id}/{best_neg[2].chunk_id}."
                )

        top = chunks[0]
        return f"Top evidence comes from {top.doc_id}/{top.chunk_id}: {top.raw_text}"

    @staticmethod
    def _natural_language_relation(relation: str, polarity: str) -> str:
        phrase_map = {
            "CAUSES": "does not cause" if polarity == "NEG" else "causes",
            "PREVENTS": "does not prevent" if polarity == "NEG" else "prevents",
            "TREATS": "does not treat" if polarity == "NEG" else "treats",
            "USED_IN": "should not be used in" if polarity == "NEG" else "is used in",
            "REDUCES": "does not reduce" if polarity == "NEG" else "reduces",
        }
        return phrase_map.get(relation, relation.lower())

    def _atom_from_payload(self, payload: dict) -> SemanticAtom:
        return self.decomposer._atom(
            entity_surface=payload["entity"]["surface"],
            relation=payload["relation"],
            target_surface=(payload.get("target") or {}).get("surface"),
            polarity=payload.get("polarity", "UNCERTAIN"),
            confidence=float(payload.get("confidence", 0.5)),
            modifiers=payload.get("modifiers") or {},
            doc_id=(payload.get("source_ref") or {}).get("doc_id", "query"),
            chunk_id=(payload.get("source_ref") or {}).get("chunk_id", "query"),
            char_start=(payload.get("source_ref") or {}).get("char_start", 0),
            char_end=(payload.get("source_ref") or {}).get("char_end", 0),
        )
