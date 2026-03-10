# BDW-RLM: Structural Relevance & Learning Memory for Code Context

A context engine that reduces token usage for AI coding assistants by providing **structurally relevant** code context (imports, call graphs, type hierarchies) instead of brute-force file dumps or semantic vector search.

## Design Principles

1. **Structural over semantic** — Relevance from imports, call graphs, and file dependencies, not embedding similarity.
2. **Minimal viable context** — AST slices (specific functions/classes) instead of full files.
3. **Learning feedback loop** — Track what the model actually uses and adjust relevance over time.
4. **Persistence** — SQLite under `.context-engine/relevance.db` for cross-session learning.

## Architecture

```
Coding Agent  ←→  Context Engine (CC-RLM)  ←→  Local LLM (optional)
                            │
                            ▼
                     SQLite (relevance DB)
```

## Components

| Component | Role |
|-----------|------|
| **CodeStructureAnalyzer** | Import graph, call graph, symbol index (Python via `ast`) |
| **RelevanceScorer** | Scores files by structure, git recency, co-change, symbol mentions, centrality, and learned multiplier |
| **ContextPackBuilder** | Packs scored items under a token budget with AST slices |
| **ResponseParser** | Detects which provided context was used in the model response |
| **GitContextProvider** | Recent changes, co-change graph, diffs, blame |
| **ClaudeCodeContextHook** | Single entry point: `get_context_for_query()` and `process_response()` |

## Install

```bash
cd bdw-rlm
pip install -e .
# or: pip install tiktoken fastapi "uvicorn[standard]"
```

## Usage

### Python API

```python
from context_engine import ClaudeCodeContextHook

hook = ClaudeCodeContextHook(repo_path="/path/to/repo", max_tokens=8000)
context_str = hook.get_context_for_query("Where is the main entry point?")
# ... send context_str to model ...
hook.process_response(model_response_text)
```

### CLI

```bash
# Print optimized context for a query (default: current dir)
python cli.py "refactor the auth module"

# Custom repo and token budget
python cli.py "fix the bug in login" --repo ../other-repo --max-tokens 4000

# Run HTTP server
python cli.py --serve --port 8765
```

### HTTP API

```bash
uvicorn server:app --reload --port 8765
```

- **POST /context** — Body: `{"query": "...", "repo_path": "."}` → `{ "context": "...", "token_count": N, "files_provided": [...] }`
- **POST /feedback** — Body: `{"response_text": "...", "repo_path": "."}` → record usage for learning
- **GET /health** — Health check

## Data

- **Relevance DB**: `.context-engine/relevance.db` in the repo root.
- **Tables**: `file_relevance`, `query_file_associations`, `symbol_usage`, `context_sessions`.

## Performance Targets

- **Token reduction**: 70–85% vs naive full-file inclusion.
- **Recall**: >85% of relevant files included.
- **Latency**: <200 ms for context pack generation (after index build).
- **Index build**: <10 s for repos under ~10k files.

## Testing

Run all tests (no extra deps beyond the project):

```bash
python tests/run.py
```

With coverage (requires `pip install coverage`):

```bash
pip install coverage
python tests/run.py
```

Coverage is reported for `src/context_engine/`. Optional dev deps: `pip install -e ".[dev]"` for pytest and coverage.

## Implementation Status

- [x] Phase 1: Core (AST analyzer, import/call/symbol index, SQLite schema)
- [x] Phase 2: Relevance scoring (structural, git, historical)
- [x] Phase 3: Context pack builder (token budget, AST slices)
- [x] Phase 4: Response parser and feedback loop
- [x] Phase 5: Hook, FastAPI server, CLI
- [ ] Tree-sitter for TypeScript/JavaScript/Go/Rust (currently Python only)
- [ ] Incremental index updates on file change

## License

MIT
