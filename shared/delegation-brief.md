Every delegation is one JSON object and nothing else: it is the whole `prompt` of the Agent call. Schema: `shared/schemas/brief.schema.json`. A hook rejects a brief that does not validate.

```json
{"v":1,"run":"csv-export","task":"T3","to":"backend-dev",
 "goal":"GET /orders/export streams the user's orders as CSV",
 "context":["docs/specs/csv-export.md","docs/contracts/csv-export.openapi.yaml"],
 "inputs":["apps/api/orders/"],
 "outputs":[{"path":"apps/api/orders/export.py","format":"endpoint + unit tests"}],
 "write":["apps/api/"],
 "limits":["do not change the contract"],
 "done_when":["pytest apps/api passes","ruff check apps/api is clean"],
 "budget":40}
```

- `v`: always 1. `run`: the `docs/runs/<slug>` slug. `task`: id unique in the run (from `tasks.md` or `T1`, `T2`...); the report echoes it.
- `to`: the subagent name, same as the Agent call's `subagent_type`.
- `goal`: one sentence on what must exist at the end. One goal per brief.
- `context`: artifact paths to read (spec, contract, design). Paths only, never pasted content.
- `inputs`: other files and directories to read. `outputs`: files to produce, with the expected format.
- `write`: path prefixes the agent may edit, inside its ownership row; `[]` for read-only agents. Two agents running in parallel never share a prefix.
- `limits`: what NOT to do. `sources` (optional): allowed external sources.
- `done_when`: verifiable checks (commands, checklist items). `budget`: maximum tool calls.
- `base` (reviewers only): the git revision the change started from, usually the branch the run started on (`main`). The reviewer reads `git diff <base>` once instead of exploring.
- `findings` (fix loop only): the reviewer's finding objects copied verbatim, with `file:line`. In a reviewer's brief it marks a scoped re-review (see orchestrator rule 7).
- `reports` (POC record only, `workflows/poc.md`): the specialists' report objects copied verbatim, so the `tech-writer` records real results without a run file.

Omit optional fields that would be empty. Paths are relative to the repository root.
