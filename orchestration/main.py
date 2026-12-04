"""Runs the orchestrator with the subagents defined in agents/.

Usage:
  python orchestration/main.py "Add Google login" --mode with-approval
  python orchestration/main.py "Add Google login" --usage-out run.json
  python orchestration/main.py --dry-run     # only validates and lists the agents
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

from loader import load_orchestrator, load_subagents
from runner import format_usage, run_request


def dry_run():
    orch = load_orchestrator()
    print(f"orchestrator  model={orch['model']:<7} tools={orch['tools']}  prompt={len(orch['prompt'])} chars")
    for name, a in load_subagents().items():
        print(f"{name:<18} model={a['model']:<7} tools={a['tools']}  prompt={len(a['prompt'])} chars")


async def run(request: str, mode: str, usage_out: Path | None,
              max_turns: int | None, max_budget_usd: float | None):
    record = await run_request(request, mode, max_turns=max_turns, max_budget_usd=max_budget_usd)
    print(record.result or "")
    # Usage goes to stderr so stdout stays just the orchestrator's answer.
    print(f"\n[agents] {', '.join(record.agents_invoked) or 'none'}", file=sys.stderr)
    print(f"[usage]  {format_usage(record)}", file=sys.stderr)
    if usage_out:
        usage_out.write_text(json.dumps(record.to_dict(), indent=2), encoding="utf-8")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("request", nargs="?", help="request in natural language")
    p.add_argument("--mode", choices=["with-approval", "autonomous"], default="with-approval")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--usage-out", type=Path, help="write agents, tokens and cost as JSON")
    p.add_argument("--max-turns", type=int)
    p.add_argument("--max-budget-usd", type=float)
    args = p.parse_args()

    if args.dry_run:
        dry_run()
    elif args.request:
        asyncio.run(run(args.request, args.mode, args.usage_out,
                        args.max_turns, args.max_budget_usd))
    else:
        p.error("provide a request or use --dry-run")


if __name__ == "__main__":
    main()
