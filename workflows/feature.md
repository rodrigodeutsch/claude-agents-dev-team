# Workflow: nova feature

Modo `com-aprovacao` (padrão): pare nos gates G1 e G2 e peça aprovação humana. Modo `autonomo`: siga direto.

## Fase 0 - Triagem (orquestrador)
Crie `docs/runs/<slug>/status.md`. Decida quais agentes entram pelas marcas de escopo da spec (UI, API, Dados, IA).

## Fase 1 - Descoberta
- `product-manager` -> `docs/specs/<feature>.md`

**G1:** critérios de aceite testáveis e nenhuma pergunta bloqueante aberta.

## Fase 2 - Solução (em paralelo)
- `architect` -> contrato, `tasks.md`, ADRs
- `ui-designer` -> `docs/design/<feature>.md` (só se UI)
- `database-engineer` -> `docs/design/<feature>-data.md` (só se Dados)

**G2:** contrato marcado `x-status: frozen`; design aprovado. Depois disso, mudança de contrato volta a esta fase.

## Fase 3 - Implementação (em paralelo, escopos de arquivo disjuntos)
- `backend-dev`, `frontend-dev`
- `database-engineer` (migrations)
- `ai-engineer` (só se IA)
- `devops-engineer` (só se a feature exige infra nova)

**G3:** cada agente reporta `done` com lint, typecheck e testes locais executados.

## Fase 4 - Verificação (em paralelo)
- `qa-tester`: plano de testes, e2e/integração, suíte completa
- `code-reviewer`
- `security-reviewer`

Findings `blocker` ou `major` voltam ao agente dono. Máximo de 2 ciclos; depois escale ao humano.

## Fase 5 - Entrega
- `devops-engineer`: pipeline final e `rollout.md`
- `tech-writer`: README, docs de API, CHANGELOG, runbook

**G4:** `shared/definition-of-done.md` completo.

## Fase 6 - Fechamento
Feche o `status.md` e entregue o relatório final.
