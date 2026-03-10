"""
Claude Code context hook: main entry point for the context engine.
"""

from pathlib import Path

from context_engine.analyzer import CodeStructureAnalyzer
from context_engine.builder import ContextPackBuilder
from context_engine.git_provider import GitContextProvider
from context_engine.parser import ResponseParser
from context_engine.scorer import RelevanceScorer
from context_engine.models import ContextPack


class ClaudeCodeContextHook:
    """
    Intercepts Claude Code's context gathering and replaces it with our engine.
    """

    def __init__(self, repo_path: str, max_tokens: int = 8000):
        self.repo_path = Path(repo_path).resolve()
        if self.repo_path.is_file():
            self.repo_path = self.repo_path.parent
        self.analyzer = CodeStructureAnalyzer(str(self.repo_path))
        self.scorer = RelevanceScorer(repo_path=str(self.repo_path))
        self.builder = ContextPackBuilder(max_tokens=max_tokens)
        self.parser = ResponseParser()
        self._git = GitContextProvider(str(self.repo_path))
        self._index_built = False

    def ensure_index(self) -> None:
        """Build or refresh the structural index if needed."""
        if not self._index_built:
            self.analyzer.build_import_graph()
            self.analyzer.build_call_graph()
            self.analyzer.build_symbol_index()
            self._index_built = True

    def get_context_for_query(self, query: str) -> str:
        """
        Main entry point: given a query, return optimized context string for the model.
        """
        self.ensure_index()
        scored = self.scorer.score_for_query(query, self.analyzer)
        git_summary = ""
        if self._git.is_repo():
            recent = self._git.get_recent_changes(days=7)
            if recent:
                git_summary = "Recently modified: " + ", ".join(Path(p).name for p in recent[:10])
        pack = self.builder.build_pack(
            query,
            scored,
            self.analyzer,
            include_file_tree=True,
            include_import_hints=True,
            git_summary=git_summary,
        )
        pack.metadata["query"] = query[:500]
        self._last_pack = pack
        return pack.to_prompt_string()

    def process_response(self, response: str, context_pack: ContextPack | None = None) -> None:
        """
        Called after the model responds: parse usage and update relevance scores.
        """
        pack = context_pack or getattr(self, "_last_pack", None)
        if not pack:
            return
        usage = self.parser.parse_response(response, pack)
        self.parser.update_relevance_scores(usage, self.scorer)
        used = [p for p, u in usage.file_used.items() if u]
        self.scorer.record_session(
            query=pack.metadata.get("query", "")[:500],
            context_tokens=pack.token_count,
            files_provided=pack.provided_file_paths(),
            files_used=used,
        )
