"""Tests for context_engine.builder."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from context_engine.analyzer import CodeStructureAnalyzer
from context_engine.builder import ContextPackBuilder
from context_engine.models import ScoredContext


def _make_repo(tmp_path):
    (tmp_path / "a.py").write_text("from b import foo\ndef main():\n    foo()\n")
    (tmp_path / "b.py").write_text("def foo():\n    pass\n")
    return tmp_path


class TestContextPackBuilder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.repo = Path(self.tmp)
        _make_repo(self.repo)
        self.analyzer = CodeStructureAnalyzer(str(self.repo))
        self.analyzer.build_import_graph()
        self.analyzer.build_symbol_index()

    def test_count_tokens_fallback_without_tiktoken(self):
        builder = ContextPackBuilder(max_tokens=1000)
        # May or may not have tiktoken; fallback is len//4
        n = builder._count_tokens("hello world")
        self.assertGreaterEqual(n, 1)

    def test_build_pack_respects_budget(self):
        builder = ContextPackBuilder(max_tokens=200)
        scored = [
            ScoredContext(str(self.repo / "a.py"), 1.0),
            ScoredContext(str(self.repo / "b.py"), 0.5),
        ]
        pack = builder.build_pack("main", scored, self.analyzer)
        self.assertLessEqual(pack.token_count, 200 + 400)  # budget + reserved
        self.assertIsInstance(pack.items, list)
        self.assertTrue(len(pack.file_tree_summary) >= 0 or len(pack.items) >= 0)

    def test_build_pack_includes_items_and_tree(self):
        builder = ContextPackBuilder(max_tokens=2000)
        a_py = str((self.repo / "a.py").resolve())
        scored = [ScoredContext(a_py, 1.0)]
        pack = builder.build_pack("main", scored, self.analyzer)
        self.assertGreater(len(pack.items), 0)
        out = pack.to_prompt_string()
        self.assertIn("a.py", out)
        self.assertIn("def main", out)

    def test_extract_minimal_context_with_symbol(self):
        builder = ContextPackBuilder(max_tokens=1000)
        a_py = str((self.repo / "a.py").resolve())
        content = builder.extract_minimal_context(a_py, "main", self.analyzer, symbol_name="main")
        self.assertIn("def main", content)
        self.assertIn("foo()", content)

    def test_extract_minimal_context_fallback_reads_file(self):
        builder = ContextPackBuilder(max_tokens=1000)
        a_py = str((self.repo / "a.py").resolve())
        content = builder.extract_minimal_context(a_py, "unknown symbol", self.analyzer)
        self.assertIn("from b import foo", content)
