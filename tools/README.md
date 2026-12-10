# tools/

Deterministic scripts the team runs instead of spending a model call: fetching data,
computing numbers, validating files, reading run state. If a step has one right answer
that code can produce, it belongs here, not in an agent's prompt.

## Rules
- Called only through the orchestrator's run: the orchestrator runs them with Bash, which
  `bash_allow: ["python3 tools/*"]` in `agents/orchestrator/config.yaml` limits to this
  folder (enforced by `orchestration/bash_policy.py`, which also refuses chaining,
  redirects and `..`). A subagent may run one only if its own `bash_allow` names it.
- Run from the repository root: `python3 tools/<name>.py ...`.
- Python standard library only, unless a script says otherwise.
- Output is compact JSON or CSV on stdout, so the caller reads a few lines, not raw API
  responses. Errors go to stderr with a non-zero exit code.
- Agents never edit this folder; people maintain it, with tests in `orchestration/`.

## Scripts
| Script | What it does |
|---|---|
| `run_status.py SLUG` | Compact state of a run from `docs/runs/<slug>/tasks.json`: status per task, open blocker/major findings, fix cycles |
