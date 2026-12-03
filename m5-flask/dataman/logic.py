"""Business logic for the practice slice: US-01 (feedback) and US-02 (record activity).

This is where the two-attempt rule lives (M4 decision). It imports no Flask and
no SQL. It talks to storage only through the AttemptRepository interface below,
so the same rule works behind a console prototype, Flask, or a different database.

The key design choice carried over from M4: the current problem and try number
are never kept in a variable. They are *derived* from the stored attempts every
time, so an interrupted session comes back exactly where it stopped.
"""
import re
from typing import Protocol, Sequence

from .models import (
    ANONYMOUS_LEARNER,
    Attempt,
    DuplicateAttempt,
    InvalidAnswer,
    Outcome,
    PracticeState,
    Problem,
    ProblemRecord,
    SessionComplete,
    SessionInfo,
    SessionRecord,
    StaleSubmission,
    SubmissionResult,
    UnknownSession,
)
from .problems import PROBLEM_BANK

MAX_TRIES = 2  # the slice supports exactly two attempts per problem
SESSION_SIZE = 5  # US-02 acceptance criterion 2 is written for a 5-problem session

_ANSWER_PATTERN = re.compile(r"-?[0-9]{1,6}")


class AttemptRepository(Protocol):
    """The data/state boundary. Defined here, by the code that needs it."""

    def create_session(self, learner_id: str, problem_ids: Sequence[str]) -> str: ...

    def get_session(self, session_id: str) -> SessionInfo | None: ...

    def add_attempt(self, attempt: Attempt) -> None:
        """Store one attempt. Must raise DuplicateAttempt if that try already exists."""

    def list_attempts(self, session_id: str) -> list[Attempt]:
        """All attempts for the session, oldest first."""


def parse_answer(raw: str | None) -> int:
    """Turn what the learner typed into a whole number, or refuse without side effects."""
    text = (raw or "").strip()
    if not _ANSWER_PATTERN.fullmatch(text):
        raise InvalidAnswer("Enter your answer as a whole number.")
    return int(text)


def _outcome_after(try_number: int, correct: bool) -> Outcome | None:
    """The rule: correct ends the problem; a miss ends it only on the last allowed try."""
    if correct:
        return Outcome.FIRST_TRY_CORRECT if try_number == 1 else Outcome.SECOND_TRY_CORRECT
    if try_number >= MAX_TRIES:
        return Outcome.MISSED_TWICE
    return None


def outcome_for(attempts: Sequence[Attempt]) -> Outcome | None:
    if not attempts:
        return None
    last = attempts[-1]
    return _outcome_after(last.try_number, last.correct)


class PracticeService:
    def __init__(
        self,
        repo: AttemptRepository,
        problems: Sequence[Problem] = PROBLEM_BANK,
        session_size: int = SESSION_SIZE,
    ):
        self._repo = repo
        self._bank = {p.id: p for p in problems}
        self._session_problem_ids = [p.id for p in problems][:session_size]

    # -- commands ---------------------------------------------------------

    def start_session(self, learner_id: str = ANONYMOUS_LEARNER) -> str:
        return self._repo.create_session(learner_id, self._session_problem_ids)

    def submit_answer(
        self, session_id: str, problem_id: str, try_number: int, raw_answer: str | None
    ) -> SubmissionResult:
        """Check one answer, record it, and say what should happen next.

        problem_id and try_number come back from the interface (they travel in the
        form). They are checked against stored state so a double submit or an old
        tab cannot add a phantom attempt.
        """
        state = self.get_state(session_id)  # raises UnknownSession
        if state.complete:
            raise SessionComplete("This session is already finished.")
        if (problem_id, try_number) != (state.problem.id, state.try_number):
            raise StaleSubmission(state)

        value = parse_answer(raw_answer)  # invalid input never reaches storage
        problem = state.problem
        attempt = Attempt(
            session_id=session_id,
            problem_id=problem.id,
            try_number=state.try_number,
            submitted_answer=value,
            correct=(value == problem.answer),
        )
        try:
            self._repo.add_attempt(attempt)
        except DuplicateAttempt:
            # Two requests raced past the check above; storage said the first one won.
            raise StaleSubmission(self.get_state(session_id)) from None

        outcome = _outcome_after(attempt.try_number, attempt.correct)
        finished = outcome is not None
        return SubmissionResult(
            problem=problem,
            try_number=attempt.try_number,
            submitted_answer=value,
            correct=attempt.correct,
            problem_complete=finished,
            outcome=outcome,
            revealed_answer=problem.answer if outcome is Outcome.MISSED_TWICE else None,
            session_complete=finished and state.problems_done + 1 == state.total,
        )

    # -- queries ----------------------------------------------------------

    def get_state(self, session_id: str) -> PracticeState:
        info, by_problem = self._load(session_id)
        total = len(info.problem_ids)
        done = 0
        for problem_id in info.problem_ids:
            tries = by_problem.get(problem_id, [])
            if outcome_for(tries) is not None:
                done += 1
                continue
            return PracticeState(
                session_id, False, self._bank[problem_id], len(tries) + 1, done, total
            )
        return PracticeState(session_id, True, None, None, done, total)

    def resumable_state(self, session_id: str | None) -> PracticeState | None:
        """US-04: where a returning learner should continue, or None if there is nothing to resume.

        The caller only knows *which* session to ask about. Whether it can be
        resumed (it exists and is unfinished) and where it stands are decided
        here, from stored attempts, the same way get_state always does.
        """
        if not session_id:
            return None
        try:
            state = self.get_state(session_id)
        except UnknownSession:
            return None
        return None if state.complete else state

    def get_record(self, session_id: str) -> SessionRecord:
        """What an adult (or a test) reads back later: every problem and how each ended."""
        info, by_problem = self._load(session_id)
        rows = tuple(
            ProblemRecord(
                problem=self._bank[pid],
                attempts=tuple(by_problem.get(pid, [])),
                outcome=outcome_for(by_problem.get(pid, [])),
            )
            for pid in info.problem_ids
        )
        return SessionRecord(session_id, info.learner_id, rows)

    # -- helpers ----------------------------------------------------------

    def _load(self, session_id: str) -> tuple[SessionInfo, dict[str, list[Attempt]]]:
        info = self._repo.get_session(session_id)
        if info is None:
            raise UnknownSession(session_id)
        by_problem: dict[str, list[Attempt]] = {}
        for attempt in self._repo.list_attempts(session_id):
            by_problem.setdefault(attempt.problem_id, []).append(attempt)
        return info, by_problem
