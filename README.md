# Multi-agent development team (Claude)

One orchestrator and 20 subagents covering product, design, front-end, native iOS, cross-platform mobile, back-end, data, AI, quality, debugging, security, DevOps, documentation and go-to-market (positioning, research, copy, paid ads, results). Each agent has a folder with its `CLAUDE.md` (its prompt) and a `config.yaml` (model, tools and description).

## Structure

```
CLAUDE.md                  shared rules (stack, conventions, file ownership)
agents/<name>/CLAUDE.md    agent prompt
agents/<name>/config.yaml  model, tools, description, limits
config/models.yaml         model profiles: economy, balanced (default), max-quality
config/tools.yaml          tools/ scripts that call outside services (ads, analytics) and which subcommands only read
config/precheck.yaml       linters, type checks and scans run on the changed files before the reviewers
shared/                    delegation format, output format, definition of done, POC rules and record
workflows/                 feature, bugfix, refactor, hotfix, poc, gtm
gtm/                       go-to-market artifacts (positioning template; plans, research, copy, reports)
docs/                      specs, contracts, design, ADRs, runs (templates included)
evals/cases.yaml           cases to test the orchestrator's triage
orchestration/             loader, runner (Agent SDK), hooks, eval runner and exporter for Claude Code
tools/                     deterministic scripts the orchestrator runs instead of calling an agent
```

## Agents

| Agent | Phase | Model | Writes to |
|---|---|---|---|
| orchestrator | all | sonnet | `docs/runs/`; runs `tools/` scripts |
| product-manager | discovery | sonnet | `docs/specs/` |
| architect | solution | opus | `docs/` (contract, ADRs, tasks) |
| ui-designer | solution | sonnet | `docs/design/` |
| database-engineer | solution/implementation | sonnet | `db/` |
| frontend-dev | implementation | sonnet | `apps/web/` |
| ios-developer | implementation (if native iOS, on demand) | sonnet | `apps/ios/` |
| mobile-dev | implementation (if cross-platform mobile, on demand) | sonnet | `apps/mobile/` |
| backend-dev | implementation | sonnet | `apps/api/` |
| ai-engineer | implementation (if AI) | sonnet | `prompts/`, `evals/ai/` |
| qa-tester | verification | sonnet | `tests/e2e/`, `tests/integration/` |
| code-reviewer | verification | sonnet | read-only |
| security-reviewer | verification | sonnet | read-only |
| debugger | bugfix/hotfix (if the cause is unknown) | sonnet | read-only |
| devops-engineer | delivery | sonnet | CI, Docker, infra |
| tech-writer | delivery | haiku | docs, README, CHANGELOG (Mermaid diagrams) |
| gtm-strategist | go-to-market (on demand) | sonnet | `gtm/positioning.md`, `gtm/plans/` |
| market-researcher | go-to-market (on demand) | haiku | `gtm/research/` |
| copywriter | go-to-market (on demand) | haiku | `gtm/copy/` |
| growth-analyst | go-to-market (on demand) | haiku | `gtm/reports/` |
| ads-manager | go-to-market (on demand) | sonnet | `gtm/campaigns/` |

## Who talks to whom

Every run goes through the orchestrator, in every mode and size, POC included. It is the only agent with the `Agent` tool: subagents never call each other or the human, and only answer the orchestrator with a report. A test (`OrchestratorOnlyTest` in `orchestration/test_cost.py`) fails if any entry point builds a run without it.

