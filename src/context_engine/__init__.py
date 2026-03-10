"""
Structural Relevance & Learning Memory System for Code Context.

Reduces token usage for AI coding assistants by providing structurally relevant
code context (imports, call graphs, type hierarchies) instead of brute-force
file dumps or semantic vector search.
"""

from context_engine.analyzer import CodeStructureAnalyzer
from context_engine.scorer import RelevanceScorer
from context_engine.builder import ContextPackBuilder
from context_engine.parser import ResponseParser
from context_engine.git_provider import GitContextProvider
from context_engine.hook import ClaudeCodeContextHook
from context_engine.models import ContextPack, ScoredContext, UsageReport

__all__ = [
    "CodeStructureAnalyzer",
    "RelevanceScorer",
    "ContextPackBuilder",
    "ResponseParser",
    "GitContextProvider",
    "ClaudeCodeContextHook",
    "ContextPack",
    "ScoredContext",
    "UsageReport",
]
