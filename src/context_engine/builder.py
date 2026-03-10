"""
Context pack builder: token-budget-aware packing with AST slices.
"""

from pathlib import Path

try:
    import tiktoken
except ImportError:
    tiktoken = None

from context_engine.analyzer import CodeStructureAnalyzer
from context_engine.models import ContextItem, ContextPack, ScoredContext


class ContextPackBuilder:
    """
    Builds minimal, targeted context packs under a token budget.
    """

    def __init__(self, max_tokens: int = 8000):
        self.max_tokens = max_tokens
        self.tokenizer = None
        if tiktoken is not None:
            try:
                self.tokenizer = tiktoken.get_encoding("cl100k_base")
            except Exception:
                pass

    def _count_tokens(self, text: str) -> int:
        if self.tokenizer is None:
            return len(text) // 4  # rough fallback
        return len(self.tokenizer.encode(text))

    def build_pack(
        self,
        query: str,
        scored_contexts: list[ScoredContext],
        analyzer: CodeStructureAnalyzer,
        include_file_tree: bool = True,
        include_import_hints: bool = True,
        git_summary: str = "",
    ) -> ContextPack:
        """
        Build a context pack that fits within token budget.

        Strategy:
        1. Sort by relevance score (caller may already sort)
        2. For each item, decide: full file vs AST slice
        3. Pack greedily until budget exhausted
        4. Include structural metadata (import hints, file tree)
        """
        budget = self.max_tokens
        # Reserve for header sections
        tree_tokens = 250 if include_file_tree else 0
        import_tokens = 150 if include_import_hints else 0
        git_tokens = 200 if git_summary else 0
        budget -= tree_tokens + import_tokens + git_tokens

        items: list[ContextItem] = []
        rel_paths_for_tree: list[str] = []
        packed_abs_paths: set[str] = set()

        for sc in scored_contexts:
            if budget <= 0:
                break
            content = self.extract_minimal_context(sc.file_path, query, analyzer, sc.symbol_name, sc.line_start, sc.line_end)
            if not content.strip():
                continue
            tokens = self._count_tokens(content)
            if tokens > budget:
                # Try smaller slice
                if sc.symbol_name:
                    content = analyzer.extract_ast_slice(sc.file_path, sc.symbol_name)
                    tokens = self._count_tokens(content)
                if tokens > budget:
                    content = content[: budget * 4][: content.rfind("\n", 0, budget * 4) + 1]
                    tokens = self._count_tokens(content)
            if tokens <= 0:
                continue
            budget -= tokens
            rel_path = _rel_path(sc.file_path, analyzer.repo_path)
            packed_abs_paths.add(sc.file_path)
            if rel_path not in rel_paths_for_tree:
                rel_paths_for_tree.append(rel_path)
            items.append(
                ContextItem(
                    file_path=rel_path,
                    content=content,
                    symbol_name=sc.symbol_name,
                    line_start=sc.line_start,
                    line_end=sc.line_end,
                    score=sc.score,
                )
            )

        file_tree = ""
        if include_file_tree and rel_paths_for_tree:
            file_tree = _build_file_tree_summary(rel_paths_for_tree)

        import_hints_list: list[str] = []
        if include_import_hints and packed_abs_paths:
            for abs_path in list(packed_abs_paths)[:15]:
                deps = analyzer.get_dependencies(abs_path, depth=1)
                if deps:
                    deps_rel = []
                    for d in deps:
                        try:
                            deps_rel.append(str(Path(d).relative_to(analyzer.repo_path)))
                        except ValueError:
                            deps_rel.append(d)
                    if deps_rel:
                        rel_display = _rel_path(abs_path, analyzer.repo_path)
                        import_hints_list.append(f"{rel_display} imports: {', '.join(deps_rel[:5])}")

        total_tokens = sum(self._count_tokens(i.content) for i in items) + self._count_tokens(file_tree) + self._count_tokens(git_summary)
        total_tokens += sum(self._count_tokens(h) for h in import_hints_list)

        return ContextPack(
            items=items,
            file_tree_summary=file_tree,
            import_hints=import_hints_list,
            git_summary=git_summary,
            token_count=total_tokens,
            metadata={"query": query[:200]},
        )

    def extract_minimal_context(
        self,
        file_path: str,
        query: str,
        analyzer: CodeStructureAnalyzer,
        symbol_name: str | None = None,
        line_start: int | None = None,
        line_end: int | None = None,
    ) -> str:
        """
        Extract the minimal useful context from a file.

        - If symbol_name given: that symbol's slice
        - If query mentions a function: that function + direct calls
        - Otherwise: first N lines or full file under budget
        """
        if symbol_name:
            slice_content = analyzer.extract_ast_slice(file_path, symbol_name)
            if slice_content:
                return slice_content
        keywords = _query_keywords(query)
        for kw in keywords:
            slice_content = analyzer.extract_ast_slice(file_path, kw)
            if slice_content:
                return slice_content
        # Fallback: read file and trim
        try:
            text = Path(file_path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""
        if line_start is not None and line_end is not None and line_start <= line_end:
            lines = text.splitlines()
            segment = "\n".join(lines[line_start - 1 : line_end])
            return segment or text[: 4000]
        return text[: 8000]


def _query_keywords(query: str) -> set[str]:
    import re
    words = re.findall(r"[A-Za-z_][A-Za-z0-9_.]*", query)
    return set(w for w in words if len(w) > 1)


def _rel_path(path: str, repo: Path) -> str:
    try:
        return str(Path(path).relative_to(repo))
    except ValueError:
        return path


def _build_file_tree_summary(include_paths: list[str]) -> str:
    """Produce a short file tree summary (~200 tokens)."""
    paths = sorted(set(include_paths))[:50]
    parts: list[str] = []
    for p in paths:
        parts.append(f"  {p}")
    return "\n".join(parts) if parts else ""
