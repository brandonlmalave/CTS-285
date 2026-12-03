"""US-04 Resume where I left off, tested through Flask.

  US-04 AC1  returning to the app shows the most recently saved state
  US-04 AC2  the learner can continue from there without adult help
"""
import pytest

from app import create_app
from test_flask_flow import answer, start, text


@pytest.fixture
def db(tmp_path):
    return str(tmp_path / "resume.sqlite3")


def make_client(db, **config):
    key_file = db + ".secret_key"  # each test gets its own instance-style key file
    return create_app(
        {"DATABASE": db, "TESTING": True, "SECRET_KEY_FILE": key_file, **config}
    ).test_client()


def stop_on_p2_try_2(client) -> str:
    """Learner gets P1 right, misses P2 once, then leaves."""
    sid = start(client)
    answer(client, sid, "P1", 1, "56")
    answer(client, sid, "P2", 1, "35")
    return sid


def test_returning_learner_sees_saved_state(db):
    """US-04 AC1."""
    client = make_client(db)
    stop_on_p2_try_2(client)
    page = text(client.get("/"))
    assert "Welcome back" in page
    assert "9 × 4" in page and "problem 2 of 5" in page and "try 2 of 2" in page


def test_returning_learner_can_continue_without_help(db):
    """US-04 AC2: one click back in, answer still hidden, and the session carries on."""
    client = make_client(db)
    sid = stop_on_p2_try_2(client)
    practice = text(client.get(f"/sessions/{sid}/practice"))
    assert "9 × 4" in practice and "Try 2 of 2" in practice
    assert "The answer is" not in practice
    assert "Correct!" in text(answer(client, sid, "P2", 2, "36"))
    assert "12 ÷ 3" in text(client.get(f"/sessions/{sid}/practice"))


def test_continue_link_points_at_the_saved_session(db):
    client = make_client(db)
    sid = stop_on_p2_try_2(client)
    assert f'href="/sessions/{sid}/practice"' in client.get("/").get_data(as_text=True)


def test_most_recent_session_wins(db):
    client = make_client(db)
    stop_on_p2_try_2(client)
    newer = start(client)  # learner chose "start a new practice"
    answer(client, newer, "P1", 1, "54")
    page = text(client.get("/"))
    assert "7 × 8" in page and "try 2 of 2" in page


def test_finished_session_is_not_offered(db):
    client = make_client(db)
    sid = start(client)
    for pid, ans in [("P1", "56"), ("P2", "36"), ("P3", "4"), ("P4", "8"), ("P5", "36")]:
        answer(client, sid, pid, 1, ans)
    assert "Welcome back" not in text(client.get("/"))


def test_tampered_cookie_is_ignored_not_an_error(db):
    client = make_client(db)
    client.set_cookie("session", "not-a-signed-value")
    response = client.get("/")
    assert response.status_code == 200
    assert "Welcome back" not in text(response)


def test_different_browser_cannot_resume(db):
    """Documents the Q-01/Q-03 limit: the pointer belongs to a browser, not a learner."""
    stop_on_p2_try_2(make_client(db))
    assert "Welcome back" not in text(make_client(db).get("/"))


def test_resume_survives_an_app_restart(db):
    """The uncertainty: the same browser returns after the server restarted."""
    before = make_client(db)
    stop_on_p2_try_2(before)
    cookie = before.get_cookie("session").value

    after = make_client(db)  # new process, same database
    after.set_cookie("session", cookie)
    assert "Welcome back" in text(after.get("/"))


def test_resume_lost_if_the_signing_key_changes(db):
    """Why the key is stored: a different key makes every remembered session unreadable."""
    before = make_client(db, SECRET_KEY="key-one")
    stop_on_p2_try_2(before)
    after = make_client(db, SECRET_KEY="key-two")
    after.set_cookie("session", before.get_cookie("session").value)
    assert "Welcome back" not in text(after.get("/"))
