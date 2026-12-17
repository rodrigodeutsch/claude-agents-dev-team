# How the agents communicate

The team is hub-and-spoke, and no flow bypasses the hub. Every run starts at the orchestrator, in every mode and size, POC included (`orchestration/runner.py` builds a run in one place, and `OrchestratorOnlyTest` fails if that changes). Subagents never talk to each other or to the human: the orchestrator is the only agent with the `Agent` tool, and every handoff goes through two channels.

The README has the overview diagram; this page has the details.

- **Down (orchestrator to subagent):** a JSON delegation brief (`shared/delegation-brief.md`, schema `shared/schemas/brief.schema.json`) that points at artifact paths instead of pasting content.
- **Up (subagent to orchestrator):** a JSON report (`shared/output-formats.md`, schema `shared/schemas/report.schema.json`) with `task`, `status`, `artifacts`, `checks`, `findings`, `open_questions` and `next`. Hooks validate both messages at runtime (see `docs/protocol.md`).

Everything else lives in files. Specs, contracts, designs and ADRs carry the work between agents, and `docs/runs/<slug>/status.md` carries the run state, so the orchestrator can resume without relying on its own context. Its task table and `tasks.json` are written by a hook (`orchestration/run_state.py`), not by the orchestrator.

## 1. Topology

```mermaid
flowchart TB
    H(["Human"])
    O["orchestrator (sonnet)<br/>triage, delegation, gates"]
    S[("docs/runs/#lt;slug#gt;/status.md")]

    subgraph AGENTS["Subagents (isolated context, no agent-to-agent calls)"]
        direction LR
        PM[product-manager]
        AR[architect]
        UI[ui-designer]
        DB[database-engineer]
        FE[frontend-dev]
        IO[ios-developer]
        MO[mobile-dev]
        BE[backend-dev]
        AI[ai-engineer]
        QA[qa-tester]
        CR[code-reviewer]
        SR[security-reviewer]
        DG[debugger]
        DO[devops-engineer]
        TW[tech-writer]
    end

    subgraph FILES["Shared artifacts (source of truth)"]
        direction LR
        SPEC["docs/specs/#lt;f#gt;.md"]
        TASKS["docs/specs/#lt;f#gt;.tasks.md"]
        API["docs/contracts/#lt;f#gt;.openapi.yaml"]
        ADR["docs/adr/"]
        DES["docs/design/#lt;f#gt;.md"]
        CODE["apps/, db/, tests/, infra/, prompts/"]
    end

    H -- "request, G1/G2 approvals" --> O
    O -- "final report, escalations" --> H
    O <-- "read / write every phase" --> S
    O -- "JSON brief (paths only)" --> AGENTS
    AGENTS -- "JSON report" --> O
    AGENTS -- "write in own scope" --> FILES
    FILES -- "read via paths in brief" --> AGENTS
```

The orchestrator only writes the judgment parts of `status.md` (phase, gates, rulings, risks) and the final report, and runs the deterministic scripts in `tools/`. Which agent may write which folder is fixed by the ownership table in the root `CLAUDE.md`. Reviewers (`code-reviewer`, `security-reviewer`) and the `debugger` only read. The on-demand go-to-market agents (`gtm-strategist`, `market-researcher`, `copywriter`, `growth-analyst`) follow the same hub-and-spoke rules and write only under `gtm/` (see `workflows/gtm.md`).

## 2. One delegation round trip

```mermaid
sequenceDiagram
    autonumber
    participant O as orchestrator
    participant ST as status.md (hook)
    participant A as subagent
    participant F as artifacts

    O->>A: JSON brief {v, run, task, to, goal, context, inputs, outputs, write, limits, done_when, budget}
    A->>F: read spec, contract, design
    A->>F: write files inside its own scope
    A-->>O: JSON report {v, task, status, summary, artifacts, checks, findings, open_questions, next}
    A-->>ST: run_state.py hook adds the row (task, status, findings, artifacts)
    alt status = done
        O->>O: next phase or gate
    else status = needs_input
        O->>O: resolve with another agent or ask the human (never guess)
    else blocker or major findings
        O->>A: new brief with findings copied verbatim, then scoped re-review (max 2 cycles, then human)
    end
```

How a subagent's prompt is assembled at runtime: `orchestration/loader.py` joins the root `CLAUDE.md` with `agents/<name>/CLAUDE.md` and expands `@shared/*.md` lines. `runner.py` turns each result into an `AgentDefinition`, adds the protocol hooks, and gives the orchestrator the `Agent` tool to call them.

## 3. Feature workflow

The full flow from `workflows/feature.md`. Agents in the same phase run in parallel only when their write scopes are disjoint, and implementation only starts after the contract is frozen.

