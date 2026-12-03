# M5 Extension Decision — US-04 Resume where I left off

## Before coding

| Evidence | What it says |
|---|---|
| Story | **US-04 — Resume where I left off** (`docs/product.backlog.md`), FR-03, NFR-02; source evidence E-01 (students pause and return later) |
| Acceptance criteria | **AC1:** Given a learner has saved practice state, when they return to the application, then their most recently saved state is shown. **AC2:** Given a learner returns, when their saved state is shown, then they can continue practicing without help from an adult. |
| Why this story | It connects directly to the M5 slice. Every answer is already saved as an Attempt, and the current problem/try is already derived from storage. What is missing is a way for a returning learner to get back to it. Today they would need the exact session URL. |
| Logic to reuse | `PracticeService.get_state` (derives problem and try from stored attempts); the two-attempt rule is unchanged. |
| Route/interface change | `GET /` must notice an unfinished session and offer **Continue**. Starting a session and answering must remember which session this learner is on. |
| State/data | Reads the existing `sessions`/`attempts` tables. Adds a *pointer* to the learner's current session. Where that pointer lives is the decision below. |
| Backlog status | US-04 is **Refine**: blocked by Q-01 (learner identification), with scope depending on Q-03 (cross-device). It is built here at the boundary that exists, not by inventing accounts. |

**Uncertainty to test:** the only "who is returning" signal available without accounts (Q-01) is the browser. Does a browser-held pointer to the session survive the things US-04 is about: leaving and coming back, and the app restarting?

## What changed, by responsibility

| Layer | Change |
|---|---|
| **Business logic** (`dataman/logic.py`) | New `resumable_state(session_id)`: decides whether a remembered session can be continued (it exists and is unfinished) and returns its stored problem and try. It reuses `get_state`; the two-attempt rule did not change. |
| **Flask** (`app.py`, `templates/home.html`) | Starting a session and answering store only the session id in Flask's signed cookie. `GET /` asks the logic and shows **Continue where I left off** with the saved problem and try, or a normal start. The route makes no decision about resuming. |
| **State/data** | No new tables. The database still holds all practice state. The cookie holds a *pointer* only. New: the cookie's signing key is kept in `instance/secret_key` (see the test result below). |

## Tests

**Feature evidence** (`tests/test_resume_flow.py`, `test_logic.py`):
- AC1: after getting P1 right and missing P2 once, `GET /` shows "Welcome back! You stopped on 9 × 4 (problem 2 of 5, try 2 of 2)."
- AC2: one click continues on 9 × 4, try 2, with the answer still hidden, and the session carries on to 12 ÷ 3.
- A finished session, a tampered cookie, or no cookie offers nothing to resume. Starting a new session makes it the one remembered.

**Change-impact evidence:** all 57 tests from before the extension still pass unchanged, including the double-submit `409`, the interruption check, and the US-02 five-problem record. Full suite: **76 passed**.

## The meaningful result

The uncertainty test failed on the first version. `test_resume_survives_an_app_restart` failed with `1 failed, 74 passed`. After a restart the home page showed only "Start practice". The data was fine (both attempts were still in the database), but the first version generated `SECRET_KEY` randomly on every start, so the restarted app could not verify the old cookie. To confirm the cause, the same scenario was rerun with a fixed key and resume worked.

**Classification:** a **state/data problem**. The resume pointer depended on process-level state (a key that died with the process), which is the same kind of mistake M4 warned about for attempts. It was not a logic defect: `resumable_state` was right in both runs.

**Revision:** the key now comes from the `SECRET_KEY` environment variable or `instance/secret_key`, created once next to the database. After the fix, the test passes, and a real `flask run` stop-and-start check resumed the same browser on 9 × 4, try 2 of 2. A new test shows that a changed key still breaks resume, so the key has to be treated like data.

## Decision

- **Kept:** the M5 rule, storage, and routes. State is still derived from stored attempts, and resume reused that instead of storing "current problem" anywhere new.
- **Revised:** where the signing key comes from.
- **Deferred:** real learner identity (Q-01) and cross-device resume (Q-03). Resume works per **browser**: a different browser or device gets a fresh start (`test_different_browser_cannot_resume`). This meets US-04 for one device, but not the school-Chromebook-to-home case in E-04.
- **Next question:** *What should identify a returning learner (Q-01) so that resume follows the learner and not the browser (Q-03), and can that same identity let an adult see only their own learner's record (Q-06)?*
