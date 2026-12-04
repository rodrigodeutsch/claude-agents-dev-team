"""Runs the orchestrator with the subagents defined in agents/.

Usage:
  python orchestration/main.py "Add Google login" --mode with-approval
  python orchestration/main.py --dry-run     # only validates and lists the agents
"""
import argparse
import asyncio
from loader import BASE, load_orchestrator, load_subagents


def describe(name: str, a: dict) -> str:
    line = (
        f"{name:<18} model={a['model']:<7} max_turns={a['max_turns'] or '-':<3} "
        f"effort={a['effort'] or '-':<6} tools={a['tools']}  prompt={len(a['prompt'])} chars"
    )
    if a["bash_allow"]:
        line += f"\n{'':<18} bash_allow={a['bash_allow']}"
    return line


def dry_run():
    print(describe("orchestrator", load_orchestrator()))
    for name, a in load_subagents().items():
        print(describe(name, a))


def optional(**fields) -> dict:
    """Drop unset fields so the SDK/CLI defaults apply."""
    return {k: v for k, v in fields.items() if v is not None}


async def run(request: str, mode: str):
    # Imported here so --dry-run works without the SDK installed.
    from claude_agent_sdk import query, ClaudeAgentOptions, AgentDefinition, HookMatcher
    from bash_policy import sdk_hook

    orch = load_orchestrator()
    subagents = load_subagents()
    agents = {
        name: AgentDefinition(
            description=a["description"],
            prompt=a["prompt"],
            tools=a["tools"],
            model=a["model"],
            **optional(maxTurns=a["max_turns"], effort=a["effort"]),
        )
        for name, a in subagents.items()
    }
    # `tools` cannot hold patterns like Bash(git diff *), so per-agent Bash
    # allow-lists are enforced by a session hook that also sees subagent calls.
    policies = {n: a["bash_allow"] for n, a in subagents.items() if a["bash_allow"]}
    hooks = {"PreToolUse": [HookMatcher(matcher="Bash", hooks=[sdk_hook(policies)])]} if policies else None
    options = ClaudeAgentOptions(
        system_prompt=orch["prompt"],
        agents=agents,
        allowed_tools=orch["tools"],
        model=orch["model"],
        cwd=str(BASE),
        **optional(max_turns=orch["max_turns"], effort=orch["effort"], hooks=hooks),
    )
    prompt = f"Mode: {mode}\n\nRequest:\n{request}"
    async for message in query(prompt=prompt, options=options):
        if hasattr(message, "result"):
            print(message.result)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("request", nargs="?", help="request in natural language")
    p.add_argument("--mode", choices=["with-approval", "autonomous"], default="with-approval")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()

    if args.dry_run:
        dry_run()
    elif args.request:
        asyncio.run(run(args.request, args.mode))
    else:
        p.error("provide a request or use --dry-run")


if __name__ == "__main__":
    main()
