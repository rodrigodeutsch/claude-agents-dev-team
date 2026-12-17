# Agent message protocol

All agent-to-agent messages are strict JSON: one object, no prose, no code fences.

| Message | Direction | Prompt doc (loaded into agents) | Schema |
|---|---|---|---|
| Brief | orchestrator -> subagent, the whole `prompt` of the Agent call | `shared/delegation-brief.md` | `shared/schemas/brief.schema.json` |
| Report | subagent -> orchestrator, its final message | `shared/output-formats.md` | `shared/schemas/report.schema.json` |

Why JSON: briefs and reports are parsed by a program before a model reads them, fields can't be silently dropped, keys cost fewer tokens than labelled prose, and the same `findings` object travels from a reviewer's report into the fix-loop brief unchanged (in POC mode, whole reports travel the same way into the `tech-writer`'s record brief, as `reports`).

## Rules enforced

- Both messages validate against their schema (`additionalProperties: false`, `v: 1`).
- A brief's `to` matches the Agent call's `subagent_type`.
- A report's `task` echoes the brief's `task`; `needs_input` requires `open_questions`.
- Findings use `file:line` (or `file:start-end`).
- `check_round_trip()` in `orchestration/protocol.py`: every report artifact is inside the brief's `write` prefixes. Read-only agents (`write: []`) produce no artifacts.

## Where it is enforced

- **Agent SDK** (`orchestration/runner.py`, used by `main.py` and `evals.py`): `protocol.sdk_hooks()` adds a `PreToolUse` hook on the Agent tool that denies a delegation whose prompt is not a valid brief, with the errors, so the orchestrator resends it; and a `SubagentStop` hook that sends an invalid report back to the subagent once to fix.
- **Native Claude Code**: add the same checks as command hooks in `.claude/settings.json`:

  ```json
  {"hooks": {
    "PreToolUse": [
      {"matcher": "Agent|Task", "hooks": [{"type": "command", "command": "python3 orchestration/protocol.py hook"}]},
      {"matcher": "Bash", "hooks": [
        {"type": "command", "command": "python3 orchestration/bash_policy.py orchestrator"},
        {"type": "command", "command": "python3 orchestration/spend_gate.py"}]}
    ],
    "PostToolUse": [{"matcher": "Agent|Task", "hooks": [{"type": "command", "command": "python3 orchestration/run_state.py hook"}]}],
    "SubagentStop": [{"hooks": [{"type": "command", "command": "python3 orchestration/protocol.py hook"}]}]
  }}
  ```

  The `bash_policy.py orchestrator` hook limits the main session's Bash to `python3 tools/*` (subagent calls are skipped there; their own frontmatter hook checks them). The `run_state.py` hook writes the run-state log described below. The `spend_gate.py` hook denies the `tools/` subcommands that spend money (`config/tools.yaml`) unless the caller is the main session and `TEAM_ALLOW_SPEND=1` is set.

## Run state

`orchestration/run_state.py` turns every Agent call's brief and report into one row of `docs/runs/<slug>/tasks.json` (task, agent, goal, status, artifacts, findings by severity, failed checks, and whether the brief carried `findings`, i.e. a fix-loop call), and re-renders the "Agents invoked" table in `status.md` from it. It writes only when the orchestrator has created `status.md` (standard and large runs), never blocks a call, and leaves the rest of `status.md` (phase, gates, rulings, risks) to the orchestrator. `python3 tools/run_status.py <slug>` prints the compact state for resuming a run.

`orchestration/gates.py` reads those rows in the Agent SDK runner (not wired in native Claude Code): a `Stop` hook keeps the run going once when an implementer's code has no later `code-reviewer` report or a reviewer's latest report has open `blocker`/`major` findings with fix cycles left, and a `PreToolUse` hook denies a third fix brief. `tools/precheck.py` findings use the same finding shape, so they go into a fix brief verbatim.
- **By hand**: `python orchestration/protocol.py brief|report FILE` (use `-` for stdin).
- **Tests**: `python -m unittest discover orchestration` also checks that the examples in the two prompt docs validate, so docs and schemas can't drift apart.

## Changing the protocol

Change the schema, the prompt doc example and the tests together. Bump `v` only for a breaking change.
