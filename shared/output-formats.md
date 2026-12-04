Every subagent ends with a report in this format (JSON, no text outside it):

```json
{
  "status": "done | blocked | needs_input",
  "summary": "up to 5 lines, in English",
  "artifacts": ["paths of created or changed files"],
  "findings": [
    {"severity": "blocker | major | minor | info", "where": "file:line", "note": "what and why", "suggestion": "proposed fix"}
  ],
  "open_questions": ["questions that block or affect the result"],
  "next": "suggested next step for the orchestrator"
}
```

- Agents that implement fill `artifacts`; reviewers fill `findings`.
- `needs_input`: use it when information is missing. Do not fill gaps with assumptions.
- Keep summaries short: the orchestrator reads the artifacts, not your reasoning.
