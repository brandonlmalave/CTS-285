"""Tests for what only the SQLite store promises: durability and the duplicate-try guard."""
import sqlite3

import pytest

from dataman.logic import PracticeService
from dataman.models import Attempt, DuplicateAttempt
from dataman.repository import SqliteRepository


@pytest.fixture
def db_path(tmp_path):
    path = str(tmp_path / "durable.sqlite3")
    SqliteRepository(path).init_schema()
    return path


def test_attempts_survive_a_brand_new_repository_on_the_same_file(db_path):
    """The 'interruption' check: nothing is held in the process."""
    first = PracticeService(SqliteRepository(db_path))
    sid = first.start_session()
    first.submit_answer(sid, "P1", 1, "54")
    del first

    second = PracticeService(SqliteRepository(db_path))
    state = second.get_state(sid)
    assert (state.problem.id, state.try_number) == ("P1", 2)
    assert [a.submitted_answer for a in SqliteRepository(db_path).list_attempts(sid)] == [54]


def test_database_itself_refuses_a_duplicate_try(db_path):
    repo = SqliteRepository(db_path)
    sid = repo.create_session("anonymous", ["P1"])
    attempt = Attempt(sid, "P1", 1, 54, False)
    repo.add_attempt(attempt)
    with pytest.raises(DuplicateAttempt):
        repo.add_attempt(attempt)


def test_attempt_for_a_missing_session_is_a_real_error_not_a_duplicate(db_path):
    repo = SqliteRepository(db_path)
    with pytest.raises(sqlite3.IntegrityError):
        repo.add_attempt(Attempt("no-such-session", "P1", 1, 54, False))


def test_session_problem_membership_is_queryable(db_path):
    """M4 failed this check when problems were stored as a CSV column."""
    repo = SqliteRepository(db_path)
    sid = repo.create_session("anonymous", ["P1", "P2", "P3"])
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            "SELECT session_id FROM session_problems WHERE problem_id = ?", ("P2",)
        ).fetchall()
    assert rows == [(sid,)]
