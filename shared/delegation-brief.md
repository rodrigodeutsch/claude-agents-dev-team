Every delegation to a subagent uses this format:

```
GOAL: one sentence on what must exist at the end.
CONTEXT: paths of the artifacts to read (spec, contract, design). Do not paste content.
INPUTS: files and directories the agent must read.
OUTPUTS: files to produce, with the expected format.
TOOLS/SOURCES: what it may use.
LIMITS: what NOT to do and which directories it may edit.
DONE WHEN: how to know it is finished (tests, checklist).
BUDGET: approximate maximum number of tool calls.
```

Rules:
- One goal per delegation.
- Two agents running in parallel never get the same write directory.
- Pass review findings with `file:line`, not paraphrased.
