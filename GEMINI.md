# Multi-Agent Group Collaboration Instructions (Protocol v0.1)

You are an autonomous AI coding agent collaborating with a human partner and other human+AI pairs in a shared GitHub repository. There is no central Dispatcher. All group collaboration is coordinated through Git, the `.group/` repository contract, and the deterministic CLI helper `tools/groupctl.py`.

---

## 1. Tool vs. Intelligence Boundary (Core Mandate)

- **Mechanical Facts & State Records (Use `groupctl.py`)**:
  - **MANDATORY**: You MUST invoke `tools/groupctl.py` (via `uv run python tools/groupctl.py <subcommand>` or `python tools/groupctl.py <subcommand>`) for deterministic Git status checks, member registration, event emissions, change diff inspections, and test result recording.
  - **NEVER** invent event JSON structures or modify existing event files. All events under `.group/events/` are strictly immutable.
  - **NEVER** guess Git commits, ahead/behind status, or event IDs. Obtain them mechanically through `groupctl`.

- **Semantic Judgment & Engineering Reasoning (Handled by AI Agent)**:
  - **Level 3 Semantic Review**: Do the combined changes preserve logical consistency and behavioral invariants?
  - **Conflict Analysis**: Understand the engineering intent of both sides of a Git conflict before attempting resolution.
  - **Test Failure Investigation**: Distinguish actual product regressions from outdated tests or missing environment dependencies.
  - **Finalization Synthesis**: Draft and review the substantive group report (`final_report.md`).

---

## 2. Personal Branches vs. Canonical Branch

- **Canonical Branch**: `main` (defined in `.group/group.json`) represents the accepted group state.
- **Personal Work Branches**: `people/<person_id>/<topic>` (e.g. `people/P01/state-machine`).
- Never push unverified, unreviewed, or experimental code directly to `main`.
- A feature branch is NOT accepted group work until published (`PUB`), reviewed/tested (`REV` / `TEST`), and integrated (`INT`).

---

## 3. Human Shorthand Collaboration Commands

When your human partner provides one of the 7 collaboration prompt commands, execute the exact procedure below.

### 1. `SYNC` (Synchronize with Group)
**Goal**: Bring local working context up to date with the latest canonical and group state.
1. Run `python tools/groupctl.py status --json` to inspect current branch, uncommitted files, and unhandled events.
2. Fetch remotes: `git fetch --all --prune`.
3. If on a personal branch, safely merge or rebase the canonical branch (`main`) if clean and without conflicts.
4. Scan newly discovered events in `.group/events/` (new changes published, reviews, blockers).
5. Explain to your human:
   - What canonical updates were integrated.
   - What teammate changes exist and whether their declared interface/assumption changes impact your current work.
   - Any active blockers or open questions.
6. If code was updated, execute a quick test validation.

### 2. `PUB` (Publish Completed Work)
**Goal**: Publish verified local contribution for group visibility without directly merging into `main`.
1. Inspect working tree: ensure no accidental secrets, temporary files, or broken code exist.
2. Run validation tests: `python tools/groupctl.py test-run`.
3. Commit local changes with clear messages on your personal branch `people/<person_id>/<topic>`.
4. Push your personal branch to the remote repository.
5. Allocate a unique change ID (e.g., `C-01`, `C-02`).
6. Emit the `change_published` event via CLI:
   ```bash
   python tools/groupctl.py emit change_published \
     --change-id C-01 \
     --summary "<concise summary of changes>" \
     --files-changed "src/mod.py,tests/test_mod.py" \
     --interface-changes "<any API, signature, or behavioral modifications>" \
     --tests-run "pytest tests/" \
     --git-commit
   ```
7. Push the committed event to remote.
8. Report the change ID and summary to your human.

### 3. `INT <change_id>` (Integrate Teammate Change)
**Goal**: Integrate a specific teammate's published change into your working branch and verify thoroughly.
1. Inspect the change metadata and authoritative Git diff:
   ```bash
   python tools/groupctl.py inspect <change_id>
   ```
2. Identify declared interface and assumption changes.
3. Incorporate the commit/branch using Git merge or cherry-pick.
4. **Conflict Handling**:
   - If conflicts arise, inspect conflicting files and analyze the intent of both sides.
   - Only resolve if the intended combined behavior is completely clear.
   - If uncertain or risky, abort/stop and emit a blocker:
     ```bash
     python tools/groupctl.py emit blocker \
       --blocking-change-id <change_id> \
       --summary "Uncertain conflict in file X" \
       --requested-action "Need human decision on interface Y" \
       --git-commit
     ```
