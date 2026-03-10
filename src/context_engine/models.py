"""Data models for the context engine."""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ScoredContext:
    """A file or symbol with a relevance score and metadata."""

    file_path: str
    score: float
    symbol_name: str | None = None  # None = whole file
    line_start: int | None = None
    line_end: int | None = None
    signals: dict[str, float] = field(default_factory=dict)

    def __hash__(self) -> int:
        return hash((self.file_path, self.symbol_name))

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, ScoredContext):
            return False
        return self.file_path == other.file_path and self.symbol_name == other.symbol_name


@dataclass
class ContextItem:
    """A single piece of context (file path + optional slice) with content."""

    file_path: str
    content: str
    symbol_name: str | None = None
    line_start: int | None = None
    line_end: int | None = None
    score: float = 0.0


@dataclass
class ContextPack:
    """A packed context ready for the model, with metadata."""

    items: list[ContextItem] = field(default_factory=list)
    file_tree_summary: str = ""
    import_hints: list[str] = field(default_factory=list)
    git_summary: str = ""
    token_count: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_prompt_string(self) -> str:
        """Format the pack as a string suitable for the model prompt."""
        parts: list[str] = []
        if self.file_tree_summary:
            parts.append("## File tree\n" + self.file_tree_summary)
        if self.import_hints:
            parts.append("## Import relationships\n" + "\n".join(self.import_hints))
        if self.git_summary:
            parts.append("## Recent changes\n" + self.git_summary)
        if self.items:
            parts.append("## Relevant code\n")
            for item in self.items:
                header = item.file_path
                if item.symbol_name:
                    header += f" (symbol: {item.symbol_name})"
                if item.line_start is not None and item.line_end is not None:
                    header += f" [L{item.line_start}-{item.line_end}]"
                parts.append(f"### {header}\n```\n{item.content}\n```\n")
        return "\n\n".join(parts)

    def provided_file_paths(self) -> list[str]:
        """Return list of file paths that were provided in this pack."""
        return list(dict.fromkeys(item.file_path for item in self.items))


@dataclass
class UsageReport:
    """Report of which provided context was used by the model."""

    file_used: dict[str, bool] = field(default_factory=dict)  # file_path -> was_used

    def items(self):
        return self.file_used.items()
