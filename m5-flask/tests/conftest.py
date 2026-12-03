"""Shared test fixtures.

InMemoryRepository is a second implementation of the AttemptRepository boundary.
Running the same logic tests against it proves the rule does not depend on SQLite.
"""
import itertools
from typing import Sequence

import pytest

from dataman.logic import PracticeService
from dataman.models import Attempt, DuplicateAttempt, SessionInfo


class InMemoryRepository:
    def __init__(self):
        self._sessions: dict[str, SessionInfo] = {}
        self._attempts: list[Attempt] = []
        self._ids = itertools.count(1)

    def create_session(self, learner_id: str, problem_ids: Sequence[str]) -> str:
        session_id = f"mem-{next(self._ids)}"
        self._sessions[session_id] = SessionInfo(session_id, learner_id, tuple(problem_ids))
        return session_id

    def get_session(self, session_id: str) -> SessionInfo | None:
        return self._sessions.get(session_id)

    def add_attempt(self, attempt: Attempt) -> None:
        key = (attempt.session_id, attempt.problem_id, attempt.try_number)
        if any((a.session_id, a.problem_id, a.try_number) == key for a in self._attempts):
            raise DuplicateAttempt(key)
        self._attempts.append(attempt)

    def list_attempts(self, session_id: str) -> list[Attempt]:
        return [a for a in self._attempts if a.session_id == session_id]


@pytest.fixture(params=["memory", "sqlite"])
def repo(request, tmp_path):
    """Every logic test runs against both stores: the boundary, not the store, is under test."""
    if request.param == "memory":
        return InMemoryRepository()
    from dataman.repository import SqliteRepository

    sqlite_repo = SqliteRepository(str(tmp_path / "test.sqlite3"))
    sqlite_repo.init_schema()
    return sqlite_repo


@pytest.fixture
def service(repo):
    return PracticeService(repo)
