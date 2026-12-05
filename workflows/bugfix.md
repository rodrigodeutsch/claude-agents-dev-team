# Workflow: bug

This file is the single source of truth for which agents a bug uses and how many calls it takes. `agents/orchestrator/CLAUDE.md`, `README.md` and `evals/cases.yaml` refer to it instead of repeating counts.

Bug without a reproduction: call `debugger` once to find one from the code, logs and git history. If it returns `needs_input`, stop and ask the human for the steps.

## 1. Pick a tier

**Trivial** when ALL of these hold:
- One owning agent (`backend-dev`, `frontend-dev`, `ios-developer` or `mobile-dev`) and one module.
- Clear reproduction steps.
- No change to the API contract, the schema or data.
- Does not touch authentication, authorization or user input handling.

Otherwise it is **standard**. Record the tier and the reason in `docs/runs/<slug>/status.md`.

## 2a. Trivial: 3 calls

1. Owning agent: writes a unit test that reproduces the bug, confirms it fails, then fixes until it passes. Report the failing and passing runs. No refactoring beyond the bug.
2. `qa-tester` (one call, repro and regression together): confirms the new test fails on the base commit and passes on the fix, then runs the full suite.
3. `code-reviewer`.

If any agent finds the bug is not trivial (another owner, contract, data or security impact), switch to standard from the step it reached. Do not restart.

## 2b. Standard: 4 to 6 calls

0. `debugger`, only when the cause is unknown (you cannot name the module and owner from the report): returns the root cause at `file:line` and the owner. Skip it when the cause is clear.
1. `qa-tester`: writes the test that reproduces the bug and confirms it fails.
2. Owning agent (`backend-dev`, `frontend-dev`, `ios-developer` or `mobile-dev`; `database-engineer` if it is a data issue; the one `debugger` named, if it ran): fixes it, with the `debugger` finding in the brief's `findings`, until the test passes, without refactoring what is not part of the bug.
3. `qa-tester`: runs the full suite to check for regressions.
4. `code-reviewer`. Add `security-reviewer` in parallel if the code touches authentication, authorization or user input.

## 3. Both tiers

- `tech-writer`: CHANGELOG entry, only if the bug affected users. Adds one call.
- Fix loop: `blocker` or `major` findings go back to the owning agent (orchestrator rule 7).
