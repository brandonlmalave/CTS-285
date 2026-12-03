"""SQLite implementation of the AttemptRepository boundary (see logic.py).

Schema follows the M4 revision, not the M4 failures:
  * session_problems is a linking table, not a CSV column (queryable membership)
  * attempts keeps one row per try with try_number, not just a final score
  * UNIQUE(session_id, problem_id, try_number) is a safety net against a duplicate
    try. It deliberately does NOT hard-code the maximum number of tries: that rule
    belongs to the business logic, so changing it does not mean changing the schema.
"""
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from typing import Sequence

from .models import Attempt, DuplicateAttempt, SessionInfo

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    session_id  TEXT PRIMARY KEY,
    learner_id  TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS session_problems (
    session_id  TEXT    NOT NULL REFERENCES sessions(session_id),
    position    INTEGER NOT NULL,
    problem_id  TEXT    NOT NULL,
    PRIMARY KEY (session_id, position)
);

CREATE TABLE IF NOT EXISTS attempts (
    attempt_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id        TEXT    NOT NULL REFERENCES sessions(session_id),
    problem_id        TEXT    NOT NULL,
    try_number        INTEGER NOT NULL CHECK (try_number >= 1),
    submitted_answer  INTEGER NOT NULL,
    correct           INTEGER NOT NULL CHECK (correct IN (0, 1)),
    created_at        TEXT    NOT NULL,
    UNIQUE (session_id, problem_id, try_number)
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class SqliteRepository:
    def __init__(self, path: str):
        self._path = path

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path)
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def init_schema(self) -> None:
        with closing(self._connect()) as conn, conn:
            conn.executescript(SCHEMA)

    def create_session(self, learner_id: str, problem_ids: Sequence[str]) -> str:
        session_id = secrets.token_urlsafe(9)
        with closing(self._connect()) as conn, conn:  # one transaction
            conn.execute(
                "INSERT INTO sessions (session_id, learner_id, created_at) VALUES (?, ?, ?)",
                (session_id, learner_id, _now()),
            )
            conn.executemany(
                "INSERT INTO session_problems (session_id, position, problem_id) VALUES (?, ?, ?)",
                [(session_id, i, pid) for i, pid in enumerate(problem_ids)],
            )
        return session_id

    def get_session(self, session_id: str) -> SessionInfo | None:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT learner_id FROM sessions WHERE session_id = ?", (session_id,)
            ).fetchone()
            if row is None:
                return None
            problems = conn.execute(
                "SELECT problem_id FROM session_problems WHERE session_id = ? ORDER BY position",
                (session_id,),
            ).fetchall()
        return SessionInfo(session_id, row[0], tuple(p[0] for p in problems))

    def add_attempt(self, attempt: Attempt) -> None:
        try:
            with closing(self._connect()) as conn, conn:
                conn.execute(
                    "INSERT INTO attempts "
                    "(session_id, problem_id, try_number, submitted_answer, correct, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        attempt.session_id,
                        attempt.problem_id,
                        attempt.try_number,
                        attempt.submitted_answer,
                        int(attempt.correct),
                        _now(),
                    ),
                )
        except sqlite3.IntegrityError as exc:
            if getattr(exc, "sqlite_errorname", "") == "SQLITE_CONSTRAINT_UNIQUE":
                raise DuplicateAttempt(
                    (attempt.session_id, attempt.problem_id, attempt.try_number)
                ) from exc
            raise

    def list_attempts(self, session_id: str) -> list[Attempt]:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT problem_id, try_number, submitted_answer, correct "
                "FROM attempts WHERE session_id = ? ORDER BY attempt_id",
                (session_id,),
            ).fetchall()
        return [Attempt(session_id, pid, tn, ans, bool(ok)) for pid, tn, ans, ok in rows]
