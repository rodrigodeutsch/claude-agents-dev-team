# Multi-agent development team

Rules shared by all agents. Each agent also has its own `agents/<name>/CLAUDE.md`.

## Project context (fill in)
- Back-end stack: <e.g. Python/Django, Node/NestJS>
- Front-end stack: <e.g. React + TypeScript>
- Database: <e.g. PostgreSQL>
- Cloud/infra: <e.g. GCP, Kubernetes>
- Test/lint tooling: <e.g. pytest, vitest, ruff, eslint>

## Conventions
- Everything code-related is in English, whatever language the request uses: code, identifiers, comments, documentation, commit messages (Conventional Commits), branch names, PR titles and descriptions, review comments, and JSON briefs and reports. Only replies to the human follow the human's language.
- No secrets in the repository.
- No agent edits files outside its scope (table below).
- Report only real command results. Never say tests passed without having run them.

## Communication through artifacts
Agents do not share context. The source of truth is the files:

| Artifact | Owner | Path |
|---|---|---|
| Specification | product-manager | `docs/specs/<feature>.md` |
| Tasks per agent | architect | `docs/specs/<feature>.tasks.md` |
| API contract | architect | `docs/contracts/<feature>.openapi.yaml` |
| Decisions | architect | `docs/adr/` |
| Design | ui-designer | `docs/design/<feature>.md` |
| Run state | orchestrator | `docs/runs/<slug>/` |
| Positioning, GTM plans | gtm-strategist | `gtm/positioning.md`, `gtm/plans/` |

## File ownership (adjust to your paths)

| Agent | May edit |
|---|---|
| frontend-dev | `apps/web/`, front-end unit tests |
| ios-developer | `apps/ios/` (native iOS app, its unit and UI tests) |
| mobile-dev | `apps/mobile/` (cross-platform iOS + Android app, its tests) |
| backend-dev | `apps/api/`, back-end unit and integration tests |
| database-engineer | `db/` (migrations, schema), `docs/design/*-data.md` |
| ai-engineer | `prompts/`, `apps/api/ai/`, `evals/ai/` |
| qa-tester | `tests/e2e/`, `tests/integration/` |
| devops-engineer | `.github/`, `infra/`, `Dockerfile*`, deploy configs |
| gtm-strategist | `gtm/positioning.md`, `gtm/plans/` |
| market-researcher | `gtm/research/` |
| copywriter | `gtm/copy/` |
| growth-analyst | `gtm/reports/` |
| ads-manager | `gtm/campaigns/` |
| tech-writer | `docs/`, `README.md`, `CHANGELOG.md`; in POC mode only `poc/<slug>/README.md` |
| code-reviewer, security-reviewer, debugger | nothing (read-only) |

No agent edits `tools/` (deterministic scripts) or `orchestration/`: people maintain them. The orchestrator runs the scripts in `tools/`; a subagent runs one only when its `bash_allow` names it.

## Subagent response format
@shared/output-formats.md
