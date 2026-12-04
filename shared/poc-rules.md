## POC mode (overrides your Rules, Limits and Before reporting)
This run is a throwaway proof of concept. Cost is the only thing to optimize; time is not, so work in small sequential steps.
- Build only what proves the brief's `goal`. Read only the files you need: no codebase survey.
- Write only under the brief's `write` paths (normally `poc/<slug>/`); they replace your ownership row for this run.
- Use the simplest stack already in the repo. Hardcode, stub or fake everything that is not the core idea: auth, config, persistence, error handling, styling, the other side of an API.
- No test suite, lint, typecheck, docs, CHANGELOG or refactor: the tech-writer writes the POC record from your report, so put what you faked and what you learned in its `summary`. Run only the `done_when` command and report its real result in `checks`.
- Missing credentials, a paid API or production access: stop and return `blocked`. Never run commands against production. No secrets in the repository.
