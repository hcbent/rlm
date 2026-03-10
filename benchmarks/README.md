# RLM vs baseline benchmark

Compare Claude’s behavior **with** the RLM (context engine) vs **without** (naive full-repo dump) on the same queries.

## What it measures

- **Token usage**: Context size (prompt tokens) for RLM (capped, structured) vs baseline (full repo concatenation).
- **Optional**: Latency and input/output tokens when calling Claude via API (`--api anthropic`).

## Quick start

From the repo root:

```bash
# Token-only comparison (no API calls)
python benchmarks/run_benchmark.py

# Write prompt files for manual comparison in Cursor/Claude
python benchmarks/run_benchmark.py --write-prompts

# Call Claude API for both modes (requires ANTHROPIC_API_KEY)
python benchmarks/run_benchmark.py --api anthropic
```

## Running Claude with vs without RLM (manual)

Use the same question twice: once with RLM context, once with baseline context. Then compare answers and token usage.

### 1. With RLM

- Run the context engine with the scenario query and use its output as the **only** code context:
  ```bash
  python cli.py "Where is the main entry point of this project, and what does it do?" --repo .
  ```
- Copy the **entire** printed block (file tree + import hints + code) into your chat or into Cursor’s context.
- Ask the **same** question in the chat: e.g. “Where is the main entry point of this project, and what does it do?”
- Note how many tokens were used (if visible) and whether the answer was accurate.

### 2. Without RLM (baseline)

- Generate prompt files (one per scenario):
  ```bash
  python benchmarks/run_benchmark.py --write-prompts
  ```
- For the same scenario, open `benchmarks/out/<scenario_id>/without_rlm.txt` (e.g. `benchmarks/out/main_entry/without_rlm.txt`).
- Paste that **entire** file as the code context in a **new** chat (or new composer).
- Ask the **same** question again.
- Compare: answer quality, relevance, and token count vs the RLM run.

### 3. Compare

- **Tokens**: RLM context should be much smaller than baseline (benchmark reports ~60%+ reduction for this repo).
- **Quality**: With RLM, the model sees only structurally relevant code; with baseline, it sees the whole repo (or a truncation). You can compare correctness and whether the model found the right symbols/files.

## Scenarios

Edit `benchmarks/scenarios.json` to add or change queries. Each scenario can include optional `expected_files` for future recall checks.
