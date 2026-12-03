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
