"""Exporta os subagentes para .claude/agents/<nome>.md (formato do Claude Code).

O orquestrador não é exportado: no Claude Code nativo esse papel é da sessão
principal. Copie o conteúdo de agents/orchestrator/CLAUDE.md para o CLAUDE.md
do projeto se quiser esse comportamento.

O CLAUDE.md raiz já é carregado pelo Claude Code, então não é repetido aqui.
"""
from pathlib import Path
from loader import BASE, AGENTS_DIR, load_agent

OUT = BASE / ".claude" / "agents"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for folder in sorted(AGENTS_DIR.iterdir()):
        if not folder.is_dir() or folder.name == "orchestrator":
            continue
        a = load_agent(folder.name, with_root=False)
        front = (
            "---\n"
            f"name: {a['name']}\n"
            f"description: {a['description']}\n"
            f"tools: {', '.join(a['tools'])}\n"
            f"model: {a['model']}\n"
            "---\n\n"
        )
        (OUT / f"{a['name']}.md").write_text(front + a["prompt"], encoding="utf-8")
        print("exportado", OUT / f"{a['name']}.md")


if __name__ == "__main__":
    main()
