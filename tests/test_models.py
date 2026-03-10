"""Tests for context_engine.models."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from context_engine.models import (
    ContextItem,
    ContextPack,
    ScoredContext,
    UsageReport,
)


class TestScoredContext(unittest.TestCase):
    def test_eq_and_hash(self):
        a = ScoredContext("f.py", 1.0)
        b = ScoredContext("f.py", 2.0)
        c = ScoredContext("f.py", 1.0, symbol_name="main")
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        self.assertEqual(hash(a), hash(b))
        self.assertIn(a, {b})


class TestContextPack(unittest.TestCase):
    def test_to_prompt_string_empty(self):
        pack = ContextPack()
        out = pack.to_prompt_string()
        self.assertEqual(out, "")

    def test_to_prompt_string_with_tree_and_items(self):
        pack = ContextPack(
            file_tree_summary="  a.py\n  b.py",
            items=[
                ContextItem("a.py", "def foo(): pass", symbol_name="foo"),
            ],
        )
        out = pack.to_prompt_string()
        self.assertIn("## File tree", out)
        self.assertIn("a.py", out)
        self.assertIn("## Relevant code", out)
        self.assertIn("def foo(): pass", out)
        self.assertIn("(symbol: foo)", out)

    def test_to_prompt_string_includes_import_hints_and_git(self):
        pack = ContextPack(
            import_hints=["a.py imports: b.py"],
            git_summary="Recent: a.py",
        )
        out = pack.to_prompt_string()
        self.assertIn("## Import relationships", out)
        self.assertIn("a.py imports: b.py", out)
        self.assertIn("## Recent changes", out)
        self.assertIn("Recent: a.py", out)

    def test_provided_file_paths_dedupes(self):
        pack = ContextPack(
            items=[
                ContextItem("a.py", "x"),
                ContextItem("b.py", "y"),
                ContextItem("a.py", "z"),
            ],
        )
        paths = pack.provided_file_paths()
        self.assertEqual(paths, ["a.py", "b.py"])


class TestUsageReport(unittest.TestCase):
    def test_items_returns_file_used_items(self):
        report = UsageReport()
        report.file_used["a.py"] = True
        report.file_used["b.py"] = False
        self.assertEqual(list(report.items()), [("a.py", True), ("b.py", False)])
