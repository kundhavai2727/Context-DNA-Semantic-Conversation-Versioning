from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Union

DbPath = Union[str, Path]

class DagError(ValueError):
    """Raised when a turn or commit violates DAG or storage invariants."""


class DnaStore:
    """SQLite-backed DAG persistence layer for Context DNA."""

    def __init__(self, db_path: DbPath = "context_dna.db") -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

        self._conn = sqlite3.connect(self.db_path)
        self._conn.row_factory = sqlite3.Row
        self._configure_pragmas()
        self._init_schema()

    def _configure_pragmas(self) -> None:
        with self._conn:
            self._conn.execute("PRAGMA foreign_keys = ON;")
            if self.db_path != ":memory:":
                self._conn.execute("PRAGMA journal_mode = WAL;")

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS turns (
                    turn_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    text TEXT NOT NULL,
                    timestamp_ist TEXT NOT NULL,
                    parent_turn_id TEXT
                );
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS commits (
                    commit_id TEXT PRIMARY KEY,
                    parent_commit_id TEXT,
                    turn_id TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    drift_score REAL NOT NULL,
                    delta_json TEXT NOT NULL,
                    created_seq INTEGER NOT NULL,
                    FOREIGN KEY (turn_id) REFERENCES turns(turn_id)
                );
                """
            )
            self._conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_commits_parent
                ON commits(parent_commit_id);
                """
            )
            self._conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_turns_session
                ON turns(session_id);
                """
            )

    def close(self) -> None:
        self._conn.close()