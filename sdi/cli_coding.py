"""
Interactive CLI for the SDI Coding Agent.
Provides a beautiful terminal-based workflow for code navigation and fixes.
"""
from __future__ import annotations

import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .coding_agent import CodingAgent
from .coding_models import CodeTaskPlan
from .model_coding_decomposer import ModelBackedCodeDecomposer


# Terminal colors and formatting
class Style:
    """ANSI escape codes for terminal styling."""
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"

    # Colors
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN = "\033[36m"
    WHITE = "\033[37m"
    GRAY = "\033[90m"

    # Bright colors
    BRIGHT_GREEN = "\033[92m"
    BRIGHT_YELLOW = "\033[93m"
    BRIGHT_BLUE = "\033[94m"
    BRIGHT_CYAN = "\033[96m"


def print_header(text: str) -> None:
    """Print a section header."""
    print(f"\n{Style.BOLD}{Style.CYAN}{text}{Style.RESET}")


def print_status(symbol: str, color: str, text: str) -> None:
    """Print a status line with colored symbol."""
    print(f"  {color}{symbol}{Style.RESET} {text}")


def print_success(text: str) -> None:
    """Print a success message."""
    print_status("✓", Style.GREEN, text)


def print_error(text: str) -> None:
    """Print an error message."""
    print_status("✗", Style.RED, text)


def print_arrow(text: str) -> None:
    """Print an arrow line (for plan steps)."""
    print_status("→", Style.BLUE, text)


def print_dim(text: str) -> None:
    """Print dimmed text."""
    print(f"{Style.DIM}{text}{Style.RESET}")


def format_atoms(plan: CodeTaskPlan) -> list[str]:
    """Format atoms into readable plan lines."""
    lines = []

    # Group atoms by action type
    fixes = [a for a in plan.atoms if a.relation in ("FIXES", "MODIFIES")]
    updates = [a for a in plan.atoms if a.relation in ("IMPLEMENTS", "TESTS")]

    for atom in fixes[:5]:  # Limit to top 5
        target = atom.target if atom.target else f"in {atom.entity}"
        lines.append(f"Fix    {atom.entity:20s} {target}")

    for atom in updates[:5]:
        target = atom.target if atom.target else f"implement {atom.relation.lower()}"
        lines.append(f"Update {atom.entity:20s} {target}")

    return lines if lines else ["No specific changes identified"]


def format_file_hits(plan: CodeTaskPlan, limit: int = 5) -> list[str]:
    """Format file hits into readable lines."""
    lines = []
    for hit in plan.file_hits[:limit]:
        score_str = f"(score: {hit.score:.1f})"
        symbols = f" [{', '.join(hit.symbols[:3])}]" if hit.symbols else ""
        lines.append(f"{hit.path:40s} {Style.DIM}{score_str}{symbols}{Style.RESET}")
    return lines


def prompt_proceed() -> str:
    """Prompt user to proceed, edit, or cancel."""
    print(f"\n{Style.BOLD}Proceed?{Style.RESET} {Style.DIM}[Y/n/edit]{Style.RESET} ", end="", flush=True)
    response = input().strip().lower()
    return response if response else "y"


def prompt_edit() -> str:
    """Prompt user to provide additional context."""
    print(f"{Style.CYAN}>{Style.RESET} ", end="", flush=True)
    return input().strip()


def prompt_retry() -> str:
    """Prompt user to retry after failure."""
    print(f"\n{Style.BOLD}Retry with more context?{Style.RESET} {Style.DIM}[Y/n]{Style.RESET} ", end="", flush=True)
    response = input().strip().lower()
    return response if response else "y"


