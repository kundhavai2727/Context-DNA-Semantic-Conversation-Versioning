from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Union

from dna.schema import ConceptDelta, DnaCommit, TurnSpec

DbPath = Union[str, Path]


class DagError(ValueError):
    """Raised when a turn or commit violates DAG or storage invariants."""


class DnaStore:
    """SQLite-backed DAG persistence layer for Context DNA."""

    def __init__(self, db_path: DbPath = "data/context_dna.db") -> None:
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

    def _commit_exists(self, commit_id: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM commits WHERE commit_id = ?;",
            (commit_id,),
        ).fetchone()
        return row is not None

    def _turn_exists(self, turn_id: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM turns WHERE turn_id = ?;",
            (turn_id,),
        ).fetchone()
        return row is not None

    def _get_parent_commit_id(self, commit_id: str) -> str | None:
        row = self._conn.execute(
            "SELECT parent_commit_id FROM commits WHERE commit_id = ?;",
            (commit_id,),
        ).fetchone()
        if row is None:
            raise DagError(f"Missing commit in chain: {commit_id}")
        return row["parent_commit_id"]

    def _assert_no_cycle(self, commit_id: str, parent_commit_id: str | None) -> None:
        if parent_commit_id is None:
            return
        if commit_id == parent_commit_id:
            raise DagError(f"Commit {commit_id} cannot be its own parent.")
        if not self._commit_exists(parent_commit_id):
            raise DagError(f"Parent commit does not exist: {parent_commit_id}")

        visited: set[str] = {commit_id}
        cursor: str | None = parent_commit_id
        while cursor is not None:
            if cursor in visited:
                raise DagError(f"Cycle detected while linking {commit_id} -> {parent_commit_id}")
            visited.add(cursor)
            cursor = self._get_parent_commit_id(cursor)

    def save_turn(self, turn: TurnSpec) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO turns (
                    turn_id, session_id, role, text, timestamp_ist, parent_turn_id
                ) VALUES (?, ?, ?, ?, ?, ?);
                """,
                (
                    turn.turn_id,
                    turn.session_id,
                    turn.role,
                    turn.text,
                    turn.timestamp_ist,
                    turn.parent_turn_id,
                ),
            )

    def save_commit(self, commit: DnaCommit) -> None:
        with self._conn:
            if self._commit_exists(commit.commit_id):
                raise DagError(f"Duplicate commit_id: {commit.commit_id}")
            if not self._turn_exists(commit.turn_id):
                raise DagError(f"Referenced turn does not exist: {commit.turn_id}")

            self._assert_no_cycle(commit.commit_id, commit.parent_commit_id)

            seq_row = self._conn.execute(
                "SELECT COALESCE(MAX(created_seq), 0) + 1 AS next_seq FROM commits;"
            ).fetchone()
            next_seq = int(seq_row["next_seq"])

            delta_payload = (
                commit.delta.to_dict()
                if isinstance(commit.delta, ConceptDelta)
                else commit.delta
            )

            self._conn.execute(
                """
                INSERT INTO commits (
                    commit_id, parent_commit_id, turn_id, content_hash,
                    drift_score, delta_json, created_seq
                ) VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    commit.commit_id,
                    commit.parent_commit_id,
                    commit.turn_id,
                    commit.content_hash,
                    commit.drift_score,
                    json.dumps(delta_payload, sort_keys=True),
                    next_seq,
                ),
            )

    def _row_to_commit(self, row: sqlite3.Row) -> DnaCommit:
        delta = ConceptDelta.from_dict(json.loads(row["delta_json"]))
        return DnaCommit(
            commit_id=row["commit_id"],
            parent_commit_id=row["parent_commit_id"],
            turn_id=row["turn_id"],
            content_hash=row["content_hash"],
            drift_score=float(row["drift_score"]),
            delta=delta,
        )

    def get_commit(self, commit_id: str) -> DnaCommit:
        row = self._conn.execute(
            """
            SELECT commit_id, parent_commit_id, turn_id, content_hash, drift_score, delta_json
            FROM commits
            WHERE commit_id = ?;
            """,
            (commit_id,),
        ).fetchone()
        if row is None:
            raise DagError(f"Commit not found: {commit_id}")
        return self._row_to_commit(row)

    def get_lineage(self, commit_id: str) -> list[DnaCommit]:
        lineage: list[DnaCommit] = []
        visited: set[str] = set()
        cursor: str | None = commit_id

        while cursor is not None:
            if cursor in visited:
                raise DagError(f"Cycle detected while reading lineage at: {cursor}")
            visited.add(cursor)

            commit = self.get_commit(cursor)
            lineage.append(commit)
            cursor = commit.parent_commit_id

        lineage.reverse()
        return lineage

    def list_heads(self) -> list[DnaCommit]:
        rows = self._conn.execute(
            """
            SELECT c.commit_id, c.parent_commit_id, c.turn_id, c.content_hash,
                   c.drift_score, c.delta_json
            FROM commits AS c
            WHERE NOT EXISTS (
                SELECT 1
                FROM commits AS child
                WHERE child.parent_commit_id = c.commit_id
            )
            ORDER BY c.created_seq ASC;
            """
        ).fetchall()
        return [self._row_to_commit(row) for row in rows]

    def get_commits_by_session(self, session_id: str) -> list[tuple[DnaCommit, TurnSpec]]:
        rows = self._conn.execute(
            """
            SELECT
                c.commit_id, c.parent_commit_id, c.turn_id, c.content_hash,
                c.drift_score, c.delta_json,
                t.session_id, t.role, t.text, t.timestamp_ist, t.parent_turn_id
            FROM commits AS c
            INNER JOIN turns AS t ON t.turn_id = c.turn_id
            WHERE t.session_id = ?
            ORDER BY c.created_seq ASC;
            """,
            (session_id,),
        ).fetchall()

        results: list[tuple[DnaCommit, TurnSpec]] = []
        for row in rows:
            commit = self._row_to_commit(row)
            turn = TurnSpec(
                turn_id=row["turn_id"],
                session_id=row["session_id"],
                role=row["role"],
                text=row["text"],
                timestamp_ist=row["timestamp_ist"],
                parent_turn_id=row["parent_turn_id"],
            )
            results.append((commit, turn))
        return results