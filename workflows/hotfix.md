# Workflow: hotfix (production is broken)

Minimal flow. No discovery phase.

0. `debugger`, only when the cause is not clear from the error and the diff since the last good deploy: root cause and owner, read-only. Logs and the deploy range go in its brief; it never queries production.
1. Owning agent: smallest possible fix, with a regression test.
2. `code-reviewer` and `security-reviewer` in parallel.
3. `devops-engineer`: rollout and rollback plan. A human applies it; no agent touches production.
4. `tech-writer`: incident note (what broke, cause, fix, prevention) in `docs/runs/<slug>/incident.md`.

Improvements that come up along the way become separate tasks, outside the hotfix.
