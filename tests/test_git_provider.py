"""Tests for context_engine.git_provider."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from context_engine.git_provider import GitContextProvider


class TestGitContextProvider(unittest.TestCase):
    def test_not_repo_returns_false(self):
        with tempfile.TemporaryDirectory() as tmp:
            provider = GitContextProvider(tmp)
            self.assertFalse(provider.is_repo())

    def test_get_recent_changes_when_not_repo_returns_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            provider = GitContextProvider(tmp)
            changes = provider.get_recent_changes(days=7)
            self.assertEqual(changes, [])

    def test_get_co_change_graph_when_not_repo_returns_empty_dict(self):
        with tempfile.TemporaryDirectory() as tmp:
            provider = GitContextProvider(tmp)
            graph = provider.get_co_change_graph()
            self.assertEqual(graph, {})

    def test_get_relevant_diff_when_not_repo_returns_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "x.py"
            f.write_text("x")
            provider = GitContextProvider(tmp)
            diff = provider.get_relevant_diff(str(f))
            self.assertEqual(diff, "")
