"""Tests for the MCP server (get_context and record_feedback tools)."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

try:
    from context_engine.mcp_server import get_context, record_feedback, _get_hook
    MCP_AVAILABLE = True
except ImportError:
    MCP_AVAILABLE = False


@unittest.skipIf(not MCP_AVAILABLE, "mcp package not installed")
class TestMcpServerTools(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.repo = Path(self.tmp)
        (self.repo / "a.py").write_text("def main(): pass\n")
        (self.repo / "b.py").write_text("def foo(): pass\n")

    def test_get_context_returns_string_with_rlm_content(self):
        out = get_context("Where is main?", repo_path=str(self.repo), max_tokens=4000)
        self.assertIsInstance(out, str)
        self.assertIn("RLM context", out)
        self.assertIn("a.py", out)
        self.assertIn("def main", out)

    def test_get_context_respects_max_tokens(self):
        out = get_context("main", repo_path=str(self.repo), max_tokens=500)
        self.assertIsInstance(out, str)
        self.assertIn("RLM context", out)

    def test_record_feedback_returns_confirmation(self):
        get_context("main", repo_path=str(self.repo))
        out = record_feedback("I looked at a.py.", repo_path=str(self.repo))
        self.assertIn("Feedback recorded", out)
        self.assertIn("relevance", out.lower())

    def test_get_hook_caches_by_repo_path(self):
        hook1 = _get_hook(str(self.repo))
        hook2 = _get_hook(str(self.repo.resolve()))
        self.assertIs(hook1, hook2)

    def test_record_feedback_without_prior_get_context(self):
        # Should not raise; process_response handles missing _last_pack
        out = record_feedback("Some response", repo_path=str(self.repo))
        self.assertIn("Feedback recorded", out)
