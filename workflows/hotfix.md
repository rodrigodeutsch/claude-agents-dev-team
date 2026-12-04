# Workflow: hotfix (production is broken)

Minimal flow. No discovery phase.

1. Owning agent: smallest possible fix, with a regression test.
2. `code-reviewer` and `security-reviewer` in parallel.
3. `devops-engineer`: rollout and rollback plan. A human applies it; no agent touches production.
4. `tech-writer`: incident note (what broke, cause, fix, prevention) in `docs/runs/<slug>/incident.md`.

Improvements that come up along the way become separate tasks, outside the hotfix.