```mermaid
flowchart TB
    H(["Human"])
    CLI["main.py / evals.py<br/>--mode with-approval | autonomous | --poc"]
    O{{"orchestrator<br/>the only caller"}}

    H -- "request" --> CLI
    CLI -- "Mode + request" --> O
    O -- "final report, G1/G2 approvals,<br/>escalations" --> H

    O -- "answer / tiny:<br/>0 calls, does it itself" --> H

    subgraph TEAM["Normal mode: sized team (opus/sonnet)"]
        direction LR
        PLAN["product-manager<br/>architect<br/>ui-designer"]
        IMPL["frontend-dev, ios-developer (native iOS)<br/>mobile-dev (React Native/Flutter)<br/>backend-dev, database-engineer<br/>ai-engineer, devops-engineer"]
        VER["qa-tester<br/>code-reviewer (read-only)<br/>security-reviewer (read-only)<br/>debugger (read-only, bugs with unknown cause)"]
        DEL["tech-writer"]
    end

    subgraph POC["POC mode: haiku, max 2 builders + 1 record, sequential"]
        direction LR
        PFE["frontend-dev (site, page, UI)<br/>ios-developer (native iOS)<br/>mobile-dev (cross-platform)"]
        PBE["backend-dev<br/>(API, script)"]
        POT["database-engineer<br/>ai-engineer<br/>devops-engineer"]
        PTW["tech-writer, always last<br/>(POC record, reserved call)"]
    end

    O -- "JSON brief (paths only)" --> TEAM
    TEAM -- "JSON report" --> O
    O -- "JSON brief, write: poc/slug/<br/>(record brief adds the reports)" --> POC
    POC -- "JSON report" --> O

    FILES[("Shared artifacts<br/>docs/specs, contracts, design, adr<br/>docs/runs/slug/status.md<br/>apps/, db/, tests/, infra/, poc/")]
    TEAM <-- "read context / write own scope" --> FILES
    POC -- "write poc/slug/" --> FILES
    O <-- "status.md (standard, large)" --> FILES
```

| Size or mode | Who the orchestrator calls | Gates and `status.md` |
|---|---|---|
| `answer`, `tiny` | nobody: answers or edits itself | no |
| `small` | owner + `code-reviewer` (2; trivial bug 3) | no |
| `standard` | the workflow's agents (3 to 6) | yes |
| `large` | full `workflows/feature.md` | yes |
| `--poc` | one implementer picked by the idea (two at most, one after the other), then `tech-writer` for the POC record | no |

