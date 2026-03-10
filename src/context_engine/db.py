"""SQLite schema and initialization for the context engine."""

import sqlite3
from pathlib import Path


SCHEMA = """
-- File relevance scores (learned over time)
CREATE TABLE IF NOT EXISTS file_relevance (
    file_path TEXT PRIMARY KEY,
    multiplier REAL DEFAULT 1.0,
    times_provided INTEGER DEFAULT 0,
    times_used INTEGER DEFAULT 0,
    last_provided TIMESTAMP,
    last_used TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Query patterns (what queries led to what files being useful)
CREATE TABLE IF NOT EXISTS query_file_associations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    query_hash TEXT,
    query_keywords TEXT,
    file_path TEXT,
    was_useful BOOLEAN,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Symbol usage tracking
CREATE TABLE IF NOT EXISTS symbol_usage (
    symbol_name TEXT,
    file_path TEXT,
    times_referenced INTEGER DEFAULT 0,
    last_referenced TIMESTAMP,
    PRIMARY KEY (symbol_name, file_path)
);

-- Session history for debugging/analysis
CREATE TABLE IF NOT EXISTS context_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    query TEXT,
    context_tokens INTEGER,
    files_provided TEXT,
    files_used TEXT,
    response_quality TEXT,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_query_hash ON query_file_associations(query_hash);
CREATE INDEX IF NOT EXISTS idx_qfa_file ON query_file_associations(file_path);
"""


def get_db_path(base_path: str | Path, db_name: str = "relevance.db") -> Path:
    """Resolve the database path under .context-engine/."""
    base = Path(base_path)
    if base.is_file():
        base = base.parent
    engine_dir = base / ".context-engine"
    engine_dir.mkdir(parents=True, exist_ok=True)
    return engine_dir / db_name


def init_schema(conn: sqlite3.Connection) -> None:
    """Create tables and indexes if they don't exist."""
    conn.executescript(SCHEMA)
    conn.commit()