@dataclass
class CLISession:
    """Manages a CLI coding session."""
    workspace_root: Path
    use_model: bool
    agent: CodingAgent | None = None
    current_plan: CodeTaskPlan | None = None
    start_time: float = 0.0

    def __post_init__(self):
        """Initialize the agent."""
        decomposer = None
        if self.use_model:
            model_path = self.workspace_root / "artifacts" / "coding-decomposer-qwen-swe200-v2"
            if model_path.exists():
                try:
                    decomposer = ModelBackedCodeDecomposer(
                        model_path=model_path,
                        base_model_name="C:/models/Qwen2.5-0.5B",
                        max_new_tokens=384,
                        temperature=0.0,
                        fallback_to_rules=True,
                    )
                except Exception:
                    print_error("Failed to load model, falling back to rule-based")

        self.agent = CodingAgent(
            workspace_root=str(self.workspace_root),
            decomposer=decomposer,
        )

    def run(self, request: str) -> None:
        """Run the interactive CLI flow."""
        self.start_time = time.time()

        # Step 1: Show interpreting message
        print(f"\n{Style.BOLD}Interpreting request...{Style.RESET}\n")

        # Step 2: Generate initial plan
        original_request = request
        while True:
            plan = self.agent.plan_request(request)
            self.current_plan = plan

            # Step 3: Show plan
            self._display_plan(plan)

            # Step 4: Prompt user
            response = prompt_proceed()

            if response == "n":
                print(f"\n{Style.YELLOW}Cancelled.{Style.RESET}")
                return

            elif response == "edit":
                # Step 5: Get user correction
                additional_context = prompt_edit()
                if additional_context:
                    request = f"{original_request}\n{additional_context}"
                    print(f"\n{Style.BOLD}Re-interpreting...{Style.RESET}\n")
                    continue
                else:
                    continue

            else:  # y or default
                # Step 6: Execute (simulated for now)
                self._execute_plan(plan)
                return

    def _display_plan(self, plan: CodeTaskPlan) -> None:
        """Display the plan in a readable format."""
        # Show atoms as action items
        atom_lines = format_atoms(plan)
        for line in atom_lines:
            print_arrow(line)

        # Show top files (dimmed)
        if plan.file_hits:
            print(f"\n{Style.DIM}Files to modify:{Style.RESET}")
            for line in format_file_hits(plan, limit=3):
                print(f"    {line}")

    def _execute_plan(self, plan: CodeTaskPlan) -> None:
        """Execute the plan (simulated for now)."""
        print(f"\n{Style.BOLD}Running...{Style.RESET}\n")

        # Simulate execution
        time.sleep(0.5)

        # Show results
        file_count = min(len(plan.file_hits), 3)
        for i, hit in enumerate(plan.file_hits[:file_count]):
            time.sleep(0.2)
            if i == 0:
                print_success(f"Analyzed  {hit.path:40s}")
            else:
                print_success(f"Found     {hit.path:40s}")

        # Show summary
        elapsed = time.time() - self.start_time
        print(f"\n{Style.GREEN}✓{Style.RESET} {file_count} files analyzed")

        # Show performance metrics
        atom_count = len(plan.atoms)
        print_dim(f"  Atoms: {atom_count} · Files: {len(plan.file_hits)} · Latency: {elapsed:.1f}s")


def run_interactive_fix(
    request: str,
    workspace_root: str = ".",
    use_model: bool = False,
) -> None:
    """
    Run an interactive coding fix session.

    Args:
        request: The coding task description
        workspace_root: Path to workspace root
        use_model: Whether to use the ML model (vs rule-based)
    """
    workspace = Path(workspace_root).resolve()

    # Show banner
    print(f"\n{Style.BOLD}{Style.BRIGHT_CYAN}SDI Coding Agent{Style.RESET}")
    mode = "Model V2" if use_model else "Rule-based"
    print_dim(f"Mode: {mode} · Workspace: {workspace}")

    # Create session and run
    session = CLISession(
        workspace_root=workspace,
        use_model=use_model,
    )

    try:
        session.run(request)
    except KeyboardInterrupt:
        print(f"\n\n{Style.YELLOW}Interrupted.{Style.RESET}")
        sys.exit(1)
    except Exception as e:
        print(f"\n{Style.RED}Error: {e}{Style.RESET}")
        sys.exit(1)


# Example usage for testing
if __name__ == "__main__":
    run_interactive_fix(
        request="Add retry logic to API client",
        workspace_root=".",
        use_model=False,
    )
