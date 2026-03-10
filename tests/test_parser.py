"""Tests for context_engine.parser."""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from context_engine.models import ContextPack, ContextItem, UsageReport
from context_engine.parser import ResponseParser


class TestResponseParser(unittest.TestCase):
    def setUp(self):
        self.parser = ResponseParser()

    def test_empty_response_marks_all_unused(self):
        pack = ContextPack(items=[
            ContextItem("a.py", "code"),
            ContextItem("b.py", "code"),
        ])
        report = self.parser.parse_response("", pack)
        self.assertEqual(report.file_used.get("a.py"), False)
        self.assertEqual(report.file_used.get("b.py"), False)

    def test_empty_context_returns_empty_report(self):
        pack = ContextPack(items=[])
        report = self.parser.parse_response("something", pack)
        self.assertEqual(len(report.file_used), 0)

    def test_path_mentioned_marks_used(self):
        pack = ContextPack(items=[ContextItem("src/foo.py", "code")])
        report = self.parser.parse_response("I edited src/foo.py to fix the bug.", pack)
        self.assertTrue(report.file_used.get("src/foo.py"))

    def test_basename_mentioned_marks_used(self):
        pack = ContextPack(items=[ContextItem("src/foo.py", "code")])
        report = self.parser.parse_response("See foo.py for the implementation.", pack)
        self.assertTrue(report.file_used.get("src/foo.py"))

    def test_symbol_mentioned_marks_used(self):
        pack = ContextPack(items=[
            ContextItem("a.py", "code", symbol_name="handle_request"),
        ])
        report = self.parser.parse_response("We should update handle_request to validate input.", pack)
        self.assertTrue(report.file_used.get("a.py"))

    def test_no_mention_marks_unused(self):
        pack = ContextPack(items=[ContextItem("other.py", "code")])
        report = self.parser.parse_response("The fix is in the tests.", pack)
        self.assertFalse(report.file_used.get("other.py"))

    def test_update_relevance_scores_calls_record_usage(self):
        pack = ContextPack(items=[
            ContextItem("a.py", "x"),
            ContextItem("b.py", "y"),
        ])
        report = self.parser.parse_response("I changed a.py.", pack)
        mock_scorer = mock.Mock()
        self.parser.update_relevance_scores(report, mock_scorer)
        mock_scorer.record_usage.assert_any_call("a.py", True)
        mock_scorer.record_usage.assert_any_call("b.py", False)
        self.assertEqual(mock_scorer.record_usage.call_count, 2)
