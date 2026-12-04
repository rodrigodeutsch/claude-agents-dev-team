"""Executa o orquestrador com os subagentes definidos em agents/.

Uso:
  python orchestration/main.py "Adicionar login com Google" --mode com-aprovacao
  python orchestration/main.py --dry-run     # só valida e lista os agentes
"""
import argparse
import asyncio
from loader import BASE, load_orchestrator, load_subagents


def dry_run():
    orch = load_orchestrator()
    print(f"orchestrator  model={orch['model']:<7} tools={orch['tools']}  prompt={len(orch['prompt'])} chars")
    for name, a in load_subagents().items():
        print(f"{name:<18} model={a['model']:<7} tools={a['tools']}  prompt={len(a['prompt'])} chars")


async def run(request: str, mode: str):
    # Importado aqui para o --dry-run funcionar sem o SDK instalado.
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
    )
    prompt = f"Modo: {mode}\n\nPedido:\n{request}"
    async for message in query(prompt=prompt, options=options):
        if hasattr(message, "result"):
            print(message.result)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("request", nargs="?", help="pedido em linguagem natural")
    p.add_argument("--mode", choices=["com-aprovacao", "autonomo"], default="com-aprovacao")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()

    if args.dry_run:
        dry_run()
    elif args.request:
        asyncio.run(run(args.request, args.mode))
    else:
        p.error("informe o pedido ou use --dry-run")


if __name__ == "__main__":
    main()
