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

    def test_get_dependencies(self):
        a = CodeStructureAnalyzer(str(self.repo))
        a.build_import_graph()
        a_py = str((self.repo / "a.py").resolve())
        deps = a.get_dependencies(a_py, depth=1)
        self.assertIn(str((self.repo / "b.py").resolve()), deps)

    def test_get_dependents(self):
        a = CodeStructureAnalyzer(str(self.repo))
        a.build_import_graph()
        b_py = str((self.repo / "b.py").resolve())
        dependents = a.get_dependents(b_py, depth=1)
        self.assertIn(str((self.repo / "a.py").resolve()), dependents)

    def test_build_call_graph(self):
        a = CodeStructureAnalyzer(str(self.repo))
        a.build_call_graph()
        a_py = str((self.repo / "a.py").resolve())
        # main in a.py calls foo
        keys = [k for k in a.call_graph if a_py in k and "main" in k]
        self.assertGreater(len(keys), 0)

    def test_ignores_venv(self):
        (self.repo / ".venv").mkdir()
        (self.repo / ".venv" / "lib").mkdir(parents=True)
        (self.repo / ".venv" / "lib" / "site.py").write_text("pass")
        a = CodeStructureAnalyzer(str(self.repo))
        files = a._iter_python_files()
        self.assertFalse(any(".venv" in f for f in files), "should not index .venv")
        self.assertTrue(any("a.py" in f for f in files), "should index repo python files")


if __name__ == "__main__":
    unittest.main()
