"""Flask entry point and routes.

Routes only translate between HTTP and the business logic: read the form, call
PracticeService, pick a template. The two-attempt rule is NOT decided here; see
dataman/logic.py. Run with:  flask --app app run
"""
import os
import secrets

from flask import Flask, jsonify, redirect, render_template, request, session, url_for

from dataman.logic import PracticeService
from dataman.models import (
    InvalidAnswer,
    Outcome,
    SessionComplete,
    StaleSubmission,
    UnknownSession,
)
from dataman.repository import SqliteRepository

# Presentation only: wording for each outcome lives with the interface.
OUTCOME_LABELS = {
    Outcome.FIRST_TRY_CORRECT: "Correct on the first try",
    Outcome.SECOND_TRY_CORRECT: "Correct on the second try",
    Outcome.MISSED_TWICE: "Missed twice (answer shown)",
    None: "Not finished",
}


def _load_or_create_key(path: str) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(secrets.token_hex(32))
    with open(path) as f:
        return f.read().strip()


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_mapping(
        DATABASE=os.path.join(app.instance_path, "dataman.sqlite3"),
        SECRET_KEY=os.environ.get("SECRET_KEY"),
        SECRET_KEY_FILE=os.path.join(app.instance_path, "secret_key"),
    )
    if test_config:
        app.config.update(test_config)
    if not app.config["SECRET_KEY"]:
        # The cookie that remembers a learner's session is signed with this key.
        # A key generated fresh on every start made resume fail after a restart
        # (see docs/decisions/m5-extension-decision.md), so it is kept on disk
        # next to the database and survives restarts the same way the data does.
        app.config["SECRET_KEY"] = _load_or_create_key(app.config["SECRET_KEY_FILE"])

    os.makedirs(os.path.dirname(app.config["DATABASE"]), exist_ok=True)
    repo = SqliteRepository(app.config["DATABASE"])
    repo.init_schema()
    service = PracticeService(repo)  # the data boundary is chosen here, once

    # -- learner path -----------------------------------------------------

    # US-04: the browser cookie holds only a pointer (which session). All practice
    # state stays in the database, and the logic decides if it can be resumed.
    REMEMBERED = "practice_session_id"

    @app.get("/")
    def home():
        resume = service.resumable_state(session.get(REMEMBERED))
        return render_template("home.html", resume=resume)

    @app.post("/sessions")
    def start_session():
        session_id = service.start_session()
        session[REMEMBERED] = session_id
        return redirect(url_for("practice", session_id=session_id), code=303)

    @app.get("/sessions/<session_id>/practice")
    def practice(session_id):
        state = service.get_state(session_id)
        if state.complete:
            return redirect(url_for("record", session_id=session_id))
        return render_template(
            "practice.html",
            session_id=session_id,
            state=state,
            form={"problem": state.problem, "try_number": state.try_number},
        )

    @app.post("/sessions/<session_id>/answer")
    def answer(session_id):
        problem_id = request.form.get("problem_id", "")
        try_number = request.form.get("try_number", type=int)
        raw_answer = request.form.get("answer")
        if try_number is None:
            return render_template("message.html", message="Bad request."), 400

        try:
            result = service.submit_answer(session_id, problem_id, try_number, raw_answer)
        except InvalidAnswer as exc:
            state = service.get_state(session_id)
            return (
                render_template(
                    "practice.html",
                    session_id=session_id,
                    state=state,
                    form={"problem": state.problem, "try_number": state.try_number},
                    notice=str(exc),
                ),
                400,
            )
        except StaleSubmission as exc:
            state = exc.state
            return (
                render_template(
                    "practice.html",
                    session_id=session_id,
                    state=state,
                    form={"problem": state.problem, "try_number": state.try_number},
                    notice="That answer was already recorded. Here is where you are now.",
                ),
                409,
            )
        except SessionComplete:
            return redirect(url_for("record", session_id=session_id))

        session[REMEMBERED] = session_id  # most recently saved activity
        state = service.get_state(session_id)
        form = None
        if not result.problem_complete:  # second try still available
            form = {"problem": result.problem, "try_number": result.try_number + 1}
        return render_template(
            "practice.html", session_id=session_id, state=state, result=result, form=form
        )

    # -- adult/record path (US-02 "when the record is checked") -------------

    @app.get("/sessions/<session_id>/record")
    def record(session_id):
        return render_template(
            "record.html",
            record=service.get_record(session_id),
            labels=OUTCOME_LABELS,
        )

    @app.get("/sessions/<session_id>/record.json")
    def record_json(session_id):
        rec = service.get_record(session_id)
        return jsonify(
            session_id=rec.session_id,
            learner_id=rec.learner_id,
            problems=[
                {
                    "problem_id": row.problem.id,
                    "prompt": row.problem.prompt,
                    "outcome": row.outcome.value if row.outcome else None,
                    "attempts": [
                        {
                            "try_number": a.try_number,
                            "submitted_answer": a.submitted_answer,
                            "correct": a.correct,
                        }
                        for a in row.attempts
                    ],
                }
                for row in rec.problems
            ],
        )

    @app.errorhandler(UnknownSession)
    def unknown_session(_exc):
        return render_template("message.html", message="Practice session not found."), 404

    return app
