"""Basic tests for CodeStructureAnalyzer."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from context_engine.analyzer import CodeStructureAnalyzer


class TestCodeStructureAnalyzer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.repo = Path(self.tmp)
        (self.repo / "a.py").write_text("""
from b import foo
def main():
    foo()
""")
        (self.repo / "b.py").write_text("""
def foo():
    pass
""")

    def test_build_import_graph(self):
        a = CodeStructureAnalyzer(str(self.repo))
        a.build_import_graph()
        a_py = str((self.repo / "a.py").resolve())
        self.assertIn(a_py, a.file_graph)
        imports_a = a.file_graph[a_py]
        self.assertTrue(any("b.py" in p for p in imports_a))

    def test_build_symbol_index(self):
        a = CodeStructureAnalyzer(str(self.repo))
        a.build_symbol_index()
        self.assertIn("main", a.symbol_index)
        self.assertIn("foo", a.symbol_index)

    def test_extract_ast_slice(self):
        a = CodeStructureAnalyzer(str(self.repo))
        a.build_symbol_index()
        slice_main = a.extract_ast_slice(str(self.repo / "a.py"), "main")
        self.assertIn("def main", slice_main)
        self.assertIn("foo()", slice_main)


if __name__ == "__main__":
    unittest.main()
