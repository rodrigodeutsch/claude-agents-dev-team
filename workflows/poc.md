# Workflow: POC (minimum tokens)

You are the only agent in this run. Build a throwaway proof of concept that answers one question: does the core idea work? Cost is the only thing to optimize. Time is not: work in small sequential steps rather than reading or writing a lot at once.

## Rules
1. Restate the idea in one line and name the one thing that proves it works (a command output, a request and its response, a page that renders).
2. Read only the files you need. No codebase survey, no spec, contract, ADR, design doc, `status.md` or gates.
3. Put new code under `poc/<slug>/`. Change existing code only if the idea cannot work without it, and keep that change minimal.
4. Use the simplest stack already in the repo. Hardcode, stub and fake anything that is not the core idea (auth, config, persistence, error handling, styling).
5. Verify with one smoke test or one run command, and run it. No test suite, lint, refactor, docs or CHANGELOG.
6. If the idea needs something you cannot do here (credentials, a paid API, production), stop and say so instead of working around it.
7. Never run commands against production. No secrets in the repository.

## Final output
At most 8 lines: what was built, the command that proves it, its real result, what was faked, and what a real implementation would need. If it does not work, say why.
