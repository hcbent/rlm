"""Tests for context_engine.scorer."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from context_engine.analyzer import CodeStructureAnalyzer
from context_engine.scorer import RelevanceScorer


def _make_repo(tmp_path):
    (tmp_path / "a.py").write_text("from b import foo\ndef main():\n    foo()\n")
    (tmp_path / "b.py").write_text("def foo():\n    pass\n")
    return tmp_path


class TestRelevanceScorer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.repo = Path(self.tmp)
        _make_repo(self.repo)
        self.db_path = self.repo / ".context-engine" / "test_relevance.db"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.scorer = RelevanceScorer(repo_path=str(self.repo), db_path=str(self.db_path))
        self.analyzer = CodeStructureAnalyzer(str(self.repo))
        self.analyzer.build_import_graph()
        self.analyzer.build_symbol_index()

    def test_get_historical_multiplier_default(self):
        mult = self.scorer.get_historical_multiplier("nonexistent.py")
        self.assertEqual(mult, 1.0)

    def test_record_usage_increases_multiplier_when_used(self):
        self.scorer.record_usage("a.py", was_used=True)
        mult = self.scorer.get_historical_multiplier("a.py")
        self.assertGreaterEqual(mult, 1.0)

    def test_record_usage_decreases_multiplier_when_not_used(self):
        self.scorer.record_usage("a.py", was_used=False)
        mult = self.scorer.get_historical_multiplier("a.py")
        self.assertLessEqual(mult, 1.0)

    def test_score_for_query_returns_sorted_list(self):
        scored = self.scorer.score_for_query("main function", self.analyzer)
        self.assertIsInstance(scored, list)
        paths = [s.file_path for s in scored]
        self.assertIn(str((self.repo / "a.py").resolve()), paths)
        if len(scored) >= 2:
            self.assertGreaterEqual(scored[0].score, scored[1].score)

    def test_record_session_inserts(self):
        self.scorer.record_session(
            query="test query",
            context_tokens=100,
            files_provided=["a.py", "b.py"],
            files_used=["a.py"],
        )
        cur = self.scorer._conn.execute("SELECT COUNT(*) FROM context_sessions").fetchone()
        self.assertEqual(cur[0], 1)
        cur = self.scorer._conn.execute("SELECT COUNT(*) FROM query_file_associations").fetchone()
        self.assertEqual(cur[0], 2)
