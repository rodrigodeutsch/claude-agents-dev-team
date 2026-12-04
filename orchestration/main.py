"""Runs the orchestrator with the subagents defined in agents/.

Usage:
  python orchestration/main.py "Add Google login" --mode with-approval
  python orchestration/main.py --dry-run     # only validates and lists the agents
"""
import argparse
import asyncio
from loader import BASE, load_orchestrator, load_subagents
from protocol import sdk_hooks


def dry_run():
    orch = load_orchestrator()
    print(f"orchestrator  model={orch['model']:<7} tools={orch['tools']}  prompt={len(orch['prompt'])} chars")
    for name, a in load_subagents().items():
        print(f"{name:<18} model={a['model']:<7} tools={a['tools']}  prompt={len(a['prompt'])} chars")


async def run(request: str, mode: str):
    # Imported here so --dry-run works without the SDK installed.
    from claude_agent_sdk import query, ClaudeAgentOptions, AgentDefinition

    orch = load_orchestrator()
    agents = {
        name: AgentDefinition(
            description=a["description"],
            prompt=a["prompt"],
            tools=a["tools"],
            model=a["model"],
        )
        for name, a in load_subagents().items()
    }
    options = ClaudeAgentOptions(
        system_prompt=orch["prompt"],
        agents=agents,
        allowed_tools=orch["tools"],
        model=orch["model"],
        cwd=str(BASE),
        hooks=sdk_hooks(),  # enforce the JSON brief/report protocol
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
