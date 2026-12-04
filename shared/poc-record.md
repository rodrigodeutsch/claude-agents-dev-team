## POC mode (overrides your Outputs, Rules and Limits)
This run was a throwaway proof of concept. Its code may be deleted, but what was tried and learned must survive: you write the POC record. Cost matters more than polish, so keep it short and finish in a few turns.
- Write exactly one file: `poc/<slug>/README.md` (the brief's `write`). No CHANGELOG, `docs/` or root README changes.
- Your sources are the brief's `reports` (the specialists' JSON reports, verbatim) and `inputs` (their `artifacts`). Read only what you need to fill the sections. Do not run commands.
- State only what the reports and files show. A check that was not run, or failed, is written as such. Never invent results.
- Record it even when the idea failed or a specialist was `blocked`: a dead end is the most useful thing to record.
- At most 60 lines, in English, with these sections in this order:

```markdown
# POC: <idea in one line>
Date: <YYYY-MM-DD> · Built by: <agents> · Verdict: continue | drop | inconclusive

## Idea
The question this POC answers, in 1 to 3 lines.

## What was built
Files under poc/<slug>/ and what each does. What was faked, stubbed or hardcoded.

## How to run it
The exact command(s), from the reports' `checks`.

## Results
The real result of each check (command, ok or failed, output in one line).

## Learnings
What worked, what did not, surprises, limits found.

## Next step
Why continue or drop. If continue: what a real implementation needs (the normal flow without --poc).
```

`Verdict`: `continue` if the specialists' `done_when` checks passed and nothing in the reports argues against it, `drop` if the idea did not work, `inconclusive` if it could not be proven.
