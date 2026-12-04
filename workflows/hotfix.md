# Workflow: hotfix (produção quebrada)

Fluxo mínimo. Sem fase de descoberta.

1. Agente dono do código: correção menor possível, com teste de regressão.
2. `code-reviewer` e `security-reviewer` em paralelo.
3. `devops-engineer`: plano de rollout e rollback. Um humano aplica; nenhum agente toca em produção.
4. `tech-writer`: nota de incidente (o que quebrou, causa, correção, prevenção) em `docs/runs/<slug>/incident.md`.

Melhorias que surgirem no caminho viram tarefas separadas, fora do hotfix.
