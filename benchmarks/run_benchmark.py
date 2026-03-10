#!/usr/bin/env python3
"""
Benchmark: compare context size and optional API performance with vs without RLM.

Usage:
  python benchmarks/run_benchmark.py                    # token comparison only
  python benchmarks/run_benchmark.py --write-prompts  # also write prompt files for manual runs
  python benchmarks/run_benchmark.py --api anthropic   # call Claude API (needs ANTHROPIC_API_KEY)
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

# Repo root and src on path
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from context_engine.hook import ClaudeCodeContextHook
from context_engine.analyzer import CodeStructureAnalyzer


def count_tokens(text: str) -> int:
    """Count tokens (cl100k_base or fallback)."""
    try:
        import tiktoken
        enc = tiktoken.get_encoding("cl100k_base")
        return len(enc.encode(text))
    except Exception:
        return len(text) // 4


def build_baseline_context(repo_path: Path, max_tokens: int) -> tuple[str, int]:
    """
    Build naive "full repo dump" context: all Python files concatenated.
    Optionally truncate to max_tokens for the string we return (for API/manual use),
    but we report the full baseline token count so reduction % is meaningful.
    """
    ignore_dirs = {".venv", "venv", "env", ".git", "node_modules", "__pycache__", ".tox", "build", "dist"}
    files: list[Path] = []
    for root, dirs, names in os.walk(repo_path):
        dirs[:] = [d for d in dirs if d not in ignore_dirs]
        for name in names:
            if name.endswith(".py"):
                files.append(Path(root) / name)
    files.sort(key=lambda p: str(p))
    parts: list[str] = []
    total_tokens = 0
    for f in files:
        try:
            content = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        try:
            rel = f.relative_to(repo_path)
        except ValueError:
            rel = f.name
        block = f"### {rel}\n```\n{content}\n```\n"
        block_tokens = count_tokens(block)
        parts.append(block)
        total_tokens += block_tokens
    full_text = "\n".join(parts)
    baseline_tokens = count_tokens(full_text)
    # For prompt output, truncate to max_tokens so manual/API runs stay within budget
    if baseline_tokens > max_tokens:
        # Cut at ~max_tokens (approximate)
        approx_chars = max_tokens * 4
        full_text = full_text[:approx_chars] + "\n\n... (truncated)"
    return full_text, baseline_tokens


def load_scenarios() -> list[dict]:
    """Load scenarios from benchmarks/scenarios.json (or scenarios.yaml if present)."""
    json_path = REPO_ROOT / "benchmarks" / "scenarios.json"
    yaml_path = REPO_ROOT / "benchmarks" / "scenarios.yaml"
    if json_path.exists():
        data = json.loads(json_path.read_text())
        return data.get("scenarios", [])
    if yaml_path.exists():
        try:
            import yaml
            data = yaml.safe_load(yaml_path.read_text())
            return data.get("scenarios", [])
        except ImportError:
            pass
    return []


def run_token_benchmark(repo_path: Path, max_tokens: int = 8000) -> list[dict]:
    """Run each scenario: RLM vs baseline token counts."""
    hook = ClaudeCodeContextHook(repo_path=str(repo_path), max_tokens=max_tokens)
    scenarios = load_scenarios()
    if not scenarios:
        print("No scenarios found in benchmarks/scenarios.yaml", file=sys.stderr)
        return []

    results = []
    for s in scenarios:
        q = s.get("query", "")
        if not q:
            continue
        # With RLM
        rlm_context = hook.get_context_for_query(q)
        rlm_tokens = hook._last_pack.token_count if hasattr(hook, "_last_pack") and hook._last_pack else count_tokens(rlm_context)
        # Without RLM (baseline)
        baseline_text, baseline_tokens = build_baseline_context(repo_path, max_tokens)
        reduction = (1 - rlm_tokens / baseline_tokens) * 100 if baseline_tokens else 0
        results.append({
            "id": s.get("id", "unknown"),
            "query": q[:80] + "..." if len(q) > 80 else q,
            "rlm_tokens": rlm_tokens,
            "baseline_tokens": baseline_tokens,
            "reduction_pct": round(reduction, 1),
            "rlm_context": rlm_context,
            "baseline_context": baseline_text,
        })
    return results


def run_api_benchmark(results: list[dict], provider: str) -> None:
    """Call Claude API for each scenario in both modes; add latency and output tokens."""
    if provider == "anthropic":
        try:
            import anthropic
        except ImportError:
            print("Install anthropic: pip install anthropic", file=sys.stderr)
            return
        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            print("Set ANTHROPIC_API_KEY to run API benchmark", file=sys.stderr)
            return
        client = anthropic.Anthropic(api_key=key)
        model = "claude-3-5-sonnet-20241022"
        max_tokens_out = 1024
        for r in results:
            # With RLM
            sys.stderr.write(f"API call (RLM): {r['id']} ... ")
            t0 = time.perf_counter()
            msg = client.messages.create(
                model=model,
                max_tokens=max_tokens_out,
                messages=[{"role": "user", "content": f"Use only the following code context to answer. Be concise.\n\n# Context\n\n{r['rlm_context']}\n\n# Question\n\n{r['query']}"}],
            )
            r["rlm_latency_ms"] = round((time.perf_counter() - t0) * 1000)
            r["rlm_output_tokens"] = msg.usage.output_tokens
            r["rlm_input_tokens_api"] = msg.usage.input_tokens
            sys.stderr.write(f"{r['rlm_latency_ms']} ms\n")
            # Without RLM (baseline) - truncate if huge to avoid cost
            baseline = r["baseline_context"]
            if count_tokens(baseline) > 30000:
                baseline = baseline[: 30000 * 4]
            t0 = time.perf_counter()
            msg2 = client.messages.create(
                model=model,
                max_tokens=max_tokens_out,
                messages=[{"role": "user", "content": f"Use only the following code context to answer. Be concise.\n\n# Context\n\n{baseline}\n\n# Question\n\n{r['query']}"}],
            )
            r["baseline_latency_ms"] = round((time.perf_counter() - t0) * 1000)
            r["baseline_output_tokens"] = msg2.usage.output_tokens
            r["baseline_input_tokens_api"] = msg2.usage.input_tokens
    else:
        print("Only --api anthropic is supported", file=sys.stderr)


def write_prompt_files(results: list[dict], out_dir: Path) -> None:
    """Write with_rlm.txt and without_rlm.txt per scenario for manual Claude runs."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for r in results:
        sid = r["id"]
        scenario_dir = out_dir / sid
        scenario_dir.mkdir(parents=True, exist_ok=True)
        (scenario_dir / "with_rlm.txt").write_text(
            f"# Context (from RLM)\n\n{r['rlm_context']}\n\n# Question\n\n{r['query']}",
            encoding="utf-8",
        )
        (scenario_dir / "without_rlm.txt").write_text(
            f"# Context (baseline, no RLM)\n\n{r['baseline_context']}\n\n# Question\n\n{r['query']}",
            encoding="utf-8",
        )
        (scenario_dir / "query.txt").write_text(r["query"], encoding="utf-8")
    print(f"Wrote prompt files to {out_dir}", file=sys.stderr)


