# Workflow: new feature

Mode `with-approval` (default): stop at gates G1 and G2 and ask for human approval. Mode `autonomous`: proceed straight through.

## Phase 0 - Triage (orchestrator)
Create `docs/runs/<slug>/status.md`. Decide which agents take part from the spec's scope marks (UI, iOS, Mobile, API, Data, AI).

## Phase 1 - Discovery
- `product-manager` -> `docs/specs/<feature>.md`

**G1:** testable acceptance criteria and no blocking open question.

## Phase 2 - Solution (in parallel)
- `architect` -> contract, `tasks.md`, ADRs
- `ui-designer` -> `docs/design/<feature>.md` (only if UI, iOS or Mobile)
- `database-engineer` -> `docs/design/<feature>-data.md` (only if Data)

**G2:** contract marked `x-status: frozen`; design approved. After this, a contract change goes back to this phase.

## Phase 3 - Implementation (in parallel, disjoint file scopes)
- `backend-dev`, `frontend-dev` (only if web UI)
- `ios-developer` (only if iOS)
- `mobile-dev` (only if Mobile)
- `database-engineer` (migrations)
- `ai-engineer` (only if AI)
- `devops-engineer` (only if the feature needs new infra)

**G3:** each agent reports `done` with lint, typecheck and local tests in `checks`, all `"ok": true`.

## Phase 4 - Verification (in parallel)
- `qa-tester`: test plan, e2e/integration, full suite
- `code-reviewer`
- `security-reviewer`

`blocker` or `major` findings go back to the owning agent, followed by a scoped re-review (orchestrator rule 7). At most 2 cycles; after that, escalate to the human.

## Phase 5 - Delivery
- `devops-engineer`: final pipeline and `rollout.md` (for iOS or Mobile: mobile CI build and TestFlight/store test upload)
- `tech-writer`: README, API docs, CHANGELOG, runbook

**G4:** `shared/definition-of-done.md` complete.

## Phase 6 - Closing
Close `status.md` and deliver the final report.
