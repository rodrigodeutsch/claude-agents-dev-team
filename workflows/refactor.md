# Workflow: refactor

1. `architect`: describes the goal, what changes and what does NOT change (identical external behavior). Short ADR if there is a relevant decision.
2. `qa-tester`: ensures characterization tests cover the current behavior before any change.
3. Owning agent: refactors in small steps, running the tests at each step.
4. `qa-tester`: full suite. `code-reviewer`: confirms there is no behavior change.
5. `tech-writer`: updates docs if documented internal interfaces changed.

A refactor that requires changing the API contract is no longer a refactor: treat it as a feature.
