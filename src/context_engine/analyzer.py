"""
Structural code analyzer using AST parsing.

Extracts import graph, call graph, and symbol index from a codebase.
Python support via stdlib ast; designed to add tree-sitter for TS/JS/Go/Rust later.
"""

import ast
import os
from pathlib import Path
from typing import Any


class CodeStructureAnalyzer:
    """
    Extracts structural information from a codebase using AST parsing.
    """

    def __init__(self, repo_path: str):
        self.repo_path = Path(repo_path).resolve()
        if self.repo_path.is_file():
            self.repo_path = self.repo_path.parent
        self.file_graph: dict[str, list[str]] = {}  # file -> [imported files]
        self.reverse_import_graph: dict[str, set[str]] = {}  # file -> dependents
        self.symbol_index: dict[str, list[dict[str, Any]]] = {}  # symbol -> [{file, line, type, refs}]
        self.call_graph: dict[str, list[str]] = {}  # "file:function" -> ["file:function", ...]
        self._file_contents: dict[str, str] = {}
        self._ast_cache: dict[str, ast.AST] = {}
        self._extensions = {".py"}

    def _resolve_import(
        self, module_name: str, from_file: str
    ) -> str | None:
        """Resolve a module name to a file path under repo_path."""
        if not module_name or module_name.startswith(".") and module_name != ".":
            # Relative import: resolve from from_file's directory
            from_dir = Path(from_file).parent
            parts = module_name.lstrip(".").split(".") if module_name != "." else []
            search = from_dir
            for _ in range(module_name.count(".") - (1 if module_name.startswith(".") else 0)):
                search = search.parent
            rel = ".".join(parts) if parts else search.name
            candidates = [
                search / f"{rel.replace('.', '/')}.py",
                search / rel.replace(".", "/") / "__init__.py",
            ]
        else:
            # Absolute: look under repo_path
            rel = module_name.replace(".", os.sep)
            candidates = [
                self.repo_path / f"{rel}.py",
                self.repo_path / rel / "__init__.py",
            ]
        for c in candidates:
            try:
                r = c.resolve()
                if r.is_file() and str(r).startswith(str(self.repo_path)):
                    return str(r)
            except (OSError, RuntimeError):
                continue
        return None

    # Directories to skip when indexing (venvs, deps, cache, git)
    DEFAULT_IGNORE_DIRS = (".venv", "venv", "env", ".git", "node_modules", "__pycache__", ".tox", "build", "dist")

    def _iter_python_files(self) -> list[str]:
        """Yield all Python files under repo_path, excluding ignore dirs."""
        out: list[str] = []
        for root, dirs, names in os.walk(self.repo_path):
            dirs[:] = [d for d in dirs if d not in self.DEFAULT_IGNORE_DIRS]
            for name in names:
                if name.endswith(".py"):
                    out.append(str(Path(root) / name))
        return out

    def _load_file(self, file_path: str) -> str:
        if file_path not in self._file_contents:
            try:
                self._file_contents[file_path] = Path(file_path).read_text(
                    encoding="utf-8", errors="replace"
                )
            except OSError:
                self._file_contents[file_path] = ""
        return self._file_contents[file_path]

    def _parse_file(self, file_path: str) -> ast.AST | None:
        if file_path in self._ast_cache:
            return self._ast_cache[file_path]
        src = self._load_file(file_path)
        try:
            tree = ast.parse(src, filename=file_path)
            self._ast_cache[file_path] = tree
            return tree
        except SyntaxError:
            self._ast_cache[file_path] = None
            return None

    def _qualify_name(self, file_path: str, name: str, class_name: str | None = None) -> str:
        """Qualify a symbol for call graph: file:ClassName.method or file:function."""
        base = f"{file_path}:"
        if class_name:
            return f"{base}{class_name}.{name}"
        return f"{base}{name}"

    def _visit_calls(self, node: ast.AST, file_path: str, caller: str, class_name: str | None) -> None:
        """Collect call graph edges from a node."""
        for child in ast.walk(node):
            if isinstance(child, ast.Call):
                func = child.func
                if isinstance(func, ast.Name):
                    callee = func.id
                    key = self._qualify_name(file_path, callee, class_name)
                    if caller not in self.call_graph:
                        self.call_graph[caller] = []
                    if key not in self.call_graph[caller]:
                        self.call_graph[caller].append(key)
                elif isinstance(func, ast.Attribute):
                    # method or module.function
                    attr = func.attr
                    key = self._qualify_name(file_path, attr, class_name)
                    if caller not in self.call_graph:
                        self.call_graph[caller] = []
                    if key not in self.call_graph[caller]:
                        self.call_graph[caller].append(key)

    def build_import_graph(self) -> dict[str, list[str]]:
        """Map each file to its imports (resolved to actual file paths)."""
        self.file_graph = {}
        for file_path in self._iter_python_files():
            try:
                rel = str(Path(file_path).relative_to(self.repo_path))
            except ValueError:
                rel = file_path
            imports: list[str] = []
            tree = self._parse_file(file_path)
            if not tree:
                self.file_graph[file_path] = []
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        resolved = self._resolve_import(alias.name, file_path)
                        if resolved and resolved not in imports:
                            imports.append(resolved)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    resolved = self._resolve_import(node.module, file_path)
                    if resolved and resolved not in imports:
                        imports.append(resolved)
            self.file_graph[file_path] = imports
        self._build_reverse_import_graph()
        return self.file_graph

    def _build_reverse_import_graph(self) -> None:
        """Build file -> set(dependents)."""
        self.reverse_import_graph = {}
        for importer, imported_list in self.file_graph.items():
            for imported in imported_list:
                self.reverse_import_graph.setdefault(imported, set()).add(importer)

    def build_call_graph(self) -> dict[str, list[str]]:
        """Map functions to the functions they call (qualified as file:name)."""
        self.call_graph = {}

        def visit_body(body: list, file_path: str, class_name: str | None) -> None:
            for node in body:
                if isinstance(node, ast.FunctionDef):
                    caller = self._qualify_name(file_path, node.name, class_name)
                    self._visit_calls(node, file_path, caller, class_name)
                    visit_body(node.body, file_path, class_name)
                elif isinstance(node, ast.ClassDef):
                    for item in node.body:
                        if isinstance(item, ast.FunctionDef):
                            caller = self._qualify_name(file_path, item.name, node.name)
                            self._visit_calls(item, file_path, caller, node.name)
                            visit_body(item.body, file_path, node.name)

        for file_path in self._iter_python_files():
            tree = self._parse_file(file_path)
            if not tree:
                continue
            visit_body(tree.body, file_path, None)
        return self.call_graph

    def build_symbol_index(self) -> dict[str, list[dict[str, Any]]]:
        """Index all symbols (functions, classes, variables) with their locations."""
        self.symbol_index = {}
        for file_path in self._iter_python_files():
            tree = self._parse_file(file_path)
            if not tree:
                continue
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                    name = node.name
                    entry = {
                        "file": file_path,
                        "line": node.lineno,
                        "type": "class" if isinstance(node, ast.ClassDef) else "function",
                        "end_line": getattr(node, "end_lineno", node.lineno),
                    }
                    self.symbol_index.setdefault(name, []).append(entry)
        return self.symbol_index

    def get_dependents(self, file_path: str, depth: int = 2) -> set[str]:
        """Get all files that depend on the given file (reverse import graph)."""
        result: set[str] = set()
        frontier = {file_path}
        for _ in range(depth):
            next_frontier: set[str] = set()
            for f in frontier:
                for dep in self.reverse_import_graph.get(f, set()):
                    if dep not in result:
                        result.add(dep)
                        next_frontier.add(dep)
            frontier = next_frontier
        return result

    def get_dependencies(self, file_path: str, depth: int = 2) -> set[str]:
        """Get all files that the given file depends on."""
        result: set[str] = set()
        frontier = {file_path}
        for _ in range(depth):
            next_frontier: set[str] = set()
            for f in frontier:
                for imp in self.file_graph.get(f, []):
                    if imp not in result:
                        result.add(imp)
                        next_frontier.add(imp)
            frontier = next_frontier
        return result

    def extract_ast_slice(self, file_path: str, symbol_name: str) -> str:
        """Extract just the AST node for a specific symbol (function body, class def)."""
        tree = self._parse_file(file_path)
        if not tree:
            return ""
        src = self._load_file(file_path)
        lines = src.splitlines()

        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name == symbol_name:
                start = node.lineno - 1
                end = getattr(node, "end_lineno", node.lineno)
                return "\n".join(lines[start:end])
        return ""
