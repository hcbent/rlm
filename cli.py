#!/usr/bin/env python3
"""
CLI for testing and debugging the context engine.
"""

import argparse
import sys
from pathlib import Path

# Run from repo root
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from context_engine.hook import ClaudeCodeContextHook


def main():
    p = argparse.ArgumentParser(description="Context engine CLI")
    p.add_argument("query", nargs="?", default="Where is the main entry point?")
    p.add_argument("--repo", "-r", default=".", help="Repo path")
    p.add_argument("--max-tokens", "-n", type=int, default=8000)
    p.add_argument("--no-tree", action="store_true", help="Skip file tree in output")
    p.add_argument("--serve", action="store_true", help="Run FastAPI server")
    p.add_argument("--port", type=int, default=8765)
    args = p.parse_args()

    if args.serve:
        import uvicorn
        uvicorn.run("server:app", host="0.0.0.0", port=args.port, reload=False)
        return

    hook = ClaudeCodeContextHook(repo_path=args.repo, max_tokens=args.max_tokens)
    print("Building index...", file=sys.stderr)
    hook.ensure_index()
    print("Getting context...", file=sys.stderr)
    context = hook.get_context_for_query(args.query)
    pack = hook._last_pack
    print(f"Token count: {pack.token_count}", file=sys.stderr)
    print(f"Files: {pack.provided_file_paths()}", file=sys.stderr)
    print("---")
    print(context)


if __name__ == "__main__":
    main()
