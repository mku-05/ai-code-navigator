from __future__ import annotations

from pathlib import Path

from .code_index import CodeWorkspaceIndex
from .coding_decomposer import RuleBasedCodeDecomposer
from .coding_models import CodeAtom, CodeFileHit, CodePlanStep, CodeTaskPlan

PREFIX_HINTS = {
    "benchmark": ["training/"],
    "evaluation": ["training/"],
    "holdout": ["training/"],
    "cli": ["sdi/"],
    "command": ["sdi/"],
    "retrieval": ["sdi/"],
    "server": ["sdi/"],
    "runtime": ["sdi/"],
    "state": ["sdi/"],
    "sqlite": ["sdi/"],
    "json": ["sdi/"],
    "persisted": ["sdi/"],
    "store": ["sdi/"],
    "ui": ["sdi/", "frontend/"],
    "react": ["frontend/", "sdi/"],
    "dashboard": ["frontend/", "sdi/"],
}


class CodingAgent:
    def __init__(
        self,
        workspace_root: str | Path,
        *,
        decomposer: RuleBasedCodeDecomposer | None = None,
        index: CodeWorkspaceIndex | None = None,
    ) -> None:
        self.workspace_root = Path(workspace_root).resolve()
        self.decomposer = decomposer or RuleBasedCodeDecomposer()
        self.index = index or CodeWorkspaceIndex(self.workspace_root)

    @staticmethod
    def _classify_query(request: str) -> str:
        """
        PHASE 1 FIX: Classify query type to route appropriately.

        Returns:
            'question' - "Where is X?", "What does Y?", "Which file Z?"
            'task' - "Add X", "Fix Y", "Implement Z"
            'unknown' - Unclear intent
        """
        request_lower = request.lower().strip()

        # Question patterns (interrogative)
        question_starters = ['where', 'what', 'which', 'who', 'when', 'why', 'how']
        if any(request_lower.startswith(q) for q in question_starters):
            return 'question'

        # Task patterns (imperative)
        task_keywords = ['add', 'fix', 'update', 'implement', 'refactor', 'modify',
                        'create', 'remove', 'delete', 'change', 'improve', 'optimize']
        if any(keyword in request_lower for keyword in task_keywords):
            return 'task'

        return 'unknown'

    def plan_request(self, request: str) -> CodeTaskPlan:
        # PHASE 1 FIX: Classify query and adjust search strategy
        query_type = self._classify_query(request)

        atoms = self.decomposer.extract(request)
        lexical_terms = self.decomposer.extract_support_terms(request)
        preferred_prefixes = self._preferred_prefixes(lexical_terms)

        # For questions, prioritize lexical/symbol search over task decomposition
        if query_type == 'question':
            # Questions need better file/symbol search, less reliance on atoms
            structured_hits = self.index.search(atoms, limit=5)  # Reduce atom weight for questions
            lexical_hits = self.index.search_terms(lexical_terms, limit=15)  # Increase lexical for questions
        else:
            # Tasks rely more on semantic decomposition
            structured_hits = self.index.search(atoms, limit=10)
            lexical_hits = self.index.search_terms(lexical_terms, limit=10)

        related_tests = self.index.find_related_tests(
            file_paths=[hit.path for hit in structured_hits + lexical_hits],
            symbols=self._collect_symbols(atoms, structured_hits + lexical_hits),
            limit=3 if query_type == 'question' else 5,  # Fewer tests for questions
        )
        file_hits = self._merge_hits(structured_hits, lexical_hits, related_tests, preferred_prefixes, query_type)
        steps = self._build_steps(atoms, file_hits, related_tests, preferred_prefixes)
        return CodeTaskPlan(
            request=request,
            atoms=atoms,
            file_hits=file_hits,
            steps=steps,
            metadata={
                "workspace_root": str(self.workspace_root),
                "matched_file_count": len(file_hits),
                "lexical_term_count": len(lexical_terms),
                "preferred_prefixes": preferred_prefixes,
            },
        )

    def _build_steps(
        self,
        atoms: list[CodeAtom],
        file_hits: list[CodeFileHit],
        related_tests: list[CodeFileHit],
        preferred_prefixes: list[str],
    ) -> list[CodePlanStep]:
        inspect_files = [hit.path for hit in file_hits[:6]]

        # ARCHITECTURAL FIX: Use atoms to determine edit intent, not just heuristics
        implementation_files = self._implementation_files_from_atoms(atoms, file_hits, preferred_prefixes)
        test_files = self._test_files(file_hits, related_tests)
        verification = self._infer_verification_from_atoms(atoms, test_files, file_hits)
        steps = [
            CodePlanStep(
                title="Inspect likely files",
                detail="Read the top-ranked implementation and test files tied to the decomposed request.",
                files=inspect_files,
            )
        ]
        if any(atom.relation in {"FIXES", "MODIFIES", "IMPLEMENTS", "CONFIGURES"} for atom in atoms):
            steps.append(
                CodePlanStep(
                    title="Patch implementation",
                    detail="Edit the implementation files first, then adjust nearby callers or config references.",
                    files=implementation_files,
                )
            )
        if any(atom.relation == "TESTS" for atom in atoms) or verification:
            steps.append(
                CodePlanStep(
                    title="Run targeted verification",
                    detail="Run the smallest validation command that covers the changed behavior.",
                    files=test_files,
                    verification=verification,
                )
            )
        return steps

    @staticmethod
    def _merge_hits(
        structured_hits: list[CodeFileHit],
        lexical_hits: list[CodeFileHit],
        related_tests: list[CodeFileHit],
        preferred_prefixes: list[str],
        query_type: str = 'task',
    ) -> list[CodeFileHit]:
        merged: dict[str, CodeFileHit] = {}

        # ARCHITECTURAL FIX: Boost scores based on rank_priority from atoms
        # structured_hits come from atom search and may have rank_priority in reasons
        for source_name, hits, multiplier in (
            ("structured", structured_hits, 1.0),
            ("lexical", lexical_hits, 0.65),
            ("related-test", related_tests, 0.35),
        ):
            for hit_idx, hit in enumerate(hits):
                score = hit.score * multiplier

                # ARCHITECTURAL FIX: Apply rank boosting for position in structured results
                # Earlier positions in structured search get higher boost (atom ranking matters)
                if source_name == "structured" and hit_idx < 5:
                    rank_boost = 1.5 - (hit_idx * 0.2)  # 1.5, 1.3, 1.1, 0.9, 0.7
                    score *= rank_boost

                # PHASE 1 FIX: Penalize test files (they often have high keyword density but are not the answer)
                path_lower = hit.path.lower()
                if '/test' in path_lower or path_lower.startswith('test') or '/tests/' in path_lower or 'test_' in path_lower:
                    score *= 0.25  # Cut test file scores heavily (was 0.4, now 0.25)
                # Boost implementation files
                elif any(impl in hit.path for impl in ['/src/', '/lib/', '/sdi/', '/training/scripts/']):
                    score *= 1.3  # Prefer actual implementation

                if any(hit.path.startswith(prefix) for prefix in preferred_prefixes):
                    score += 0.8
                reasons = list(hit.reasons) + [f"source:{source_name}"]
                if hit.path in merged:
                    existing = merged[hit.path]
                    merged[hit.path] = CodeFileHit(
                        path=hit.path,
                        score=existing.score + score,
                        reasons=sorted(set(existing.reasons + reasons)),
                        symbols=sorted(set(existing.symbols + hit.symbols)),
                    )
                else:
                    merged[hit.path] = CodeFileHit(
                        path=hit.path,
                        score=score,
                        reasons=sorted(set(reasons)),
                        symbols=list(hit.symbols),
                    )
        return sorted(merged.values(), key=lambda item: (-item.score, item.path))[:8]

    @staticmethod
    def _collect_symbols(atoms: list[CodeAtom], hits: list[CodeFileHit]) -> list[str]:
        symbols: list[str] = []
        for atom in atoms:
            for value in [atom.entity, atom.target]:
                if value and value.isidentifier() and value not in symbols:
                    symbols.append(value)
        for hit in hits:
            for symbol in hit.symbols:
                if symbol not in symbols:
                    symbols.append(symbol)
        return symbols[:12]

    @staticmethod
    def _implementation_files_from_atoms(
        atoms: list[CodeAtom],
        file_hits: list[CodeFileHit],
        preferred_prefixes: list[str],
    ) -> list[str]:
        """ARCHITECTURAL FIX: Extract edit files using atom target_files and edit_intent."""
        # First, collect explicit targets from atoms with high confidence
        explicit_targets: list[str] = []
        for atom in atoms:
            if atom.relation in {"FIXES", "MODIFIES", "IMPLEMENTS", "CONFIGURES"}:
                # Check for target_files in modifiers (from training)
                target_files = atom.modifiers.get("target_files", [])
                if isinstance(target_files, list):
                    for file_path in target_files:
                        if file_path and "test" not in file_path.lower() and file_path not in explicit_targets:
                            explicit_targets.append(file_path)
                # Also add direct target if it's a file path
                if atom.target and "/" in str(atom.target) and "test" not in atom.target.lower():
                    if atom.target not in explicit_targets:
                        explicit_targets.append(atom.target)

        # Fallback to heuristic for backward compatibility
        hit_files = [hit.path for hit in file_hits if "test" not in hit.path.lower() and not hit.path.lower().endswith(".md")]
        if not hit_files:
            hit_files = [hit.path for hit in file_hits if "test" not in hit.path.lower()]

        # Merge explicit targets (prioritized) with hit files
        files = explicit_targets[:3]  # Top 3 from atoms
        for file_path in hit_files:
            if file_path not in files:
                files.append(file_path)

        if preferred_prefixes:
            preferred = [path for path in files if any(path.startswith(prefix) for prefix in preferred_prefixes)]
            remaining = [path for path in files if path not in preferred]
            files = preferred + remaining
        return files[:5]

    @staticmethod
    def _implementation_files(file_hits: list[CodeFileHit], preferred_prefixes: list[str]) -> list[str]:
        """Legacy method kept for backward compatibility."""
        files = [hit.path for hit in file_hits if "test" not in hit.path.lower() and not hit.path.lower().endswith(".md")]
        if not files:
            files = [hit.path for hit in file_hits if "test" not in hit.path.lower()]
        if preferred_prefixes:
            preferred = [path for path in files if any(path.startswith(prefix) for prefix in preferred_prefixes)]
            remaining = [path for path in files if path not in preferred]
            files = preferred + remaining
        return files[:5]

    @staticmethod
    def _test_files(file_hits: list[CodeFileHit], related_tests: list[CodeFileHit]) -> list[str]:
        files: list[str] = []
        for hit in [*file_hits, *related_tests]:
            if "test" not in hit.path.lower():
                continue
            if hit.path not in files:
                files.append(hit.path)
        return files[:5]

    @staticmethod
    def _infer_verification_from_atoms(atoms: list[CodeAtom], test_files: list[str], file_hits: list[CodeFileHit]) -> list[str]:
        """ARCHITECTURAL FIX: Extract verification commands from atom modifiers."""
        commands: list[str] = []

        # First, collect explicit verification_commands from atoms (from training)
        for atom in atoms:
            if atom.relation == "TESTS":
                verification_commands = atom.modifiers.get("verification_commands", [])
                if isinstance(verification_commands, list):
                    for cmd in verification_commands:
                        if cmd and cmd not in commands:
                            commands.append(cmd)

        # Fallback to heuristic inference for backward compatibility
        for file_path in test_files:
            command = CodingAgent._python_test_command(file_path)
            if command and command not in commands:
                commands.append(command)

        hit_paths = [hit.path.lower() for hit in file_hits]
        if not commands and any(path.endswith(".py") for path in hit_paths):
            commands.append("python -m unittest")
        if any(path.endswith((".ts", ".tsx", ".js", ".jsx")) for path in hit_paths):
            if "npm run build" not in commands:
                commands.append("npm run build")
        if any(atom.relation == "TESTS" for atom in atoms) and not test_files and not commands:
            commands.append("run targeted tests for changed files")

        return commands

    @staticmethod
    def _infer_verification(atoms: list[CodeAtom], test_files: list[str], file_hits: list[CodeFileHit]) -> list[str]:
        """Legacy method kept for backward compatibility."""
        commands: list[str] = []
        for file_path in test_files:
            command = CodingAgent._python_test_command(file_path)
            if command:
                commands.append(command)
        hit_paths = [hit.path.lower() for hit in file_hits]
        if not commands and any(path.endswith(".py") for path in hit_paths):
            commands.append("python -m unittest")
        if any(path.endswith((".ts", ".tsx", ".js", ".jsx")) for path in hit_paths):
            commands.append("npm run build")
        if any(atom.relation == "TESTS" for atom in atoms) and not test_files:
            commands.append("run targeted tests for changed files")
        deduped: list[str] = []
        for command in commands:
            if command not in deduped:
                deduped.append(command)
        return deduped

    @staticmethod
    def _python_test_command(file_path: str) -> str | None:
        lowered = file_path.lower()
        if not lowered.endswith(".py") or "test" not in lowered:
            return None
        module = file_path[:-3].replace("\\", "/").replace("/", ".")
        return f"python -m unittest {module}"

    @staticmethod
    def _preferred_prefixes(lexical_terms: list[str]) -> list[str]:
        prefixes: list[str] = []
        for term in lexical_terms:
            for prefix in PREFIX_HINTS.get(term.lower(), []):
                if prefix not in prefixes:
                    prefixes.append(prefix)
        return prefixes
