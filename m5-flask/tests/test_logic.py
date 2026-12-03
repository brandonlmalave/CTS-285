"""Business-logic tests. No Flask is imported anywhere in this file.

Acceptance criteria exercised (from docs/product.backlog.md):
  US-02 AC1  a submitted answer is recorded with whether it was correct
  US-02 AC2  a 5-problem session lists all 5 problems and a result for each
  M4 rule    first wrong keeps the answer hidden, second wrong reveals it,
             and first-try / second-try / missed-twice stay distinguishable
"""
import pytest

from dataman.models import (
    InvalidAnswer,
    Outcome,
    SessionComplete,
    StaleSubmission,
    UnknownSession,
)

RIGHT = {"P1": "56", "P2": "36", "P3": "4", "P4": "8", "P5": "36"}


def test_first_try_correct(service):
    sid = service.start_session()
    result = service.submit_answer(sid, "P1", 1, "56")
    assert result.correct and result.problem_complete
    assert result.outcome is Outcome.FIRST_TRY_CORRECT
    assert result.revealed_answer is None


def test_first_miss_keeps_answer_hidden_and_allows_second_try(service):
    sid = service.start_session()
    result = service.submit_answer(sid, "P1", 1, "54")
    assert not result.correct and not result.problem_complete
    assert result.outcome is None
    assert result.revealed_answer is None
    state = service.get_state(sid)
    assert (state.problem.id, state.try_number) == ("P1", 2)


def test_second_try_correct_is_distinct_from_first_try(service):
    sid = service.start_session()
    service.submit_answer(sid, "P1", 1, "54")
    result = service.submit_answer(sid, "P1", 2, "56")
    assert result.outcome is Outcome.SECOND_TRY_CORRECT
    assert result.problem_complete


def test_second_miss_reveals_answer_and_moves_on(service):
    sid = service.start_session()
    service.submit_answer(sid, "P1", 1, "54")
    result = service.submit_answer(sid, "P1", 2, "55")
    assert result.outcome is Outcome.MISSED_TWICE
    assert result.revealed_answer == 56
    assert service.get_state(sid).problem.id == "P2"


def test_every_submission_is_recorded_with_correctness(service, repo):
    """US-02 AC1."""
    sid = service.start_session()
    service.submit_answer(sid, "P1", 1, "54")
    service.submit_answer(sid, "P1", 2, "56")
    attempts = repo.list_attempts(sid)
    assert [(a.problem_id, a.try_number, a.submitted_answer, a.correct) for a in attempts] == [
        ("P1", 1, 54, False),
        ("P1", 2, 56, True),
    ]


def test_five_problem_session_record_lists_all_five_with_results(service):
    """US-02 AC2, with all three outcomes present so they must be told apart."""
    sid = service.start_session()
    service.submit_answer(sid, "P1", 1, RIGHT["P1"])  # first try
    service.submit_answer(sid, "P2", 1, "35")
    service.submit_answer(sid, "P2", 2, RIGHT["P2"])  # second try
    service.submit_answer(sid, "P3", 1, "3")
    service.submit_answer(sid, "P3", 2, "5")  # missed twice
    service.submit_answer(sid, "P4", 1, RIGHT["P4"])
    last = service.submit_answer(sid, "P5", 1, RIGHT["P5"])
    assert last.session_complete

    record = service.get_record(sid)
    assert [r.problem.id for r in record.problems] == ["P1", "P2", "P3", "P4", "P5"]
    assert [r.outcome for r in record.problems] == [
        Outcome.FIRST_TRY_CORRECT,
        Outcome.SECOND_TRY_CORRECT,
        Outcome.MISSED_TWICE,
        Outcome.FIRST_TRY_CORRECT,
        Outcome.FIRST_TRY_CORRECT,
    ]
    assert [len(r.attempts) for r in record.problems] == [1, 2, 2, 1, 1]


@pytest.mark.parametrize("bad", ["", "   ", "abc", "5.5", "1e3", "٣", "1234567", None])
def test_invalid_answer_does_not_consume_an_attempt(service, repo, bad):
    sid = service.start_session()
    with pytest.raises(InvalidAnswer):
        service.submit_answer(sid, "P1", 1, bad)
    assert repo.list_attempts(sid) == []
    state = service.get_state(sid)
    assert (state.problem.id, state.try_number) == ("P1", 1)


def test_double_submit_is_rejected_and_not_recorded_twice(service, repo):
    sid = service.start_session()
    service.submit_answer(sid, "P1", 1, "56")
    with pytest.raises(StaleSubmission) as caught:
        service.submit_answer(sid, "P1", 1, "56")  # same form sent again
    assert caught.value.state.problem.id == "P2"
    assert len(repo.list_attempts(sid)) == 1


class _RacingRepository:
    """Wraps a repository so a 'second request' stores the same try just before ours does."""

    def __init__(self, inner):
        self._inner = inner
        self._raced = False

    def __getattr__(self, name):
        return getattr(self._inner, name)

    def add_attempt(self, attempt):
        if not self._raced:
            self._raced = True
            self._inner.add_attempt(attempt)  # the other request wins the race
        self._inner.add_attempt(attempt)  # ours now hits the duplicate guard


def test_losing_a_race_is_reported_as_stale_not_recorded_twice(repo):
    """Two requests can both pass the state check; storage must break the tie."""
    from dataman.logic import PracticeService

    service = PracticeService(_RacingRepository(repo))
    sid = service.start_session()
    with pytest.raises(StaleSubmission):
        service.submit_answer(sid, "P1", 1, "56")
    assert len(repo.list_attempts(sid)) == 1


def test_submitting_a_later_problem_out_of_order_is_rejected(service):
    sid = service.start_session()
    with pytest.raises(StaleSubmission):
        service.submit_answer(sid, "P3", 1, "4")


def test_submit_after_session_complete_is_rejected(service):
    sid = service.start_session()
    for pid, ans in RIGHT.items():
        service.submit_answer(sid, pid, 1, ans)
    with pytest.raises(SessionComplete):
        service.submit_answer(sid, "P1", 1, "56")


def test_unknown_session(service):
    with pytest.raises(UnknownSession):
        service.get_state("nope")


def test_state_is_derived_from_storage_not_held_in_the_service(repo):
    """A brand-new service on the same storage resumes exactly where the old one stopped."""
    from dataman.logic import PracticeService

    first = PracticeService(repo)
    sid = first.start_session()
    first.submit_answer(sid, "P1", 1, "54")
    del first  # the 'interruption'

    second = PracticeService(repo)
    state = second.get_state(sid)
    assert (state.problem.id, state.try_number) == ("P1", 2)


# -- US-04 resume ------------------------------------------------------------


def test_resume_returns_the_saved_problem_and_try(service):
    """US-04 AC1 at the logic level: the stored state is what comes back."""
    sid = service.start_session()
    service.submit_answer(sid, "P1", 1, "56")
    service.submit_answer(sid, "P2", 1, "35")
    state = service.resumable_state(sid)
    assert (state.problem.id, state.try_number, state.problems_done) == ("P2", 2, 1)


@pytest.mark.parametrize("pointer", [None, "", "no-such-session"])
def test_nothing_to_resume_without_a_valid_session(service, pointer):
    assert service.resumable_state(pointer) is None


def test_finished_session_is_not_offered_for_resume(service):
    sid = service.start_session()
    for pid, ans in RIGHT.items():
        service.submit_answer(sid, pid, 1, ans)
    assert service.resumable_state(sid) is None
