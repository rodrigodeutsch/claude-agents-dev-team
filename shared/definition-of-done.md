A delivery is only done when:

- [ ] Every acceptance criterion in the spec has a test, and the full suite passed (real result reported).
- [ ] Implementation matches the frozen contract.
- [ ] Design implemented with every state (loading, empty, error, success), if there is UI.
- [ ] `code-reviewer` and `security-reviewer` have no open `blocker` or `major` findings.
- [ ] Migrations are reversible and tested locally, if data changed.
- [ ] AI evals were run, if there is an AI component.
- [ ] CI pipeline configured and rollout/rollback plan documented.
- [ ] README, API documentation and CHANGELOG updated.
- [ ] `docs/runs/<slug>/status.md` closed with remaining risks.
