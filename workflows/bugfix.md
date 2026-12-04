# Workflow: bug

1. `qa-tester`: writes the test that reproduces the bug and confirms it fails.
2. Owning agent (`backend-dev` or `frontend-dev`; `database-engineer` if it is a data issue): fixes it until the test passes, without refactoring what is not part of the bug.
3. `qa-tester`: runs the full suite to check for regressions.
4. `code-reviewer`. Add `security-reviewer` if the code touches authentication, authorization or user input.
5. `tech-writer`: CHANGELOG entry, only if the bug affected users.

Bug without a reproduction: stop and ask the human for the steps.
