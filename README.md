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

### MCP server (use in any project)

Expose RLM as **tools** to Claude in Cursor or Claude Desktop so every session can use it for any repo. One-time setup; then the agent can call RLM from any workspace.

#### Starting the server

Cursor (and Claude Desktop) start the server automatically when you have it configured—you don’t run it by hand for normal use. The server uses **stdio**: the host spawns `python -m context_engine.mcp_server` and talks to it over stdin/stdout.

**To run the server yourself** (e.g. to confirm it starts or to inspect logs):

```bash
# From anywhere, if bdw-rlm is installed:
python -m context_engine.mcp_server

# From the repo without installing (stdio only; Cursor will do the same):
cd /path/to/bdw-rlm && python -m context_engine.mcp_server
```

It will block reading from stdin; that’s expected. Stop with Ctrl+C.

#### Managing the server

| What | How |
|------|-----|
| **Add the server** | Cursor: **Settings** (Cmd+Shift+J) → **Tools & MCP**, or add RLM to `~/.cursor/mcp.json` / `.cursor/mcp.json` with `"command": "python"`, `"args": ["-m", "context_engine.mcp_server"]`. See [docs/MCP_SETUP.md](docs/MCP_SETUP.md). |
| **Use a venv or specific Python** | Set Command to the full path to that Python, e.g. `/path/to/myvenv/bin/python -m context_engine.mcp_server`. |
| **Run from repo without install** | Command: `cd /path/to/bdw-rlm && python -m context_engine.mcp_server` (replace with your bdw-rlm path). |
| **Disable** | In Cursor MCP settings, turn the server off or remove it. |
| **Restart** | Restart Cursor (or reload the window) so the host restarts the server process. |
| **Per-project data** | Relevance DB is stored under each project’s `.context-engine/` when you pass that project’s path as `repo_path`. The server does not store global state. |

**Troubleshooting:** If tools don’t appear, confirm the command runs in a terminal without errors (`python -m context_engine.mcp_server`). Fix any missing `context_engine` or `mcp` by installing: `pip install -e .` from the bdw-rlm repo. See [docs/MCP_SETUP.md](docs/MCP_SETUP.md) for more.

#### Referencing RLM from an agent

Once the MCP server is configured, the agent sees two tools and can call them in any project.

1. **get_context(query, repo_path, max_tokens?)**  
   Call this when the user asks about code in the current project.
   - **query**: The user’s question or task (e.g. “Where is the main entry point?” or “How does auth work?”).
   - **repo_path**: **Full path to the current project/workspace root** (e.g. the open folder in Cursor). The agent must pass this explicitly; the server does not know the workspace on its own.
   - **max_tokens**: (Optional) Context size cap; default 8000.  
   Returns a single string: file tree, import hints, and relevant code. Use that as the code context when answering.

2. **record_feedback(response, repo_path)**  
   Call this after replying to a code question that used RLM context.
   - **response**: The model’s reply (or combined reply if multi-turn).
   - **repo_path**: Same project root path used in `get_context`.  
   Updates relevance so future queries for that project can get better context.

**Agent workflow:** When the user asks about code, call `get_context(user_question, workspace_root_path)`, use the returned string as the code context, then answer. After answering, call `record_feedback(your_reply, workspace_root_path)`.

To encourage the agent to use RLM, you can add a **Cursor rule** (e.g. in **Rules for AI** or `.cursor/rules/`) that says: for code questions in this workspace, use the RLM tool `get_context` with the current workspace path as `repo_path`, then answer from that context and call `record_feedback` with your response.

**Full setup** (Cursor and Claude Desktop config, troubleshooting, non-MCP option): [docs/MCP_SETUP.md](docs/MCP_SETUP.md).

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

## Benchmark: RLM vs no RLM

Compare context size and optional Claude API behavior with vs without the context engine:

```bash
python benchmarks/run_benchmark.py              # token comparison
python benchmarks/run_benchmark.py --write-prompts   # write prompt files for manual Claude runs
python benchmarks/run_benchmark.py --api anthropic   # call Claude API (set ANTHROPIC_API_KEY)
```

See [benchmarks/README.md](benchmarks/README.md) for how to run Claude manually with each context and compare results.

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
