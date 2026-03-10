"""Git-based relevance signals: recency, co-change, diffs, blame."""

import subprocess
from pathlib import Path
from typing import Any


class GitContextProvider:
    """
    Extracts relevance signals from git history.
    """

    def __init__(self, repo_path: str):
        self.repo_path = Path(repo_path).resolve()
        if self.repo_path.is_file():
            self.repo_path = self.repo_path.parent

    def _run(self, *args: str, check: bool = False) -> str:
        cmd = ["git", "-C", str(self.repo_path)] + list(args)
        try:
            return subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30,
                check=check,
            ).stdout.strip()
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, FileNotFoundError):
            return ""

    def is_repo(self) -> bool:
        """Return True if repo_path is inside a git repository."""
        return bool(self._run("rev-parse", "--is-inside-work-tree") == "true")

    def get_recent_changes(self, days: int = 7) -> list[str]:
        """Files modified in the last N days."""
        if not self.is_repo():
            return []
        out = self._run(
            "log",
            "--name-only",
            "--pretty=format:",
            f"--since={days} days ago",
        )
        if not out:
            return []
        seen: set[str] = set()
        result: list[str] = []
        for line in out.splitlines():
            line = line.strip()
            if line and line not in seen:
                seen.add(line)
                full = str(self.repo_path / line)
                if Path(full).exists():
                    result.append(full)
        return result

    def get_co_change_graph(self) -> dict[str, set[str]]:
        """Files that frequently change together (same commits)."""
        if not self.is_repo():
            return {}
        out = self._run("log", "--name-only", "--pretty=format:", "-1000")
        if not out:
            return {}
        cochange: dict[str, set[str]] = {}
        for block in out.split("\n\n"):
            files = [f.strip() for f in block.splitlines() if f.strip()]
            if len(files) < 2:
                continue
            for f in files:
                full = str(self.repo_path / f)
                if f not in cochange:
                    cochange[full] = set()
                for g in files:
                    if g != f:
                        cochange[full].add(str(self.repo_path / g))
        return cochange

    def get_relevant_diff(self, file_path: str, lines: int = 50) -> str:
        """Recent diff for a file (useful for understanding recent changes)."""
        if not self.is_repo():
            return ""
        try:
            rel = Path(file_path).relative_to(self.repo_path)
        except ValueError:
            return ""
        out = self._run(
            "log",
            f"-{lines}",
            "-p",
            "--",
            str(rel),
        )
        return out or ""

    def get_blame_context(self, file_path: str, line_range: tuple[int, int]) -> str:
        """Who changed this code and when (useful for understanding ownership)."""
        if not self.is_repo():
            return ""
        try:
            rel = Path(file_path).relative_to(self.repo_path)
        except ValueError:
            return ""
        start, end = line_range
        out = self._run(
            "blame",
            "-L",
            f"{start},{end}",
            "-s",
            "--",
            str(rel),
        )
        return out or ""
