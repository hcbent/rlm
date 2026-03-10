"""Tests for context_engine.hook."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from context_engine.hook import ClaudeCodeContextHook


def _make_repo(tmp_path):
    (tmp_path / "a.py").write_text("from b import foo\ndef main():\n    foo()\n")
    (tmp_path / "b.py").write_text("def foo():\n    pass\n")
    return tmp_path


class TestClaudeCodeContextHook(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.repo = Path(self.tmp)
        _make_repo(self.repo)

    def test_get_context_for_query_returns_string(self):
        hook = ClaudeCodeContextHook(repo_path=str(self.repo), max_tokens=4000)
        out = hook.get_context_for_query("Where is main?")
        self.assertIsInstance(out, str)
        self.assertIn("a.py", out)
        self.assertIn("def main", out)

    def test_last_pack_set_after_get_context(self):
        hook = ClaudeCodeContextHook(repo_path=str(self.repo), max_tokens=4000)
        hook.get_context_for_query("main")
        self.assertIsNotNone(getattr(hook, "_last_pack", None))
        self.assertGreater(len(hook._last_pack.items), 0)
        self.assertEqual(
            set(hook._last_pack.provided_file_paths()),
            set(item.file_path for item in hook._last_pack.items),
        )

    def test_process_response_without_pack_no_op(self):
        hook = ClaudeCodeContextHook(repo_path=str(self.repo), max_tokens=4000)
        hook._last_pack = None
        hook.process_response("I edited a.py")  # should not raise
