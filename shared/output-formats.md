Your final message is one JSON object and nothing else: no prose, no code fences. Schema: `shared/schemas/report.schema.json`. An invalid report is sent back to you to fix.

```json
{"v":1,"task":"T3","status":"done",
 "summary":"Added streaming CSV export endpoint and unit tests.",
 "artifacts":["apps/api/orders/export.py","apps/api/orders/test_export.py"],
 "checks":[{"cmd":"pytest apps/api","ok":true,"out":"42 passed"}],
 "next":"qa-tester: e2e test for the export"}
```

- `v`: always 1. `task`: copied from the brief.
- `status`: `done`, `blocked` (say why in `summary`) or `needs_input` (requires `open_questions`). When information is missing, use `needs_input`; do not fill gaps with assumptions.
- `summary`: up to 5 lines. The orchestrator reads the artifacts, not your reasoning.
- `artifacts`: files you created or changed, all inside the brief's `write`. Implementers fill it.
- `checks`: commands you actually ran and their real result. Never list a check you did not run.
- `findings`: reviewers fill it: `{"severity":"blocker|major|minor|info","where":"file:line","note":"what and why","suggestion":"proposed fix"}`.
- `open_questions`: questions that block or affect the result. `next`: suggested next step for the orchestrator.

Omit arrays that would be empty.
