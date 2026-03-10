"""
Context relevance scorer: structural signals + git + learned history.
"""

import hashlib
import re
import sqlite3
from datetime import datetime
from pathlib import Path

from context_engine.analyzer import CodeStructureAnalyzer
from context_engine.db import get_db_path, init_schema
from context_engine.git_provider import GitContextProvider
from context_engine.models import ScoredContext


# Weights for composite score (sum to 1.0)
WEIGHT_STRUCTURAL = 0.35
WEIGHT_GIT_RECENCY = 0.20
WEIGHT_GIT_PROXIMITY = 0.15
WEIGHT_SYMBOL_MENTION = 0.20
WEIGHT_CENTRALITY = 0.10


class RelevanceScorer:
    """
    Scores file/symbol relevance based on structural signals and learned history.
    """

    def __init__(self, repo_path: str = ".", db_path: str | Path | None = None):
        if db_path is None:
            db_path = get_db_path(repo_path)
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path))
        init_schema(self._conn)
        self.repo_path = Path(repo_path).resolve()
        if self.repo_path.is_file():
            self.repo_path = self.repo_path.parent
        self._git = GitContextProvider(str(self.repo_path))

    def _init_schema(self) -> None:
        init_schema(self._conn)

    def _normalize_path(self, path: str) -> str:
        try:
            p = Path(path)
            if not p.is_absolute():
                p = (self.repo_path / p).resolve()
            else:
                p = p.resolve()
            if p.is_relative_to(self.repo_path):
                return str(p.relative_to(self.repo_path))
            return str(p)
        except (OSError, RuntimeError, ValueError):
            return path

    def _extract_query_keywords(self, query: str) -> set[str]:
        """Extract potential symbol/file names from query (words that look like identifiers)."""
        # CamelCase, snake_case, and dotted names
        words = re.findall(r"[A-Za-z_][A-Za-z0-9_.]*", query)
        return set(w for w in words if len(w) > 1 and w not in ("the", "and", "for", "from", "import"))

    def score_for_query(
        self, query: str, analyzer: CodeStructureAnalyzer
    ) -> list[ScoredContext]:
        """
        Score all potential context items for a given query.

        Signals:
        1. Structural distance (import hops from mentioned files)
        2. Git recency (recently modified files score higher)
        3. Git proximity (files changed in same commits)
        4. Symbol mentions (files containing symbols mentioned in query)
        5. Historical relevance (learned multiplier)
        6. File centrality (highly-imported files)
        """
        keywords = self._extract_query_keywords(query)
        recent_files = set(self._git.get_recent_changes(days=7))
        cochange = self._git.get_co_change_graph()

        # Collect candidate files (use absolute paths for analyzer compatibility)
        candidates: set[str] = set()
        for path in analyzer.file_graph:
            candidates.add(path)
        for path in analyzer.file_graph.values():
            for p in path:
                candidates.add(p)
        for path in recent_files:
            candidates.add(path)
        for sym_entries in analyzer.symbol_index.values():
            for e in sym_entries:
                candidates.add(e["file"])

        # Files mentioned in query (path-like substrings)
        for word in query.split():
            for c in candidates:
                if word in c or Path(c).name == word:
                    candidates.add(c)

        scored: list[ScoredContext] = []

        # Structural: which files are near query-relevant files?
        query_files: set[str] = set()
        for sym, entries in analyzer.symbol_index.items():
            if sym in keywords:
                for e in entries:
                    query_files.add(e["file"])
        for f in list(candidates):
            if keywords and f not in query_files:
                deps = analyzer.get_dependencies(f, depth=2)
                dependents = analyzer.get_dependents(f, depth=2)
                if not (query_files & (deps | dependents | {f})):
                    # No structural link to query; still include but with lower base
                    pass
            structural = 0.0
            if f in query_files:
                structural = 1.0
            else:
                for qf in query_files:
                    if f in analyzer.get_dependencies(qf, depth=3) or f in analyzer.get_dependents(qf, depth=3):
                        structural = max(structural, 0.7)
                        break
                if structural == 0 and (analyzer.get_dependencies(f, depth=1) or analyzer.get_dependents(f, depth=1)):
                    structural = 0.2  # some structure
            if structural == 0 and f not in recent_files and f not in cochange:
                structural = 0.05  # minimal for any candidate

            git_recency = 1.0 if f in recent_files else 0.0
            git_proximity = 0.0
            for other in cochange.get(f, set()):
                if other in query_files or other in recent_files:
                    git_proximity = max(git_proximity, 0.8)
            if git_proximity == 0 and f in cochange and len(cochange[f]) > 0:
                git_proximity = 0.2

            symbol_mention = 0.0
            for sym in keywords:
                for e in analyzer.symbol_index.get(sym, []):
                    if e["file"] == f:
                        symbol_mention = 1.0
                        break
                if symbol_mention == 1.0:
                    break

            centrality = 0.0
            dependents_count = len(analyzer.reverse_import_graph.get(f, set()))
            if dependents_count > 0:
                centrality = min(1.0, dependents_count / 10.0)

            raw = (
                structural * WEIGHT_STRUCTURAL
                + git_recency * WEIGHT_GIT_RECENCY
                + git_proximity * WEIGHT_GIT_PROXIMITY
                + symbol_mention * WEIGHT_SYMBOL_MENTION
                + centrality * WEIGHT_CENTRALITY
            )
            if raw < 1e-6:
                raw = 0.05
            multiplier = self.get_historical_multiplier(f)
            score = raw * multiplier
            scored.append(
                ScoredContext(
                    file_path=f,
                    score=score,
                    symbol_name=None,
                    signals={
                        "structural": structural,
                        "git_recency": git_recency,
                        "git_proximity": git_proximity,
                        "symbol_mention": symbol_mention,
                        "centrality": centrality,
                        "historical_multiplier": multiplier,
                    },
                )
            )

        # Add symbol-level entries for query-mentioned symbols (higher granularity)
        for sym in keywords:
            for e in analyzer.symbol_index.get(sym, []):
                abs_path = e["file"]
                existing = next((s for s in scored if s.file_path == abs_path and s.symbol_name is None), None)
                if existing:
                    scored.append(
                        ScoredContext(
                            file_path=abs_path,
                            score=existing.score * 1.5,
                            symbol_name=sym,
                            line_start=e["line"],
                            line_end=e.get("end_line", e["line"]),
                            signals={**existing.signals, "symbol_mention": 1.0},
                        )
                    )

        scored.sort(key=lambda s: s.score, reverse=True)
        return scored

    def get_historical_multiplier(self, file_path: str) -> float:
        """
        Get the learned relevance multiplier for a file.
        Starts at 1.0, increases when model uses the file, decreases when ignored.
        """
        path = self._normalize_path(file_path)
        row = self._conn.execute(
            "SELECT multiplier FROM file_relevance WHERE file_path = ?",
            (path,),
        ).fetchone()
        return float(row[0]) if row else 1.0

    def record_usage(self, file_path: str, was_used: bool) -> None:
        """
        Update relevance scores based on whether the model actually used this context.

        - If used: multiplier = min(multiplier * 1.2, 3.0)
        - If ignored: multiplier = max(multiplier * 0.85, 0.1)
        """
        path = self._normalize_path(file_path)
        row = self._conn.execute(
            "SELECT multiplier, times_provided, times_used FROM file_relevance WHERE file_path = ?",
            (path,),
        ).fetchone()
        if row:
            mult, times_provided, times_used = row
        else:
            mult, times_provided, times_used = 1.0, 0, 0
        times_provided += 1
        if was_used:
            mult = min(mult * 1.2, 3.0)
            times_used += 1
        else:
            mult = max(mult * 0.85, 0.1)
        now = datetime.utcnow().isoformat() + "Z"
        last_used = now if was_used else None
        self._conn.execute(
            """INSERT INTO file_relevance (file_path, multiplier, times_provided, times_used, last_provided, last_used)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(file_path) DO UPDATE SET
                 multiplier = excluded.multiplier,
                 times_provided = excluded.times_provided,
                 times_used = excluded.times_used,
                 last_provided = excluded.last_provided,
                 last_used = COALESCE(excluded.last_used, last_used)
            """,
            (path, mult, times_provided, times_used, now, last_used),
        )
        self._conn.commit()

    def record_session(
        self,
        query: str,
        context_tokens: int,
        files_provided: list[str],
        files_used: list[str],
        response_quality: str | None = None,
    ) -> None:
        """Log a context session for analysis."""
        import json
        self._conn.execute(
            """INSERT INTO context_sessions (query, context_tokens, files_provided, files_used, response_quality)
               VALUES (?, ?, ?, ?, ?)""",
            (query, context_tokens, json.dumps(files_provided), json.dumps(files_used), response_quality),
        )
        self._conn.commit()
        qhash = hashlib.sha256(query.encode()).hexdigest()[:16]
        keywords = ",".join(sorted(self._extract_query_keywords(query)))
        used_normalized = {self._normalize_path(p) for p in files_used}
        for fp in files_provided:
            np = self._normalize_path(fp)
            self._conn.execute(
                """INSERT INTO query_file_associations (query_hash, query_keywords, file_path, was_useful)
                   VALUES (?, ?, ?, ?)""",
                (qhash, keywords, np, np in used_normalized),
            )
        self._conn.commit()
