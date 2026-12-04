# Multi-agent development team (Claude)

One orchestrator and 12 subagents covering product, design, front-end, back-end, data, AI, quality, security, DevOps and documentation. Each agent has a folder with its `CLAUDE.md` (its prompt) and a `config.yaml` (model, tools and description).

## Structure

```
CLAUDE.md                  shared rules (stack, conventions, file ownership)
agents/<name>/CLAUDE.md    agent prompt
agents/<name>/config.yaml  model, tools, description, limits
shared/                    delegation format, output format, definition of done
workflows/                 feature, bugfix, refactor, hotfix, poc
docs/                      specs, contracts, design, ADRs, runs (templates included)
evals/cases.yaml           cases to test the orchestrator's triage
orchestration/             loader, runner (Agent SDK), eval runner and exporter for Claude Code
```

## Agents

| Agent | Phase | Model | Writes to |
|---|---|---|---|
| orchestrator | all | opus | `docs/runs/` |
| product-manager | discovery | sonnet | `docs/specs/` |
| architect | solution | opus | `docs/` (contract, ADRs, tasks) |
| ui-designer | solution | sonnet | `docs/design/` |
| database-engineer | solution/implementation | sonnet | `db/` |
| frontend-dev | implementation | sonnet | `apps/web/` |
| backend-dev | implementation | sonnet | `apps/api/` |
| ai-engineer | implementation (if AI) | sonnet | `prompts/`, `evals/ai/` |
| qa-tester | verification | sonnet | `tests/e2e/`, `tests/integration/` |
| code-reviewer | verification | sonnet | read-only |
| security-reviewer | verification | sonnet | read-only |
| devops-engineer | delivery | sonnet | CI, Docker, infra |
| tech-writer | delivery | haiku | docs, README, CHANGELOG |

See [docs/communication.md](docs/communication.md) for diagrams of how the agents communicate: delegation briefs, JSON reports, `status.md` and the sequence of each workflow.

## Usage

1. Copy the contents of this folder to the root of your project.
2. Fill in the "Project context" section and the file ownership table in the root `CLAUDE.md`.
3. Fill in `docs/design/system.md` with your tokens and components.
4. Install and validate:
   ```
   pip install -r orchestration/requirements.txt
   python orchestration/main.py --dry-run
   ```
5. Run a request:
   ```
   python orchestration/main.py "Let users export their order history as CSV" --mode with-approval
   ```

   Agents invoked and usage (tokens, cost, turns) are printed to stderr after the answer. Add `--usage-out run.json` to keep them, and `--max-budget-usd` or `--max-turns` to cap a run.

### Evals

```
python orchestration/evals.py --dry-run                          # validate evals/cases.yaml
python orchestration/evals.py --case simple-bugfix --max-budget-usd 2
python orchestration/evals.py                                    # all cases
```

Each case runs in a temporary copy of the repo, in `autonomous` mode by default (with approval, the run stops at G1 and later agents never run). For each case the runner records the subagents invoked (from `Agent` tool calls), tokens per model and cost from the SDK result message, and checks `must_invoke`, `must_not_invoke` and `max_calls` (total subagent calls, repeats included). `gates`, `notes` and `tier` are reported as unchecked. Results are saved to `evals/results/<timestamp>.json` (git-ignored) and the exit code is 1 if any case fails. Offline tests: `python -m unittest discover orchestration`.

`loader.py` joins the root `CLAUDE.md` with the agent's own and expands lines like `@shared/file.md`. It does not depend on the SDK; `main.py` converts the result into `AgentDefinition`. Check the field names in the [SDK reference](https://code.claude.com/docs/en/agent-sdk/subagents), as they vary between versions.

### In native Claude Code

```
python orchestration/export_native.py
```

Generates `.claude/agents/<name>.md` for the 12 subagents, with `maxTurns`, `effort` and, for agents with `bash_allow`, a PreToolUse hook. The orchestrator is the main session: copy `agents/orchestrator/CLAUDE.md` into the project's `CLAUDE.md`.

### Limits per agent

Each `config.yaml` can set:

