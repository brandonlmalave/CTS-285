# DataMan — Module 5 Flask slice

The product slice from Module 4 (**US-01** feedback + **US-02** record practice activity), moved into Flask. Nothing else from the backlog is built here.

## Run it (Codespaces or local)

```bash
cd m5-flask
python -m pip install -r requirements.txt
flask --app app run          # Codespaces offers to open forwarded port 5000
python -m pytest             # 57 tests
```

Learner path: open `/`, press **Start practice**, answer five problems (two tries each), then **See your record**. The same record is available as JSON at `/sessions/<id>/record.json`.

## Where things are

| Responsibility | File | Knows about Flask? | Knows about SQL? |
|---|---|---|---|
| Flask entry point and routes | `app.py` | yes | no |
| Two-attempt rule, state, record | `dataman/logic.py` | **no** | **no** |
| Data/state boundary (SQLite) | `dataman/repository.py` | no | yes |
| Types and errors | `dataman/models.py` | no | no |
| Problem bank (P1–P5 from the M4 lab) | `dataman/problems.py` | no | no |
| Pages | `templates/` | — | — |

The boundary is the `AttemptRepository` interface at the top of `dataman/logic.py`. The logic tests run against an in-memory implementation **and** the SQLite one.

## Routes

| Method + path | Purpose |
|---|---|
| `POST /sessions` | start a 5-problem session, redirect to practice |
| `GET /sessions/<id>/practice` | show the current problem and try (derived from stored attempts) |
| `POST /sessions/<id>/answer` | check and record one answer, render feedback (400 invalid input, 409 stale/double submit) |
| `GET /sessions/<id>/record` and `.json` | list every problem in the session and how each ended |

## Traceability

| Acceptance criterion (docs/product.backlog.md) | Implemented in | Tested in |
|---|---|---|
| US-01 AC1: submitting an answer shows correct/incorrect | `logic.submit_answer`, `practice.html` | `test_flask_flow.py::test_correct_answer_gets_feedback` |
| US-01 AC2: feedback appears before the next problem | `practice.html` (feedback first, "Next problem" link) | `test_flask_flow.py::test_feedback_appears_before_the_next_problem` |
| US-02 AC1: a submitted answer and whether it was correct are recorded | `SqliteRepository.add_attempt` | `test_logic.py::test_every_submission_is_recorded_with_correctness`, `test_flask_flow.py::test_full_path_record_lists_all_five_problems_with_results` |
| US-02 AC2: a 5-problem session lists all 5 problems and a result for each | `logic.get_record`, `/record` | `test_logic.py::test_five_problem_session_record_lists_all_five_with_results`, `test_flask_flow.py::test_full_path_record_lists_all_five_problems_with_results` |
| M4 rule: first miss hides the answer, second miss reveals it | `logic._outcome_after` | `test_first_miss_hides_answer_and_offers_a_second_try`, `test_second_miss_reveals_the_answer` |
| M4 rule: first-try / second-try / missed-twice stay distinguishable | `models.Outcome`, `attempts.try_number` | `test_five_problem_session_record_lists_all_five_with_results` |
| M4 rule: interruption does not erase evidence | state derived from storage | `test_session_resumes_exactly_after_the_app_restarts`, `test_attempts_survive_a_brand_new_repository_on_the_same_file` |

## Not built, on purpose

- **Learner and adult identification (Q-01).** Every session belongs to the placeholder learner `anonymous`, and anyone with a session URL can read its record. There is no login.
- US-03 (autosave), US-04 (resume across visits), US-05 (adult review) — still Refine/Defer in the backlog.
- CSRF protection and any production settings. This is a coursework prototype.
- A snapshot of each problem's prompt and answer in the database (see `docs/decisions/m5-implementation-finding.md`).
