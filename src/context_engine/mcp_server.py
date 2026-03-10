"""
MCP server for the RLM context engine.

Exposes tools so Claude (Cursor, Claude Desktop, etc.) can get structurally
relevant context for any project. Add this server once in Cursor MCP settings;
then use it from any workspace by passing the project root path.

Run: python -m context_engine.mcp_server
Requires: pip install mcp (or pip install -e . from bdw-rlm).
"""

from pathlib import Path

try:
    from mcp.server.fastmcp import FastMCP
except ImportError as e:
    raise ImportError(
        "MCP server requires the mcp package. Install with: pip install mcp"
    ) from e

# Lazy import to avoid loading heavy deps until first tool use
_hooks: dict = {}


def _get_hook(repo_path: str, max_tokens: int = 8000):
    from context_engine.hook import ClaudeCodeContextHook
    key = str(Path(repo_path).resolve())
    if key not in _hooks:
        _hooks[key] = ClaudeCodeContextHook(repo_path=key, max_tokens=max_tokens)
    return _hooks[key]


mcp = FastMCP(
    "RLM Context Engine",
    json_response=True,
)


@mcp.tool()
def get_context(query: str, repo_path: str, max_tokens: int = 8000) -> str:
    """Get structurally relevant code context for a question about a codebase.

    Use this when you need to answer a question about a project's code: it returns
    a minimal, import/call-graph-aware context (file tree, import hints, and
    relevant code slices) instead of dumping the whole repo.

    Args:
        query: The user's question or task (e.g. 'Where is the main entry point?'
               or 'How does authentication work?').
        repo_path: Full path to the project root (e.g. the current workspace path).
        max_tokens: Maximum context size in tokens (default 8000).

    Returns:
        A prompt-ready string: file tree, import relationships, and relevant code.
        Use this as the code context when answering the query.
    """
    hook = _get_hook(repo_path, max_tokens=max_tokens)
    context_str = hook.get_context_for_query(query)
    pack = hook._last_pack
    token_count = pack.token_count if pack else 0
    return f"[RLM context ({token_count} tokens)]\n\n{context_str}"


@mcp.tool()
def record_feedback(response: str, repo_path: str) -> str:
    """Record which context was actually used in the model's response to improve future relevance.

    Call this after answering a question that used get_context: pass the model's
    response and the same repo_path. The engine will update relevance scores so
    next time similar queries get better context.

    Args:
        response: The model's reply (or the combined reply if multi-turn).
        repo_path: Same project root path used in get_context.

    Returns:
        A short confirmation message.
    """
    hook = _get_hook(repo_path)
    hook.process_response(response)
    return "Feedback recorded; relevance scores updated for this project."


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