| Key | Effect | SDK (`main.py`) | Native export |
|---|---|---|---|
| `max_turns` | Caps the agent's agentic turns, so a stuck loop stops | `maxTurns` / `max_turns` | `maxTurns` |
| `effort` | `low` to `max`; drives how much the model thinks. Leave it out for models without effort support (haiku) | `effort` | `effort` |
| `bash_allow` | Restricts Bash to these command patterns | PreToolUse hook on the session | PreToolUse hook in frontmatter |

`tools` cannot hold patterns like `Bash(git diff *)`: listing Bash grants all of it. So `bash_allow` is enforced by `orchestration/bash_policy.py`, which also refuses chaining (`;`, `&&`, `|`), redirects, substitutions and write flags (`--output`, `--fix`). The reviewers use it to stay on `git diff`/`log`/`show` and linters; add your stack's tools to their lists. Tests: `python -m unittest discover orchestration`.

## Design principles

- **Contract-first:** a frozen API contract lets front-end and back-end work in parallel without sharing context.
- **Communication through files:** specs, contracts and `status.md` are the team's memory, not the orchestrator's context.
- **JSON messages:** delegation briefs and subagent reports are strict JSON with schemas in `shared/schemas/`, validated by hooks at runtime (see [docs/protocol.md](docs/protocol.md)).
- **Effort scaling:** every request is sized first (see [Cost control](#cost-control)); only a large feature uses the whole flow.
- **Human gates** at G1 (spec) and G2 (contract and design) in `with-approval` mode.
- **Independent review:** reviewers are read-only and do not implement fixes.
- **Operational safety:** no agent runs commands against production.

## Cost control

Multi-agent runs spend far more tokens than a single agent (Anthropic reports roughly 15x more than a chat), because every subagent call starts a fresh context. The team keeps that cost in proportion to the task in three ways.

**1. The orchestrator sizes every request before delegating** (`agents/orchestrator/CLAUDE.md`, "Task sizing"):

| Size | Example | Agent calls |
|---|---|---|
| `answer` | "What does the retry policy do?" | 0: the orchestrator answers |
| `tiny` | Fix a typo in the README | 0: the orchestrator edits it |
| `small` | Change a constant in one module | 2: owner + `code-reviewer` (trivial bug: 3, see `workflows/bugfix.md`) |
| `standard` | Refactor, hotfix, change across two scopes | the workflow's agents that apply (3 to 6) |
| `large` | New feature with spec, contract and design | full `workflows/feature.md` |

It takes the smaller size when unsure and sizes up only when an agent reports more scope. `answer`, `tiny` and `small` skip `status.md` and the gates.

**2. A hard cap when you want one:** `--max-agent-calls N` denies Agent calls past N with a hook (`orchestration/call_cap.py`), so the cap holds even if the model wants more.

```
python orchestration/main.py "Raise the HTTP timeout to 10s" --max-agent-calls 2
```

**3. POC mode for throwaway ideas:** one cheap agent builds the core idea alone, with no subagents, spec, contract, gates, reviews, test suite or docs. It optimizes cost, not speed: one cheap agent working in many small sequential turns avoids the fresh context every subagent call reloads. Code goes under `poc/<slug>/`, and it runs one smoke check and reports the real result.

```
python orchestration/main.py "POC: QR code endpoint for any URL" --poc
python orchestration/main.py --dry-run --poc                     # show the POC agent's settings
```

Settings live in `workflows/poc.yaml` (model `haiku`, 80 turns, `max_budget_usd: 1.0` unless you pass `--max-budget-usd`) and the agent's prompt is `workflows/poc.md`. If an idea survives, run it again through the normal flow.

**Measure it:** `evals/cases.yaml` has sizing cases (`answer-only`, `tiny-doc-edit`, `small-change`) that fail when the orchestrator calls more agents than `max_calls`, and POC cases (`poc: true`) to compare their cost with the full flow.

## Maintenance

- Add a rule to the agent's `CLAUDE.md` when it makes the same mistake a second time, instead of bloating it upfront.
- Keep each `CLAUDE.md` under 200 lines and its instructions verifiable.
- Add agents by creating `agents/<name>/` with both files; the loader finds them automatically.
