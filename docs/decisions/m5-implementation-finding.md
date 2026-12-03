# M5 Implementation Finding

**Slice:** US-01 (check an answer, get feedback) + US-02 (record practice activity), implemented in `m5-flask/`.
**Criterion tested against the running Flask app:** US-02 AC2 — *"Given a learner answers 5 problems in a session, when the record is checked, then it lists all 5 problems and the result for each."* Also tested: US-02 AC1 and US-01 AC1/AC2. The full criterion-to-test map is in `m5-flask/README.md`.

## Where the M4 work came from

No M4 prototype code was in the repository (`tree/main/m4-prototype` is a one-word placeholder), so nothing was ported. The logic was written from the M4 evidence record instead: Attempt records with `try_number`, the two-attempt rule in reusable business logic, a persistent session/attempt boundary, and a linking table rather than a CSV column.

## What was run

```bash
cd m5-flask
python -m pip install -r requirements.txt
python -m pytest                    # 57 passed (clean virtualenv, Flask 3.1.3)
flask --app app run                 # driven over HTTP with curl
```

Over HTTP the dev server returned: `303` on start, `200` for each valid answer, `400` for the answer `abc`, `409` when the same form was sent twice, `404` for an unknown session. The resulting `record.json` listed all five problems with these outcomes: P1 `second_try_correct`, P2 `first_try_correct`, P3 `missed_twice`, P4 `first_try_correct`, P5 `first_try_correct` (7 attempts in total). The behavior matched the acceptance criterion.

## What the Flask implementation confirmed

- **The rule survived the interface change.** `dataman/logic.py` imports neither Flask nor SQL, and `app.py` only reads the form, calls the service, and picks a template. No logic changed when the interface moved.
- **The boundary is real, not just a folder.** Every test in `test_logic.py` runs against both an in-memory repository and the SQLite one, so the rule does not depend on SQLite.
- **State derived from stored attempts survived an interruption.** A new Flask app on the same database file shows the learner on `7 × 8`, try 2 of 2, answer still hidden (`test_session_resumes_exactly_after_the_app_restarts`).
- **The three outcomes stayed distinguishable** in the record because attempts are stored one per try, which is the M4 revision.

## The finding: HTTP made "which try is this?" something the client claims

In the M4 lab the learner clicked through one flow once. In Flask the form that submitted try 1 can be sent again — browser reload, back button, two tabs. The logic cannot trust the page, so the form carries `problem_id` and `try_number`, and `submit_answer` checks them against stored state. A mismatch raises `StaleSubmission`, which the route answers with `409`.

The check was added while designing the route. To confirm it was necessary, it was removed on a scratch copy (not committed):

- Result: `5 failed, 52 passed`, including the Flask double-submit test. To repeat it, comment out the `if (problem_id, try_number) != ...: raise StaleSubmission(state)` lines in `submit_answer`, run `python -m pytest`, then restore them.
- Resending P1's form after P1 was already answered correctly produced this record:

  ```
  P1 7 × 8  first_try_correct  [(1, 56, True)]
  P2 9 × 4  None               [(1, 56, False)]
  ```

  The learner's correct answer to `7 × 8` was recorded again as a **wrong answer to `9 × 4`, a problem they had not seen.** An adult reviewing the record would see a miss that never happened. That defeats the purpose of US-02.

Classification: a **state/data problem**, caused by a **design assumption that no longer holds** (that a submission arrives exactly once). It was not a coding defect, because the lab design never had to consider it.

What changed because of it:

- The stale-submission check in `logic.submit_answer` and the `409` response.
- A database `UNIQUE (session_id, problem_id, try_number)` backstop for two requests that arrive together; `test_losing_a_race_is_reported_as_stale_not_recorded_twice` covers it. The schema deliberately does not hard-code "2 tries"; that stays in the business logic.

A second experiment confirmed the tests are sensitive: changing the rule to reveal the answer after the *first* miss (`if try_number >= 1` in `_outcome_after`) gave `17 failed, 40 passed`.

## Smaller things the new interface exposed

- **Free-text input.** The M4 lab used answer buttons, so an invalid answer could not happen. A Flask text box can send `abc`, `5.5`, or nothing. Decision: invalid input returns `400` and **does not use up a try**. Eight bad inputs are tested.
- **The session URL is the only access control.** Anyone with `/sessions/<id>/record` can read that record. This is not a coding defect; it is the open source question from M4 (Q-01 identification, Q-06 student data privacy) made concrete.

## Weak implementation choice found and not fixed

Sessions store only `problem_id`; the prompt and correct answer live in `dataman/problems.py`. Probing it directly:

```
removed problem  -> KeyError 'P3'          (would be a 500 in Flask)
edited P1 answer -> first_try_correct      (stored correct=True is kept)
```

Scoring history is safe because `correct` is stored at submit time. But a removed problem breaks old sessions, and old records would show whatever prompt is in the code today. The smallest fix is to copy each problem's prompt and answer into `session_problems` when the session starts. It was left out to keep this slice narrow.

## Next design question

M4 asked what must be saved per attempt and how the learner is identified. The first half is now answered by the working schema: `session_id, problem_id, try_number, submitted_answer, correct, created_at`. The second half is still open, and Flask made it sharper:

**If a parent or teacher must review a session later (US-05), how are they identified and allowed to see only their own learner's record, when today the session URL is the only thing protecting it (Q-01, Q-06)?**
