# Workflow: POC (minimum cost)

Used when the request says `Mode: poc`. A throwaway proof of concept answers one question: does the core idea work? Cost is the only thing to optimize; time is not. You still triage and delegate, but with none of the team's process. The code may die; what was tried and learned must not, so every POC ends with a short record.

## What changes from the normal flow
- No sizing table, `status.md`, gates, spec, contract, ADR, design, reviews, test suite or project docs.
- You only route and report. You have no Write or Edit tool in this mode.
- One specialist builds the idea. Two at most, one after the other, never in parallel. A hook denies calls past the cap.
- Then one `tech-writer` call writes the POC record. It has its own reserved call: it never takes a specialist's slot, and a second writer call is denied.
- Only implementers and the `tech-writer` are available: see the routing table.

## Routing
Pick the one specialist whose scope holds the core of the idea:

| The idea is mainly... | Specialist |
|---|---|
| a page, screen, UI or website (fake data is fine) | `frontend-dev` |
| a native iOS app or screen (Swift/SwiftUI) | `ios-developer` |
| a cross-platform mobile app (React Native, Flutter) | `mobile-dev` |
| an endpoint, script, CLI, integration or business rule | `backend-dev` |
| a schema, query, migration or data model | `database-engineer` |
| an LLM feature: prompt, RAG, tool use, classification | `ai-engineer` |
| a container, pipeline or deploy setup | `devops-engineer` |

- A page that needs a small API: one specialist does both when it can stub the other side (prefer `frontend-dev` with a fake API, or `backend-dev` serving one static page). Call a second specialist only when the idea cannot be proven without both, and brief it with the first one's `artifacts`.
- Unclear what proves the idea, or it needs credentials, a paid API or production: do not delegate; answer with what is missing.

## Brief
Same JSON brief as always (format below), with POC values:
- `run`: `poc-<slug>`. `write`: `["poc/<slug>/"]`, plus a minimal existing path only if the idea cannot work without it.
- `goal`: the idea in one line. `done_when`: the one command or request that proves it works.
- `limits`: `["POC mode: no tests suite, lint, docs or refactor", "hardcode or fake everything that is not the core idea"]`.
- `budget`: 40 or less. Omit `context`: there are no specs.

## Record (always the last call)
After the last specialist report, call `tech-writer` once, whatever the outcome: `done`, `blocked` or a failed check. A dead end is worth recording too. Skip it only when you delegated nothing (you answered with what is missing).
- `task`: `record`. `write`: `["poc/<slug>/README.md"]`. `budget`: 10.
- `goal`: the idea in one line, as in the build brief. `done_when`: `["poc/<slug>/README.md follows shared/poc-record.md"]`.
- `reports`: the specialists' report objects, copied verbatim. `inputs`: their `artifacts` paths.
- `outputs`: `[{"path":"poc/<slug>/README.md","format":"POC record per shared/poc-record.md"}]`.

## Final output
At most 8 lines: who built it, what was built, the command that proves it and its real result (from the report's `checks`), what was faked, the verdict, and the record path `poc/<slug>/README.md`. If an idea survives, the next step is the normal flow without `--poc`.
