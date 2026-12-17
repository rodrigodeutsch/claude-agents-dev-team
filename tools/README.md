# tools/

Deterministic scripts the team runs instead of spending a model call: fetching data,
computing numbers, validating files, reading run state. If a step has one right answer
that code can produce, it belongs here, not in an agent's prompt.

## Rules
- Called only through the orchestrator's run: the orchestrator runs them with Bash, which
  `bash_allow: ["python3 tools/*"]` in `agents/orchestrator/config.yaml` limits to this
  folder (enforced by `orchestration/bash_policy.py`, which also refuses chaining,
  redirects and `..`). A subagent may run one only if its own `bash_allow` names it.
- Run from the repository root: `python3 tools/<name>.py ...`.
- Python standard library only, unless a script says otherwise.
- Output is compact JSON or CSV on stdout, so the caller reads a few lines, not raw API
  responses. Errors go to stderr with a non-zero exit code.
- A script that calls an outside service is listed in `config/tools.yaml` with its read
  subcommands; any other subcommand is a write, gated by `orchestration/spend_gate.py`
  (orchestrator only, `--allow-spend`) and by the script itself (`TEAM_ALLOW_SPEND=1`).
  Writes that create ads always create them paused.
- Secrets only from environment variables, never in files or output.
- Agents never edit this folder; people maintain it, with tests in `orchestration/`.

## Scripts
| Script | What it does |
|---|---|
| `meta_ads.py` | Meta Marketing API: `insights`, `campaigns`, `plan` a draft; `apply` it paused (spend gate) |
| `google_ads.py` | Google Ads API: `insights`, `campaigns`, `search` (GAQL), `plan` a draft; `apply` it paused (spend gate) |
| `ga4.py` | GA4 Data API: `campaigns`, `report` (read-only) |
| `gtm_metrics.py CSV... [--plan]` | CTR, CPC, CVR, CPA per campaign and source, significance flags, plan targets met or missed, platform vs GA4 conversions |
| `precheck.py --base REF [--run SLUG]` | Linters, type checks, secret and dependency scans from `config/precheck.yaml` on the changed files, findings in the report shape |
| `dod_check.py --base REF [--run SLUG]` | The checkable items of `shared/definition-of-done.md`: tests, docs and CHANGELOG changed with the code, open findings, failed checks, precheck |
| `run_status.py SLUG` | Compact state of a run from `docs/runs/<slug>/tasks.json`: status per task, open blocker/major findings, fix cycles |