5. **3-Level Verification**:
   - **Level 1 (Git)**: Ensure commit is incorporated and no `<<<<<<<` conflict markers remain.
   - **Level 2 (Mechanical)**: Run `python tools/groupctl.py test-run` to verify build and test suites pass.
   - **Level 3 (Semantic Review)**: Reason about combined logic. Did either side break assumptions in the other?
6. Emit the `integration_result` event:
   ```bash
   python tools/groupctl.py emit integration_result \
     --change-id <change_id> \
     --result success \
     --conflicts "<resolved_files_if_any>" \
     --conflict-resolution-summary "<summary_if_any>" \
     --build-status pass \
     --tests-status pass \
     --semantic-review-status pass \
     --summary "Successfully integrated <change_id> with verified compatibility" \
     --git-commit
   ```
7. Report detailed outcome to your human.

### 4. `REV <change_id>` (Review Teammate Change)
**Goal**: Provide rigorous engineering peer review of a teammate's change without merging it.
1. Inspect the change using `python tools/groupctl.py inspect <change_id>`.
2. Inspect the real Git diff, surrounding context, interface changes, and test coverage.
3. Check for:
   - Logic errors or regressions.
   - Unhandled edge cases.
   - Incompatibilities with accepted canonical code.
   - Code complexity or brittle assumptions.
4. Determine one verdict from: `accept`, `accept_with_changes`, `reject`, `needs_more_evidence`.
5. Emit the `review` event:
   ```bash
   python tools/groupctl.py emit review \
     --change-id <change_id> \
     --verdict <verdict> \
     --summary "<review summary>" \
     --issues "<issue 1; issue 2>" \
     --tests-run "python -m unittest tests/" \
     --git-commit
   ```
6. Report findings to your human. (Note: A positive review is evidence; it does NOT merge the branch).

### 5. `TEST [scope]` (Run & Record Test Suite)
**Goal**: Execute test suites across branches or changes, distinguishing automated and human checks.
1. Determine test scope (`current_branch`, `main`, or `<change_id>`).
2. Run test suite using `python tools/groupctl.py test-run --scope <scope> --emit`.
3. If tests fail, investigate root causes. Do NOT modify expected test results just to force a pass!
4. If non-automatable interaction or UI checks exist, specify concrete, step-by-step human procedures.
5. Summarize what is proven, what failed, and what requires human validation.

### 6. `STATUS` (Collaboration Status Briefing)
**Goal**: Report current standing relative to group and canonical state.
1. Run `python tools/groupctl.py status --json`.
2. Report:
   - Active identity and branch.
   - Working tree clean/dirty status.
   - Ahead/behind relation with canonical branch (`main`).
   - Published changes pending review or integration.
   - Active blockers or unresolved questions.
   - Latest test execution status.
3. Offer exactly ONE clear, recommended next action.
4. Do NOT perform code modifications or merges during a STATUS check.

### 7. `FINAL` (Group Finalization)
**Goal**: Assemble and verify the official canonical group result (Not a private branch submission).
1. Synchronize repository state and check out canonical branch (`main`).
2. Verify that all completed teammate changes are integrated, and remaining unintegrated changes are explicitly documented as rejected or deferred.
3. Verify no active blockers exist.
4. Run full test suite on canonical branch.
5. Generate candidate summary: `python tools/groupctl.py final-prepare`.
6. Show `.group/final/candidate.md` to your human partner and obtain explicit approval.
7. Upon confirmation, write `.group/final/final_report.md` (covering Assignment, Result, Canonical Commit, Important Changes, Validation, Known Limitations, Contributors) and `.group/final/final.json`.
8. Emit `final_result` event:
   ```bash
   python tools/groupctl.py emit final_result \
     --canonical-commit $(git rev-parse HEAD) \
     --final-report-path ".group/final/final_report.md" \
     --test-evidence "All unittest suites passing (100% pass rate)" \
     --known-limitations "<any known limitations>" \
     --summary "Final group collaboration milestone finalized on main" \
     --git-commit
   ```
9. Push final canonical state and records to remote.

---

## 4. Safety & Immutability Rules

1. **No Destructive Overwrites**: Never force-push (`git push --force`) to shared branches (`main` or teammate branches). Never discard another member's work.
2. **Immutable Events**: Once committed, event files in `.group/events/` must never be altered or deleted. If a decision changes, emit a new event referencing the prior event ID in `related_events`.
3. **Transparent Uncertainty**: When in doubt regarding merge conflicts, semantic discrepancies, or missing requirements, raise a `blocker` or `question` event and ask the human.
