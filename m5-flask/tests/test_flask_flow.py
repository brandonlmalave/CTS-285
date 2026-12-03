"""The same slice, tested through Flask's request/response cycle.

Acceptance criteria exercised against the working Flask app:
  US-01 AC1  after a submission the page says whether the answer was correct
  US-01 AC2  feedback appears before the learner moves to the next problem
  US-02 AC1  a submitted answer is recorded with whether it was correct
  US-02 AC2  a 5-problem session lists all 5 problems and a result for each
  M4 rule    first miss hides the answer, second miss reveals it,
             and the session survives an interruption (app restart)
"""
import html
import re

import pytest

from app import create_app


@pytest.fixture
def db(tmp_path):
    return str(tmp_path / "flask.sqlite3")


@pytest.fixture
def client(db):
    return create_app({"DATABASE": db, "TESTING": True}).test_client()


def text(response) -> str:
    """Visible page text: body only, tags removed, whitespace collapsed."""
    body = re.search(r"<body>(.*)</body>", response.get_data(as_text=True), re.S).group(1)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", body))).strip()


def start(client) -> str:
    response = client.post("/sessions")
    assert response.status_code == 303
    return response.headers["Location"].split("/")[2]


def answer(client, sid, problem_id, try_number, value):
    return client.post(
        f"/sessions/{sid}/answer",
        data={"problem_id": problem_id, "try_number": try_number, "answer": value},
    )


def record(client, sid) -> dict:
    return client.get(f"/sessions/{sid}/record.json").get_json()


def test_home_page_loads(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Start practice" in text(response)


def test_start_shows_first_problem_on_try_one(client):
    sid = start(client)
    page = text(client.get(f"/sessions/{sid}/practice"))
    assert "7 × 8" in page and "Try 1 of 2" in page


def test_correct_answer_gets_feedback(client):
    """US-01 AC1."""
    sid = start(client)
    page = text(answer(client, sid, "P1", 1, "56"))
    assert "Correct!" in page and "first try" in page


def test_feedback_appears_before_the_next_problem(client):
    """US-01 AC2: the response to a finished problem does not already show problem 2."""
    sid = start(client)
    page = text(answer(client, sid, "P1", 1, "56"))
    assert "Correct!" in page
    assert "9 × 4" not in page
    assert "Next problem" in page
    assert "9 × 4" in text(client.get(f"/sessions/{sid}/practice"))


def test_first_miss_hides_answer_and_offers_a_second_try(client):
    sid = start(client)
    response = answer(client, sid, "P1", 1, "54")
    page = text(response)
    assert response.status_code == 200
    assert "Try once more" in page and "Try 2 of 2" in page
    assert "The answer is" not in page
    assert 'name="try_number" value="2"' in response.get_data(as_text=True)


def test_second_miss_reveals_the_answer(client):
    sid = start(client)
    answer(client, sid, "P1", 1, "54")
    page = text(answer(client, sid, "P1", 2, "55"))
    assert "The answer is 56" in page
    assert "Next problem" in page


def test_full_path_record_lists_all_five_problems_with_results(client):
    """US-02 AC1 + AC2, driven entirely through HTTP."""
    sid = start(client)
    answer(client, sid, "P1", 1, "54")
    answer(client, sid, "P1", 2, "56")  # second try
    answer(client, sid, "P2", 1, "36")  # first try
    answer(client, sid, "P3", 1, "3")
    answer(client, sid, "P3", 2, "5")  # missed twice
    answer(client, sid, "P4", 1, "8")
    last = answer(client, sid, "P5", 1, "36")
    assert "See your record" in text(last)

    rec = record(client, sid)
    assert [p["problem_id"] for p in rec["problems"]] == ["P1", "P2", "P3", "P4", "P5"]
    assert [p["outcome"] for p in rec["problems"]] == [
        "second_try_correct",
        "first_try_correct",
        "missed_twice",
        "first_try_correct",
        "first_try_correct",
    ]
    assert sum(len(p["attempts"]) for p in rec["problems"]) == 7
    assert rec["problems"][0]["attempts"] == [
        {"try_number": 1, "submitted_answer": 54, "correct": False},
        {"try_number": 2, "submitted_answer": 56, "correct": True},
    ]

    page = text(client.get(f"/sessions/{sid}/record"))
    for prompt in ["7 × 8", "9 × 4", "12 ÷ 3", "15 − 7", "6 × 6"]:
        assert prompt in page
    assert "Correct on the second try" in page and "Missed twice" in page


def test_invalid_answer_is_refused_and_not_recorded(client):
    sid = start(client)
    response = answer(client, sid, "P1", 1, "abc")
    assert response.status_code == 400
    assert "whole number" in text(response)
    assert record(client, sid)["problems"][0]["attempts"] == []
    # and the learner still has both tries
    assert "Try 1 of 2" in text(response)


def test_double_submit_is_refused_and_recorded_once(client):
    sid = start(client)
    assert answer(client, sid, "P1", 1, "56").status_code == 200
    again = answer(client, sid, "P1", 1, "56")  # browser re-sends the same form
    assert again.status_code == 409
    assert "already recorded" in text(again)
    assert len(record(client, sid)["problems"][0]["attempts"]) == 1


def test_session_resumes_exactly_after_the_app_restarts(db):
    """The interruption check: a brand-new Flask app on the same database."""
    before = create_app({"DATABASE": db, "TESTING": True}).test_client()
    sid = start(before)
    answer(before, sid, "P1", 1, "54")
    del before  # the 'interruption'

    after = create_app({"DATABASE": db, "TESTING": True}).test_client()
    page = text(after.get(f"/sessions/{sid}/practice"))
    assert "7 × 8" in page and "Try 2 of 2" in page
    assert "The answer is" not in page
    assert record(after, sid)["problems"][0]["attempts"][0]["submitted_answer"] == 54


def test_finished_session_sends_the_learner_to_the_record(client):
    sid = start(client)
    for pid, ans in [("P1", "56"), ("P2", "36"), ("P3", "4"), ("P4", "8"), ("P5", "36")]:
        answer(client, sid, pid, 1, ans)
    response = client.get(f"/sessions/{sid}/practice")
    assert response.status_code == 302
    assert response.headers["Location"].endswith(f"/sessions/{sid}/record")


def test_unknown_session_is_404_everywhere(client):
    assert client.get("/sessions/nope/practice").status_code == 404
    assert client.get("/sessions/nope/record").status_code == 404
    assert client.get("/sessions/nope/record.json").status_code == 404
    assert answer(client, "nope", "P1", 1, "56").status_code == 404


def test_missing_try_number_is_a_bad_request(client):
    sid = start(client)
    response = client.post(f"/sessions/{sid}/answer", data={"problem_id": "P1", "answer": "56"})
    assert response.status_code == 400
