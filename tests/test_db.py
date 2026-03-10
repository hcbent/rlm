"""Tests for context_engine.db."""

import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import unittest
from context_engine.db import get_db_path, init_schema, SCHEMA


class TestGetDbPath(unittest.TestCase):
    def test_creates_context_engine_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = get_db_path(tmp)
            self.assertEqual(p.parent.name, ".context-engine")
            self.assertEqual(p.name, "relevance.db")
            self.assertTrue(p.parent.exists())

    def test_with_file_path_uses_parent_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "some" / "file.py"
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("")
            p = get_db_path(f)
            self.assertIn(".context-engine", str(p))
            self.assertTrue(p.parent.name == ".context-engine")

    def test_custom_db_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = get_db_path(tmp, db_name="custom.db")
            self.assertEqual(p.name, "custom.db")


class TestInitSchema(unittest.TestCase):
    def test_creates_all_tables(self):
        conn = sqlite3.connect(":memory:")
        init_schema(conn)
        cur = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        )
        tables = [row[0] for row in cur.fetchall()]
        self.assertIn("file_relevance", tables)
        self.assertIn("query_file_associations", tables)
        self.assertIn("symbol_usage", tables)
        self.assertIn("context_sessions", tables)
        conn.close()
