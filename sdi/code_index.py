from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path

from .coding_models import CodeAtom, CodeFileHit

INDEXABLE_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".jsx", ".java", ".json", ".yaml", ".yml", ".md", ".sql", ".sh"}
IGNORED_PARTS = {".git", ".idea", "__pycache__", "node_modules", "dist", "artifacts", "raw", ".venv", "venv"}


@dataclass(slots=True)
class IndexedFile:
    path: Path
    text: str
    symbols: list[str]
    symbol_lines: dict[str, int] = field(default_factory=dict)  # PHASE 1 FIX 4: Symbol line numbers


class CodeWorkspaceIndex:
    def __init__(self, workspace_root: str | Path) -> None:
        self.workspace_root = Path(workspace_root).resolve()
        self._files = self._scan()

    def search(self, atoms: list[CodeAtom], *, limit: int = 8) -> list[CodeFileHit]:
        terms: list[str] = []
        relation_boosts: dict[str, float] = {}
        for atom in atoms:
            for term in [atom.entity, atom.target]:
                if not term:
                    continue
                terms.append(term)
                if atom.relation in {"TESTS", "CONFIGURES"}:
                    relation_boosts.setdefault(term.lower(), 0.2)
            support_terms = atom.modifiers.get("support_terms", [])
            if isinstance(support_terms, list):
                terms.extend(str(term) for term in support_terms if term)
        return self.search_terms(terms, limit=limit, relation_boosts=relation_boosts)

    def search_terms(
        self,
        terms: list[str],
        *,
        limit: int = 8,
        relation_boosts: dict[str, float] | None = None,
    ) -> list[CodeFileHit]:
        scored: dict[str, CodeFileHit] = {}
        relation_boosts = relation_boosts or {}
        normalized_terms = self._expand_terms([term for term in terms if term])
        for indexed in self._files:
            score = 0.0
            reasons: list[str] = []
            matched_symbols: list[str] = []  # PHASE 1 FIX 4: Track which symbols matched
            lowered_text = indexed.text.lower()
            lowered_path = indexed.path.as_posix().lower()
            path_tokens = self._path_tokens(indexed.path)
            for term in normalized_terms:
                lowered_term = term.lower()
                rel_weight = relation_boosts.get(lowered_term, 0.0)
                if lowered_term in path_tokens:
                    score += 2.4 + rel_weight
                    reasons.append(f"path-token:{term}")
                elif lowered_term in lowered_path:
                    score += 1.8 + rel_weight
                    reasons.append(f"path:{term}")
                # PHASE 1 FIX 4: Enhanced symbol matching with line number awareness
                for symbol in indexed.symbols:
                    if symbol.lower() == lowered_term or lowered_term in symbol.lower():
                        score += 3.5  # Boosted from 2.7 for exact symbol matches
                        reasons.append(f"symbol:{term}")
                        if symbol not in matched_symbols:
                            matched_symbols.append(symbol)
                        break
                else:
                    # Only check text if no symbol match
                    if lowered_term in lowered_text:
                        score += 0.25 if indexed.path.suffix.lower() == ".md" else 1.0
                        reasons.append(f"text:{term}")
            score += self._path_type_weight(indexed.path)
            if score <= 0:
                continue
            key = indexed.path.as_posix()
            if key in scored:
                score += scored[key].score
                reasons.extend(scored[key].reasons)
                matched_symbols.extend(scored[key].symbols)
            # PHASE 1 FIX 4: Include matched symbols with preference
            result_symbols = matched_symbols[:5] + [s for s in indexed.symbols if s not in matched_symbols]
            scored[key] = CodeFileHit(
                path=key,
                score=score,
                reasons=sorted(set(reasons)),
                symbols=result_symbols[:8],
            )
        hits = sorted(scored.values(), key=lambda item: (-item.score, item.path))
        return hits[:limit]

    def search_symbol(self, symbol: str) -> list[CodeFileHit]:
        atom = CodeAtom(entity=symbol, relation="INVESTIGATES")
        return self.search([atom], limit=10)

    def find_related_tests(
        self,
        *,
        file_paths: list[str] | None = None,
        symbols: list[str] | None = None,
        limit: int = 5,
    ) -> list[CodeFileHit]:
        file_paths = file_paths or []
        symbols = symbols or []
        terms: list[str] = ["tests", "test"]
        for file_path in file_paths:
            path = Path(file_path.replace("\\", "/"))
            stem = path.stem
            if stem:
                terms.extend([stem, f"test_{stem}", stem.replace("__", "")])
            terms.extend(part for part in path.parts if part not in {"."})
        for symbol in symbols:
            terms.extend([symbol, symbol.lower()])

        hits = self.search_terms(terms, limit=max(limit * 3, 10))
        filtered = [hit for hit in hits if "test" in hit.path.lower()]
        return filtered[:limit]

    def _scan(self) -> list[IndexedFile]:
        indexed_files: list[IndexedFile] = []
        for path in self.workspace_root.rglob("*"):
            if not path.is_file():
                continue
            if path.suffix.lower() not in INDEXABLE_SUFFIXES:
                continue
            if any(part in IGNORED_PARTS for part in path.parts):
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            symbols, symbol_lines = self._extract_symbols(text, path.suffix.lower())
            indexed_files.append(
                IndexedFile(
                    path=path.relative_to(self.workspace_root),
                    text=text,
                    symbols=symbols,
                    symbol_lines=symbol_lines,
                )
            )
        return indexed_files

    @staticmethod
    def _extract_symbols(text: str, suffix: str) -> tuple[list[str], dict[str, int]]:
        """
        PHASE 1 FIX 4: Enhanced symbol extraction with AST parsing for Python.

        Returns:
            (symbols, symbol_lines) where symbol_lines maps symbol name to line number
        """
        # Use AST parsing for Python files (more accurate)
        if suffix == ".py":
            return CodeWorkspaceIndex._extract_python_symbols_ast(text)

        # Fallback to regex for other languages
        patterns = {
            ".ts": r"\b(?:function|class|interface|type|const)\s+([A-Za-z_][A-Za-z0-9_]*)",
            ".tsx": r"\b(?:function|class|interface|type|const)\s+([A-Za-z_][A-Za-z0-9_]*)",
            ".js": r"\b(?:function|class|const)\s+([A-Za-z_][A-Za-z0-9_]*)",
            ".jsx": r"\b(?:function|class|const)\s+([A-Za-z_][A-Za-z0-9_]*)",
            ".java": r"\b(?:class|interface|enum|record)\s+([A-Za-z_][A-Za-z0-9_]*)",
        }
        pattern = patterns.get(suffix)
        if not pattern:
            return [], {}

        symbols = sorted(set(re.findall(pattern, text, flags=re.MULTILINE)))
        # For non-Python, we don't have line numbers easily available via regex
        return symbols, {}

    @staticmethod
    def _extract_python_symbols_ast(text: str) -> tuple[list[str], dict[str, int]]:
        """
        PHASE 1 FIX 4: Extract Python symbols using AST parsing.

        Extracts:
        - Class definitions (e.g., class Trainer)
        - Function definitions (e.g., def train)
        - Method definitions (e.g., def train inside a class)
        - Import names (e.g., from transformers import Trainer)

        Returns:
            (symbols, symbol_lines) where symbol_lines maps "ClassName.method" or "function" to line number
        """
        symbols: list[str] = []
        symbol_lines: dict[str, int] = {}

        try:
            tree = ast.parse(text)
        except SyntaxError:
            # If AST parsing fails, fallback to regex
            pattern = r"^\s*(?:def|class)\s+([A-Za-z_][A-Za-z0-9_]*)"
            found = sorted(set(re.findall(pattern, text, flags=re.MULTILINE)))
            return found, {}

        for node in ast.walk(tree):
            # PHASE 1 FIX 4: Extract import names (crucial for matching "Trainer", etc.)
            if isinstance(node, ast.Import):
                for alias in node.names:
                    name = alias.asname or alias.name
                    # Extract the last component for module imports (e.g., "torch" from "torch")
                    symbols.append(name.split('.')[-1])
                    symbol_lines[name.split('.')[-1]] = node.lineno

            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    if alias.name == '*':
                        continue
                    name = alias.asname or alias.name
                    symbols.append(name)
                    symbol_lines[name] = node.lineno

            elif isinstance(node, ast.ClassDef):
                # Extract class name
                class_name = node.name
                symbols.append(class_name)
                symbol_lines[class_name] = node.lineno

                # Extract methods within the class
                for item in node.body:
                    if isinstance(item, ast.FunctionDef):
                        method_name = item.name
                        # Store both standalone method name and qualified name
                        symbols.append(method_name)
                        qualified_name = f"{class_name}.{method_name}"
                        symbols.append(qualified_name)
                        symbol_lines[method_name] = item.lineno
                        symbol_lines[qualified_name] = item.lineno

            elif isinstance(node, ast.FunctionDef):
                # Only extract top-level functions (not already handled as methods)
                # Check if parent is Module (top-level)
                func_name = node.name
                if func_name not in symbols:  # Avoid duplicates from class methods
                    symbols.append(func_name)
                    symbol_lines[func_name] = node.lineno

        # Remove duplicates while preserving order
        seen = set()
        unique_symbols = []
        for sym in symbols:
            if sym not in seen:
                seen.add(sym)
                unique_symbols.append(sym)

        return sorted(unique_symbols), symbol_lines

    @staticmethod
    def _path_tokens(path: Path) -> set[str]:
        tokens: set[str] = set()
        for part in path.parts:
            for token in re.split(r"[^A-Za-z0-9_]+", part.lower()):
                if token:
                    tokens.add(token)
        return tokens

    @staticmethod
    def _expand_terms(terms: list[str]) -> list[str]:
        expanded: list[str] = []
        seen: set[str] = set()
        for term in terms:
            candidates = [term]
            candidates.extend(token for token in re.split(r"[^A-Za-z0-9_]+", term) if len(token) >= 3)
            for candidate in candidates:
                lowered = candidate.lower()
                if lowered in seen:
                    continue
                seen.add(lowered)
                expanded.append(candidate)
        return expanded

    @staticmethod
    def _path_type_weight(path: Path) -> float:
        suffix = path.suffix.lower()
        lowered = path.as_posix().lower()
        if "test" in lowered:
            return 0.1
        if suffix in {".py", ".ts", ".tsx", ".js", ".jsx", ".java"}:
            return 0.2
        if suffix == ".md":
            return -0.6
        return 0.0