```mermaid
flowchart LR
    T["Phase 0<br/>triage, create status.md"] --> P1
    subgraph P1["Phase 1: Discovery"]
        PM[product-manager]
    end
    P1 --> G1{"G1<br/>spec approved"}
    G1 --> P2
    subgraph P2["Phase 2: Solution (parallel)"]
        AR[architect]
        UI["ui-designer (if UI)"]
        DB["database-engineer (if data)"]
    end
    P2 --> G2{"G2<br/>contract frozen,<br/>design approved"}
    G2 --> P3
    subgraph P3["Phase 3: Implementation (parallel)"]
        BE[backend-dev]
        FE["frontend-dev (if web UI)"]
        IO["ios-developer (if iOS)"]
        MO["mobile-dev (if Mobile)"]
        DBM[database-engineer]
        AIE["ai-engineer (if AI)"]
        DOI["devops-engineer (if infra)"]
    end
    P3 --> G3{"G3<br/>all done, local<br/>checks run"}
    G3 --> P4
    subgraph P4["Phase 4: Verification (parallel)"]
        QA[qa-tester]
        CR[code-reviewer]
        SR[security-reviewer]
    end
    P4 -- "blocker/major, max 2 cycles" --> P3
    P4 --> P5
    subgraph P5["Phase 5: Delivery"]
        DO[devops-engineer]
        TW[tech-writer]
    end
    P5 --> G4{"G4<br/>definition of done"}
    G4 --> C["Phase 6<br/>close status.md, final report"]
    G2 -. "contract change after freeze" .-> P2
```

In `with-approval` mode the orchestrator stops at G1 and G2 and asks the human. In `autonomous` mode it continues.

## 4. Bugfix workflow

The current flow in `workflows/bugfix.md`, one agent at a time:

```mermaid
sequenceDiagram
    participant O as orchestrator
    participant DG as debugger
    participant QA as qa-tester
    participant OW as owning agent
    participant CR as code-reviewer
    participant SR as security-reviewer
    participant TW as tech-writer

    opt cause unknown or no reproduction
        O->>DG: find the root cause (read-only)
        DG-->>O: finding at file:line, owner in next
    end
    O->>QA: write a failing test that reproduces the bug
    QA-->>O: done, test fails
    O->>OW: fix until the test passes (backend, frontend, iOS, mobile or database), debugger finding in the brief
    OW-->>O: done
    O->>QA: run the full suite
    QA-->>O: no regressions
    O->>CR: review the fix
    opt touches auth, authorization or user input
        O->>SR: security review
    end
    opt bug affected users
        O->>TW: CHANGELOG entry
    end
```

A bug without reproduction steps goes to the `debugger` once; if it cannot find one, the run stops and asks the human.

The diagram shows the **standard** tier. A **trivial** bug takes 3 calls (owner writes the test and the fix, `qa-tester` checks repro and regression in one call, then `code-reviewer`). `workflows/bugfix.md` is the source of truth for tiers and counts.

## 5. Hotfix and refactor

| Workflow | Sequence | Notes |
|---|---|---|
| hotfix | `debugger` (only if the cause is unclear) → owning agent (fix + regression test) → `code-reviewer` ∥ `security-reviewer` → `devops-engineer` (rollout and rollback plan) → `tech-writer` (incident note) | No discovery. A human applies the rollout; no agent touches production. |
| refactor | `architect` (goal, what does not change) → `qa-tester` (characterization tests) → owning agent (small steps) → `qa-tester` ∥ `code-reviewer` → `tech-writer` (if interfaces changed) | A refactor that changes the API contract becomes a feature. |

## 6. POC mode

`--poc` (or `poc: true` in an eval case) is a mode the orchestrator receives in its prompt (`Mode: poc`), not a separate agent. It reads `workflows/poc.md`, skips sizing, `status.md`, gates and reviews, routes the idea to one implementer, and always closes with one `tech-writer` call that records the POC in `poc/<slug>/README.md`. Settings come from `workflows/poc.yaml`: `haiku` everywhere, only implementers available to build, at most 2 builder calls (a hook denies more), one reserved call for the writer on top, and a spend cap.

```mermaid
sequenceDiagram
    participant H as Human
    participant O as orchestrator (haiku, no Write/Edit)
    participant S1 as specialist picked by the idea
    participant S2 as second specialist (only if needed)
    participant W as tech-writer (haiku, 8 turns)

    H->>O: Mode: poc + idea
    O->>O: route: site/page -> frontend-dev, native iOS app -> ios-developer, cross-platform app -> mobile-dev, API/script -> backend-dev, data -> database-engineer, LLM -> ai-engineer, deploy -> devops-engineer
    O->>S1: JSON brief {write: [poc/slug/], done_when: one smoke command, budget <= 40}
    S1-->>O: JSON report {checks: real smoke result}
    opt idea cannot be proven by one specialist
        O->>S2: JSON brief with S1's artifacts
        S2-->>O: JSON report
    end
    O->>W: JSON brief {task: record, write: [poc/slug/README.md], reports: [S1, S2 reports verbatim], budget: 10}
    W-->>O: JSON report {artifacts: [poc/slug/README.md]}
    O->>H: at most 8 lines: what was built, proof, what was faked, verdict, record path
```

Specialists get `shared/poc-rules.md` appended to their prompt: write only under `poc/<slug>/`, fake everything that is not the core idea, no test suite, lint or docs, run only the `done_when` command. The writer gets `shared/poc-record.md` instead: one file, at most 60 lines (idea, what was built, how to run it, results, learnings, verdict and next step), only facts from the reports, and written even when the idea failed or a specialist was `blocked`. The writer's call is reserved, so it never takes a builder's slot; it is skipped only when the orchestrator delegated nothing.
