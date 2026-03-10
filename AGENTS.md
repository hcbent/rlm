---
description: 
alwaysApply: true
---

# Agent instructions: using the context engine

When answering **code-related questions** about this repo (refactors, bugs, “where is X”, “how does Y work”), use the **context engine** so your context is structurally relevant instead of dumping whole files.

## What to do

1. **Get context first**  
   Run the context engine with the user’s query and use its output as your primary code context:
   ```bash
   python cli.py "<user's question or task>" --repo .
   ```
   Or from project root with a venv:
   ```bash
   .venv/bin/python cli.py "<user's question or task>" --repo .
   ```

2. **Use that output**  
   The command prints a prompt-ready block: file tree, import hints, and relevant code slices. Use it to answer the question or perform the edit. Prefer this over @-mentioning many files or loading the whole repo.

3. **Optional: record feedback**  
   If you have access to your own final response text, you can send it to the engine so it can learn what context was useful (e.g. via the `/feedback` API or by calling the hook’s `process_response` in code). If you can’t do that, skip this step.

## When to use it

- User asks about code structure, refactors, bugs, or “where/how” in this codebase.
- User’s request is about this repo and would benefit from import/call-graph–aware context.

## When to skip it

- Pure prose, docs, or non-code questions.
- Trivial single-file edits where the user already pointed at the file.
- The context engine isn’t installed or `cli.py` fails; then fall back to normal context.

## Server mode (optional)

If the context engine is running as a server (e.g. `python cli.py --serve`), you can get context via HTTP instead of the CLI:

```http
POST /context
{"query": "<user's question>", "repo_path": "."}
```

Use the returned `context` and `files_provided` in your answer.
