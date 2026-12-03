"""Plain data types and errors shared by the business logic and the data boundary.

Nothing in this file knows about Flask or SQLite.
"""
from dataclasses import dataclass
from enum import Enum

# Q-01 (learner identification) is still open in the backlog, so every session
# belongs to this placeholder learner. The column exists so the schema does not
# have to change when Q-01 is answered.
ANONYMOUS_LEARNER = "anonymous"


class Outcome(str, Enum):
    """How a finished problem ended. M4 required these three to stay distinguishable."""

    FIRST_TRY_CORRECT = "first_try_correct"
    SECOND_TRY_CORRECT = "second_try_correct"
    MISSED_TWICE = "missed_twice"


@dataclass(frozen=True)
class Problem:
    id: str
    prompt: str
    answer: int


@dataclass(frozen=True)
class Attempt:
    """One submitted answer. This is the unit US-02 records (M4: Attempt with try_number)."""

    session_id: str
    problem_id: str
    try_number: int
    submitted_answer: int
    correct: bool


@dataclass(frozen=True)
class SessionInfo:
    session_id: str
    learner_id: str
    problem_ids: tuple[str, ...]


@dataclass(frozen=True)
class PracticeState:
    """Where a session is right now. Always derived from stored attempts, never held in memory."""

    session_id: str
    complete: bool
    problem: Problem | None
    try_number: int | None
    problems_done: int
    total: int


@dataclass(frozen=True)
class SubmissionResult:
    """What the interface needs to render feedback after one submission."""

    problem: Problem
    try_number: int
    submitted_answer: int
    correct: bool
    problem_complete: bool
    outcome: Outcome | None  # None while a second try is still available
    revealed_answer: int | None  # only set after the second miss
    session_complete: bool


@dataclass(frozen=True)
class ProblemRecord:
    problem: Problem
    attempts: tuple[Attempt, ...]
    outcome: Outcome | None  # None = not finished (or not attempted)


@dataclass(frozen=True)
class SessionRecord:
    session_id: str
    learner_id: str
    problems: tuple[ProblemRecord, ...]


class DataManError(Exception):
    """Base class for errors the interface is expected to translate for the learner."""


class UnknownSession(DataManError):
    pass


class SessionComplete(DataManError):
    pass


class InvalidAnswer(DataManError):
    """The input was not a usable answer. It does not consume an attempt."""


class StaleSubmission(DataManError):
    """The submission does not match where the session is now (double submit, old tab)."""

    def __init__(self, state: PracticeState):
        super().__init__("This answer does not match the current problem or try.")
        self.state = state


class DuplicateAttempt(DataManError):
    """Raised by a repository when (session, problem, try_number) already exists."""