def print_report(results: list[dict], include_api: bool = False) -> None:
    """Print a simple table and summary."""
    if not results:
        return
    print("\n## RLM vs baseline (token comparison)\n")
    print("| Scenario     | RLM tokens | Baseline tokens | Reduction |")
    print("|--------------|------------|-----------------|----------|")
    for r in results:
        rid = r["id"][:12].ljust(12)
        print(f"| {rid} | {r['rlm_tokens']:>11} | {r['baseline_tokens']:>15} | {r['reduction_pct']:>6}% |")
    rlm_total = sum(r["rlm_tokens"] for r in results)
    base_total = sum(r["baseline_tokens"] for r in results)
    pct = (1 - rlm_total / base_total) * 100 if base_total else 0
    print(f"| **Total**    | **{rlm_total:>11}** | **{base_total:>15}** | **{pct:>5.1f}%** |")
    if include_api and results and "rlm_latency_ms" in results[0]:
        print("\n## API (Claude) comparison\n")
        print("| Scenario     | RLM latency | Baseline latency | RLM in tokens | Base in tokens |")
        print("|--------------|-------------|------------------|---------------|-----------------|")
        for r in results:
            rid = r["id"][:12].ljust(12)
            print(f"| {rid} | {r.get('rlm_latency_ms', 0):>10} ms | {r.get('baseline_latency_ms', 0):>15} ms | {r.get('rlm_input_tokens_api', 0):>13} | {r.get('baseline_input_tokens_api', 0):>15} |")
    print()


def main() -> int:
    ap = argparse.ArgumentParser(description="Benchmark RLM vs baseline context")
    ap.add_argument("--repo", default=str(REPO_ROOT), help="Repo path")
    ap.add_argument("--max-tokens", type=int, default=8000, help="Context token budget")
    ap.add_argument("--write-prompts", action="store_true", help="Write prompt files to benchmarks/out/ for manual runs")
    ap.add_argument("--api", choices=["anthropic"], help="Call API (anthropic) for both modes")
    ap.add_argument("--json", action="store_true", help="Output results as JSON (no prompt text)")
    args = ap.parse_args()
    repo_path = Path(args.repo).resolve()
    if not repo_path.is_dir():
        print(f"Not a directory: {repo_path}", file=sys.stderr)
        return 1

    results = run_token_benchmark(repo_path, max_tokens=args.max_tokens)
    if not results:
        return 1

    if args.api:
        run_api_benchmark(results, args.api)

    if args.write_prompts:
        out_dir = REPO_ROOT / "benchmarks" / "out"
        write_prompt_files(results, out_dir)

    if args.json:
        # Omit long context strings unless needed
        out = []
        for r in results:
            o = {k: v for k, v in r.items() if k not in ("rlm_context", "baseline_context")}
            out.append(o)
        print(json.dumps(out, indent=2))
    else:
        print_report(results, include_api=bool(args.api))

    return 0


if __name__ == "__main__":
    sys.exit(main())
