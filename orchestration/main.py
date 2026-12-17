"""Runs the orchestrator with the subagents defined in agents/.

Usage:
  python orchestration/main.py "Add Google login" --mode with-approval
  python orchestration/main.py "Add Google login" --usage-out run.json
  python orchestration/main.py "QR code endpoint for any URL" --poc   # orchestrator in cheap POC mode
  python orchestration/main.py "Fix the Save button" --max-agent-calls 3
  python orchestration/main.py "Fix the Save button" --profile economy   # config/models.yaml
  python orchestration/main.py "Add Google login" --model architect=sonnet --model orchestrator=opus
  python orchestration/main.py "Fix the login crash" --with ios-developer   # force an on-demand agent
  python orchestration/main.py "Apply the approved draft gtm/campaigns/launch.yaml" --allow-spend
  python orchestration/main.py --dry-run     # only validates and lists the agents
  python orchestration/main.py --dry-run --profile max-quality   # models a profile would use
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

from runner import format_usage, run_request, run_settings


def describe(name: str, a: dict) -> str:
    line = (
        f"{name:<18} model={a['model']:<7} max_turns={a['max_turns'] or '-':<3} "
        f"effort={a['effort'] or '-':<6} tools={a['tools']}  prompt={len(a['prompt'])} chars"
    )
    if a["bash_allow"]:
        line += f"\n{'':<18} bash_allow={a['bash_allow']}"
    return line


def dry_run(poc: bool = False, profile: str | None = None, models: list[str] | None = None,
            request: str | None = None, with_agents: list[str] | None = None):
    s = run_settings("poc" if poc else "with-approval", profile=profile, models=models,
                     request=request, with_agents=with_agents)
    print(f"mode={s['mode']} profile={s['profile']} max_agent_calls={s['max_agent_calls'] or '-'} "
          f"reserved_calls={s['reserved_calls'] or '-'} "
          f"max_budget_usd={s['max_budget_usd'] or '-'}")
    print(describe("orchestrator", s["orchestrator"]))
    for name, a in s["subagents"].items():
        print(describe(name, a))


async def run(request: str, mode: str, usage_out: Path | None,
              max_turns: int | None, max_budget_usd: float | None,
              max_agent_calls: int | None, profile: str | None, models: list[str] | None,
              with_agents: list[str] | None, allow_spend: bool = False):
    record = await run_request(request, mode, max_turns=max_turns, max_budget_usd=max_budget_usd,
                               max_agent_calls=max_agent_calls, profile=profile, models=models,
                               with_agents=with_agents, allow_spend=allow_spend)
    print(record.result or "")
    # Usage goes to stderr so stdout stays just the orchestrator's answer.
    print(f"\n[agents] {', '.join(record.agents_invoked) or 'none'}", file=sys.stderr)
    print(f"[usage]  {format_usage(record)}", file=sys.stderr)
    for warning in record.gate_warnings:
        print(f"[gates]  still open when the run ended: {warning}", file=sys.stderr)
    if usage_out:
        usage_out.write_text(json.dumps(record.to_dict(), indent=2), encoding="utf-8")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("request", nargs="?", help="request in natural language")
    p.add_argument("--mode", choices=["with-approval", "autonomous"], default="with-approval")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--usage-out", type=Path, help="write agents, tokens and cost as JSON")
    p.add_argument("--max-turns", type=int, help="override the orchestrator's max_turns from config.yaml")
    p.add_argument("--max-budget-usd", type=float)
    p.add_argument("--max-agent-calls", type=int,
                   help="hard cap on subagent calls; further Agent calls are denied")
    p.add_argument("--poc", action="store_true",
                   help="cheap POC mode: the orchestrator delegates to one specialist, no gates "
                        "(workflows/poc.yaml)")
    p.add_argument("--profile", help="model profile from config/models.yaml: economy, balanced, "
                                     "max-quality (default: TEAM_PROFILE or the file's default)")
    p.add_argument("--model", action="append", metavar="AGENT=MODEL",
                   help="override one agent's model, e.g. orchestrator=opus (repeatable; "
                        "wins over the profile, POC mode and TEAM_MODEL_<AGENT>)")
    p.add_argument("--with", dest="with_agents", action="append", metavar="AGENT",
                   help="load an on-demand specialist (on_demand in its config.yaml) even if the "
                        "request does not mention its keywords (repeatable; also TEAM_WITH=a,b)")
    p.add_argument("--allow-spend", action="store_true",
                   help="your explicit yes for this run: the orchestrator may run the tools/ "
                        "subcommands that spend money or reach customers (config/tools.yaml), "
                        "such as applying an approved ads draft, always paused; default: reads only")
    args = p.parse_args()

    if args.dry_run:
        dry_run(args.poc, args.profile, args.model, args.request, args.with_agents)
    elif args.request:
        asyncio.run(run(args.request, "poc" if args.poc else args.mode, args.usage_out,
                        args.max_turns, args.max_budget_usd, args.max_agent_calls,
                        args.profile, args.model, args.with_agents, args.allow_spend))
    else:
        p.error("provide a request or use --dry-run")


if __name__ == "__main__":
    main()