More diagrams (one delegation round trip, the feature, bugfix, hotfix and refactor flows): [docs/communication.md](docs/communication.md).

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
python orchestration/evals.py --profile economy --profile balanced   # compare model profiles
```

Each case runs in a temporary copy of the repo, in `autonomous` mode by default (with approval, the run stops at G1 and later agents never run). For each case the runner records the subagents invoked (from `Agent` tool calls), tokens per model and cost from the SDK result message, and checks `must_invoke`, `must_not_invoke` and `max_calls` (total subagent calls, repeats included). `gates`, `notes` and `tier` are reported as unchecked. Results are saved to `evals/results/<timestamp>.json` (git-ignored) and the exit code is 1 if any case fails. Offline tests: `python -m unittest discover orchestration`.

`loader.py` joins the root `CLAUDE.md` with the agent's own and expands lines like `@shared/file.md`. It does not depend on the SDK; `main.py` converts the result into `AgentDefinition`. Check the field names in the [SDK reference](https://code.claude.com/docs/en/agent-sdk/subagents), as they vary between versions.

### In native Claude Code

```
python orchestration/export_native.py
```

Generates `.claude/agents/<name>.md` for every subagent, with `maxTurns`, `effort` and, for agents with Bash, a PreToolUse hook. The orchestrator is the main session: copy `agents/orchestrator/CLAUDE.md` into the project's `CLAUDE.md`, and add the hooks in [docs/protocol.md](docs/protocol.md) to `.claude/settings.json` (protocol, the orchestrator's Bash limit and the run-state log).

### Limits per agent

Each `config.yaml` can set:

| Key | Effect | SDK (`main.py`) | Native export |
|---|---|---|---|
| `max_turns` | Caps the agent's agentic turns, so a stuck loop stops | `maxTurns` / `max_turns` | `maxTurns` |
| `effort` | `low` to `max`; drives how much the model thinks. Leave it out for models without effort support | `effort` | `effort` |
| `bash_allow` | Restricts Bash to these command patterns | PreToolUse hook on the session | PreToolUse hook in frontmatter |
| `on_demand` | Keywords; the agent joins a run only when one appears as a whole word in the request (or in a `docs/specs/*.md` it names), or with `--with AGENT` / `TEAM_WITH=a,b` | Left out of `agents`, so its description is not in the orchestrator's context | Ignored: all agents are exported |

`tools` cannot hold patterns like `Bash(git diff *)`: listing Bash grants all of it. So `bash_allow` is enforced by `orchestration/bash_policy.py`, which also refuses chaining (`;`, `&&`, `|`), redirects, substitutions and write flags (`--output`, `--fix`). The reviewers use it to stay on `git diff`/`log`/`show` and linters, and the `debugger` on git history and test runners; add your stack's tools to their lists. Every agent with Bash, implementers included, also goes through a deny-list in the same file: git commands that skip hooks or destroy work (`--no-verify`, `commit -n`, `push --force`, `reset --hard`, `clean -f`, `core.hooksPath`, `HUSKY=0`) are refused anywhere in the command. Tests: `python -m unittest discover orchestration`.

On-demand specialists keep the roster small: every listed agent adds its description to each orchestrator turn and one more routing choice. Platform specialists used in few runs (`ios-developer`, `mobile-dev`) are on demand; core agents stay always loaded. If a run needs one that was not loaded, the orchestrator stops and asks to rerun with `--with <agent>` instead of handing the work to another agent. A new rare specialist (Android native, desktop) should be added the same way.

## Go-to-market team

For selling the product, not building it: positioning, market research, copy, paid ads and results. The five agents are on demand (keywords such as `marketing`, `campaign`, `ads`, `go-to-market`), so a development run never carries their descriptions, and they go through the orchestrator like everyone else. `workflows/gtm.md` sets the paths and call counts:

| Request | Agents |
|---|---|
| Copy, when `gtm/positioning.md` exists | `copywriter` |
| Results or a report | the orchestrator fetches the numbers and computes the metrics with `tools/`; `growth-analyst` only when you ask what to change |
| Positioning, "how do I sell X" | `market-researcher` if needed, then `gtm-strategist` |
| Launch or campaign plan | `market-researcher` if needed, `gtm-strategist`, `copywriter`, `ads-manager` (draft) |
| Apply an approved draft (`--allow-spend`) | none: the orchestrator runs the platform's `apply` script, which creates it paused |

Everything starts from `gtm/positioning.md` (template in `gtm/_template-positioning.md`): who buys, the pain, the alternatives, the offer and price, the message and one starting channel. Every GTM agent reads it, so briefs stay short. In `with-approval` mode the run stops at GTM-G1 for you to approve it.

**Playbooks.** `shared/gtm/` holds short checklists (copywriting, landing page, cold email, launch, pricing, paid ads, tracking), condensed from [coreyhaines31/marketingskills](https://github.com/coreyhaines31/marketingskills) (MIT, `vendor/marketingskills/LICENSE`). Each agent's prompt names the ones it reads, and it opens them only when the task needs one, so they cost nothing on other runs.

Spend gate: no agent spends money or reaches customers on its own (campaigns, budgets, emails, posts, CRM writes). It writes a ready-to-apply draft and asks. You apply it, or rerun with `--allow-spend` so the orchestrator applies the approved draft with a script, always paused; activating it stays with you.

**Ad platforms and analytics are scripts, not MCP servers.** A deterministic API call does not need a model, and an MCP server puts its tool schemas and raw JSON answers into the agent's context on every turn. The scripts in `tools/` use only the Python standard library, print compact JSON or one shared CSV shape, and keep the gate simple:

| Script | Reads | Write (orchestrator only, with `--allow-spend`) | Variables |
|---|---|---|---|
| `tools/meta_ads.py` | `insights`, `campaigns`, `plan` (checks a draft offline) | `apply`: campaign, ad sets, creatives and ads, all paused | `META_ACCESS_TOKEN`, `META_AD_ACCOUNT_ID` |
| `tools/google_ads.py` | `insights`, `campaigns`, `search` (any GAQL read), `plan` | `apply`: Search campaign, budget, ad groups, keywords, responsive search ads, paused | `GOOGLE_ADS_DEVELOPER_TOKEN`, `GOOGLE_ADS_CUSTOMER_ID`, Google auth |
| `tools/ga4.py` | `campaigns` (sessions and key events per campaign), `report` | none | `GA4_PROPERTY_ID`, Google auth |

Google auth is `GOOGLE_ACCESS_TOKEN`, or `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET` and `GOOGLE_OAUTH_REFRESH_TOKEN` (`tools/_google.py`). API versions default to recent ones and can be pinned with `META_API_VERSION` and `GOOGLE_ADS_API_VERSION`. `ads-manager` writes the draft as YAML (`gtm/campaigns/<slug>.yaml`, format in each script's docstring) and checks it with `plan`, which validates budgets against `max_total_spend`, dates, character limits and UTM tags. Unlike the official Google Ads MCP, the API can create campaigns.

**Results are computed, not estimated.** `tools/gtm_metrics.py` reads the `insights` CSVs and the targets in the plan's front matter (`targets: {cpa_max: 25, ctr_min: 0.01, ...}`, written by `gtm-strategist`) and prints the table: CTR, CPC, conversion rate and cost per conversion per campaign, a "not yet" flag below 100 clicks or 20 conversions, each target met or missed, and platform conversions against GA4 key events. A request for the numbers is answered with that table and no agent call; `growth-analyst` (Haiku, no API access) is called only to recommend what to keep, change or stop, and copies the table as it is.

The gate is code, not a prompt, and has two locks. `orchestration/spend_gate.py` reads `config/tools.yaml`: a script's subcommand that is not listed under `reads` is a write, allowed only for the orchestrator in a run started with `--allow-spend`; unknown subcommands are denied. The scripts also refuse to write unless `TEAM_ALLOW_SPEND=1`, which the runner sets only with `--allow-spend`. Subagents' Bash `bash_allow` lists only read subcommands. In native Claude Code the gate runs as a command hook (see [docs/protocol.md](docs/protocol.md)), and writes need `TEAM_ALLOW_SPEND=1`. One limit: implementers have unrestricted Bash, and the gate catches the scripts, not hand-written API calls, so keep ad credentials out of the environment of development runs. Copy is written in the target market's language; everything else stays in English.

```
python orchestration/main.py "We don't know how to sell our invoicing app. Write the positioning and plan a first campaign"
```

## Design principles

- **Contract-first:** a frozen API contract lets front-end and back-end work in parallel without sharing context.
- **Communication through files:** specs, contracts and `status.md` are the team's memory, not the orchestrator's context.
- **JSON messages:** delegation briefs and subagent reports are strict JSON with schemas in `shared/schemas/`, validated by hooks at runtime (see [docs/protocol.md](docs/protocol.md)).
- **Effort scaling:** every request is sized first (see [Cost control](#cost-control)); only a large feature uses the whole flow.
- **Human gates** at G1 (spec) and G2 (contract and design) in `with-approval` mode.
- **Independent review:** reviewers are read-only, read one `git diff <base>` (from the brief's `base`) and do not implement fixes.
- **Bounded fix loop:** only `blocker`/`major` findings start a cycle, all in one brief to the owner; each cycle ends with a scoped re-review; after 2 cycles the human decides. A hook enforces the cap and the review gate.
- **Operational safety:** no agent runs commands against production.

## Cost control

Multi-agent runs spend far more tokens than a single agent (Anthropic reports roughly 15x more than a chat), because every subagent call starts a fresh context. The team keeps that cost in proportion to the task in five ways.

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

**3. POC mode for throwaway ideas:** still goes through the orchestrator, which reads `workflows/poc.md` and routes the idea to one specialist: a website or page to `frontend-dev`, a native iOS app to `ios-developer`, a cross-platform mobile app to `mobile-dev`, an endpoint or script to `backend-dev`, a data model to `database-engineer`, an LLM feature to `ai-engineer`, a deploy setup to `devops-engineer`. Two specialists at most, one after the other. There is no spec, contract, gates, reviews or test suite, and everything runs on cheap settings: it optimizes cost, not speed. Code goes under `poc/<slug>/`, and the specialist runs one smoke check and reports the real result.

Every POC then ends with one cheap `tech-writer` call, because a POC is the work most worth recording: the code may be thrown away, but what was tried and learned should not be. It writes `poc/<slug>/README.md` from the specialists' JSON reports (passed verbatim in the brief's `reports`), following `shared/poc-record.md`: the idea, what was built and faked, how to run it, real results, learnings, and a verdict (`continue`, `drop` or `inconclusive`) with the next step. It is recorded even when the idea failed.

```
python orchestration/main.py "POC: QR code endpoint for any URL" --poc
python orchestration/main.py --dry-run --poc                     # show the POC settings
```

Settings live in `workflows/poc.yaml`: orchestrator and specialists on `haiku`, only the seven implementers available to build, `max_agent_calls: 2` for them enforced by a hook, plus one reserved call for the `writer` (`tech-writer` on `haiku`, 8 turns, Read/Glob/Write only) that never takes a builder's slot and cannot be repeated, and `max_budget_usd: 1.2` for the whole run, record included, unless you pass `--max-budget-usd`. Specialists get `shared/poc-rules.md` appended to their prompt, which overrides their test, lint and ownership rules for that run; the writer gets `shared/poc-record.md`, which limits it to the one record file. If an idea survives, run it again without `--poc`.

**4. Model profiles:** every agent's model is set in one place. `agents/<name>/config.yaml` holds the defaults, and `config/models.yaml` defines profiles that change only what differs:

| Profile | Orchestrator | Architect | Reviewers | Other agents | Large run cost (estimate) |
|---|---|---|---|---|---|
| `economy` | haiku | sonnet | sonnet | haiku | about 80% less |
| `balanced` (default) | sonnet | opus | sonnet | sonnet (tech-writer haiku) | about 15 to 25% less |
| `max-quality` | opus | opus | opus (debugger too) | sonnet (tech-writer haiku) | about 10% more |

Estimates are against the previous setup (orchestrator and architect on Opus, about 40% of a large run's cost), from list prices per million input/output tokens: Opus $4/$20, Sonnet $2/$10, Haiku $0.10/$0.50. They assume the aliases resolve to the current models and that a cheaper model does not need more turns or fix cycles; the evals below measure that.

Why the orchestrator does not need Opus by default: it follows written rules (sizing table, workflows, gates, JSON briefs and reports), and the hard thinking in a large run, the contract and the task breakdown, is the architect's, which stays on Opus in `balanced`. Its cost comes mostly from context that grows over the run, so its prompt also tells it to act on report JSON and not re-read artifacts. Use `max-quality` when routing or gate decisions go wrong on a run that matters; use `economy` once the evals show your cases still pass on it.

```
python orchestration/main.py "..." --profile economy           # or TEAM_PROFILE=economy
python orchestration/main.py "..." --model architect=sonnet    # one agent, wins over the profile and POC mode
TEAM_MODEL_ORCHESTRATOR=opus python orchestration/main.py "..."
python orchestration/main.py --dry-run --profile max-quality   # see the resolved models
python orchestration/export_native.py --profile economy        # same for .claude/agents/
```

Order, last wins: `config.yaml`, profile (`--profile`, else `TEAM_PROFILE`, else the file's `default`), `workflows/poc.yaml` in POC mode, `TEAM_MODEL_<AGENT>` env vars, `--model AGENT=MODEL`. A model is `haiku`, `sonnet`, `opus`, `inherit` or a full `claude-*` id.

**Compare profiles with data** (needs an API key; it runs every case once per profile, so set a budget):

```
python orchestration/evals.py --profile economy --profile balanced --max-budget-usd 3
```

It prints one line per profile: cases passed (`must_invoke`, `must_not_invoke`, `max_calls`), cost, and from the subagents' own JSON reports how many were not `done` and how many `checks` (tests, lint) failed. Results go to `evals/results/`.

**5. Scripts before agents.** A step with one right answer that code can produce (fetching data, computing numbers, validating a file, keeping run state) is a script or a hook, not a model call:

- `tools/` holds stdlib Python scripts with compact JSON or CSV output (`tools/README.md`). The orchestrator runs them with Bash, which its `bash_allow: ["python3 tools/*"]` limits to that folder; `bash_policy.py` also refuses chaining, redirects and `..`. A script call is one tool call; a subagent is a fresh context. Everything still goes through the orchestrator.
- Run state is written by code: a `PostToolUse` hook on the Agent tool (`orchestration/run_state.py`) adds one row per call (task, agent, status, findings, artifacts) to `docs/runs/<slug>/tasks.json` and to the "Agents invoked" table in `status.md`, instead of the orchestrator spending a turn on an `Edit` after every report. The orchestrator writes only the judgment parts (phase, gates, rulings, risks) and resumes with `python3 tools/run_status.py <slug>`.
- Mechanical checks run before the reviewers: `tools/precheck.py` runs the linters, type checks, secret and dependency scans in `config/precheck.yaml` on the changed files (skipping tools that are not installed) and returns findings in the report shape. Lint and type errors go back to the owner without a reviewer call, and the reviewers get `precheck.json` in their `inputs` and skip what it covers. Add your test command there.
- Gates are code too (`orchestration/gates.py`): the run cannot end while an implementer's code has no `code-reviewer` report after it, or while a reviewer's latest report has `blocker`/`major` findings and fix cycles remain; a third fix brief is denied. A stop is blocked once with the reason; if the orchestrator stops anyway, `main.py` prints the open gate. At closing, `tools/dod_check.py` answers the checkable items of the definition of done (tests, docs and CHANGELOG changed with the code, open findings, failed checks, precheck).

**Measure it:** `evals/cases.yaml` has sizing cases (`answer-only`, `tiny-doc-edit`, `small-change`) that fail when the orchestrator calls more agents than `max_calls`, and POC cases (`poc: true`) that check the orchestrator routed the idea to the right specialist and closed with the `tech-writer` record (`must_invoke`), and compare their cost with the full flow.

## Maintenance

- Add a rule to the agent's `CLAUDE.md` when it makes the same mistake a second time, instead of bloating it upfront.
- Keep each `CLAUDE.md` under 200 lines and its instructions verifiable.
- Add agents by creating `agents/<name>/` with both files; the loader finds them automatically.

## Folder mode (experimental)

An alternative layout for comparing token cost: one main session, implementers as path-scoped rules, process roles and workflows as skills, and only `code-reviewer`, `security-reviewer` and `debugger` as subagents. The multi-agent mode is unchanged.

```
python orchestration/export_folder_mode.py --out build/folder-mode [--profile economy]
```

Try it on a throwaway copy of your project that has `orchestration/` and `agents/`: copy the generated `CLAUDE.md` and `.claude/` over it (this replaces its `CLAUDE.md`).

Not covered yet: per-role write scopes are not enforced, the spend gate and the ads scripts' Bash limits are not set up (the GTM roles work from files only), there is no `Stop` hook (add your test command), model and effort of converted roles follow the main session, and `evals.py` only measures the multi-agent mode.

Includes `grill-me`, `grilling`, `writing-for-agents`, `tdd` and `retro` from [mattpocock/skills](https://github.com/mattpocock/skills) (MIT, see `vendor/mattpocock-skills/LICENSE`). `tdd` also mentions the `codebase-design` and `code-review` skills, which are not included.
