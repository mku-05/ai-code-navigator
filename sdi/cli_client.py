"""
CLI client that uses the server API instead of loading model directly.
Much faster for repeated use.
"""
import json
import sys
import urllib.request
from pathlib import Path


class Style:
    """ANSI escape codes for terminal styling."""
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    CYAN = "\033[36m"
    GRAY = "\033[90m"


def print_header(text: str) -> None:
    print(f"\n{Style.BOLD}{Style.CYAN}{text}{Style.RESET}")


def print_status(symbol: str, color: str, text: str) -> None:
    print(f"  {color}{symbol}{Style.RESET} {text}")


def print_success(text: str) -> None:
    print_status("✓", Style.GREEN, text)


def print_error(text: str) -> None:
    print_status("✗", Style.RED, text)


def print_arrow(text: str) -> None:
    print_status("→", Style.BLUE, text)


def print_dim(text: str) -> None:
    print(f"{Style.DIM}{text}{Style.RESET}")


def run_fast_fix(
    request: str,
    workspace_root: str = ".",
    use_model: bool = False,
    server_url: str = "http://127.0.0.1:8080",
) -> None:
    """
    Run a coding fix using the server API (model stays loaded).
    Much faster than loading model fresh each time.
    """
    # Show banner
    print(f"\n{Style.BOLD}{Style.CYAN}SDI Coding Agent (Fast Mode){Style.RESET}")
    mode = "Model V2" if use_model else "Rule-based"
    workspace = Path(workspace_root).resolve()
    print_dim(f"Mode: {mode} · Workspace: {workspace}")

    print(f"\n{Style.BOLD}Interpreting request...{Style.RESET}\n")

    # Call server API
    url = f"{server_url}/api/v1/coding-plan"
    data = {
        "request": request,
        "workspace_root": str(workspace),
        "use_model": use_model,
    }

    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(data).encode('utf-8'),
            headers={'Content-Type': 'application/json'}
        )

        with urllib.request.urlopen(req, timeout=30) as response:
            result = json.loads(response.read().decode('utf-8'))

    except urllib.error.URLError as e:
        print_error(f"Server not running at {server_url}")
        print_dim(f"  Start server: python -m sdi serve --port 8080")
        print_dim(f"  Or use direct mode: python -m sdi fix (without --fast)")
        sys.exit(1)
    except Exception as e:
        print_error(f"Request failed: {e}")
        sys.exit(1)

    # Display atoms
    for atom in result.get("atoms", [])[:5]:
        entity = atom.get("entity", "")
        relation = atom.get("relation", "")
        target = atom.get("target", "")
        print_arrow(f"{relation:8s} {entity:20s} {target}")

    # Display files
    file_hits = result.get("file_hits", [])
    if file_hits:
        print(f"\n{Style.DIM}Files to modify:{Style.RESET}")
        for hit in file_hits[:3]:
            path = hit.get("path", "")
            score = hit.get("score", 0)
            symbols = hit.get("symbols", [])
            symbols_str = f" [{', '.join(symbols[:3])}]" if symbols else ""
            print(f"    {path:40s} {Style.DIM}(score: {score:.1f}){symbols_str}{Style.RESET}")

    # Prompt user
    print(f"\n{Style.BOLD}Proceed?{Style.RESET} {Style.DIM}[Y/n/edit]{Style.RESET} ", end="", flush=True)
    response_input = input().strip().lower()

    if response_input == "n":
        print(f"\n{Style.YELLOW}Cancelled.{Style.RESET}")
        return

    elif response_input == "edit":
        print(f"{Style.CYAN}>{Style.RESET} ", end="", flush=True)
        additional = input().strip()
        if additional:
            # Re-run with additional context
            run_fast_fix(
                request=f"{request}\n{additional}",
                workspace_root=workspace_root,
                use_model=use_model,
                server_url=server_url,
            )
            return

    # Execute (simulated)
    print(f"\n{Style.BOLD}Running...{Style.RESET}\n")

    for i, hit in enumerate(file_hits[:3]):
        if i == 0:
            print_success(f"Analyzed  {hit['path']:40s}")
        else:
            print_success(f"Found     {hit['path']:40s}")

    # Summary
    atom_count = len(result.get("atoms", []))
    file_count = len(file_hits)
    print(f"\n{Style.GREEN}✓{Style.RESET} {min(file_count, 3)} files analyzed")
    print_dim(f"  Atoms: {atom_count} · Files: {file_count}")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("request")
    parser.add_argument("--workspace-root", default=".")
    parser.add_argument("--use-model", action="store_true")
    parser.add_argument("--server-url", default="http://127.0.0.1:8080")
    args = parser.parse_args()

    run_fast_fix(
        request=args.request,
        workspace_root=args.workspace_root,
        use_model=args.use_model,
        server_url=args.server_url,
    )
