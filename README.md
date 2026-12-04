# Time de desenvolvimento multi-agente (Claude)

Um orquestrador e 12 subagentes cobrindo produto, design, front-end, back-end, dados, IA, qualidade, segurança, DevOps e documentação. Cada agente tem uma pasta com seu `CLAUDE.md` (o prompt dele) e um `config.yaml` (modelo, ferramentas e descrição).

## Estrutura

```
CLAUDE.md                  regras comuns (stack, convenções, propriedade de arquivos)
agents/<nome>/CLAUDE.md    prompt do agente
agents/<nome>/config.yaml  model, tools, description
shared/                    formato de delegação, formato de saída, definition of done
workflows/                 feature, bugfix, refactor, hotfix
docs/                      specs, contratos, design, ADRs, execuções (templates incluídos)
evals/cases.yaml           casos para testar a triagem do orquestrador
orchestration/             loader, runner (Agent SDK) e exportador para o Claude Code
```

## Agentes

| Agente | Fase | Modelo | Escreve em |
|---|---|---|---|
| orchestrator | todas | opus | `docs/runs/` |
| product-manager | descoberta | sonnet | `docs/specs/` |
| architect | solução | opus | `docs/` (contrato, ADR, tasks) |
| ui-designer | solução | sonnet | `docs/design/` |
| database-engineer | solução/implementação | sonnet | `db/` |
| frontend-dev | implementação | sonnet | `apps/web/` |
| backend-dev | implementação | sonnet | `apps/api/` |
| ai-engineer | implementação (se IA) | sonnet | `prompts/`, `evals/ai/` |
| qa-tester | verificação | sonnet | `tests/e2e/`, `tests/integration/` |
| code-reviewer | verificação | sonnet | somente leitura |
| security-reviewer | verificação | sonnet | somente leitura |
| devops-engineer | entrega | sonnet | CI, Docker, infra |
| tech-writer | entrega | haiku | docs, README, CHANGELOG |

## Como usar

1. Copie o conteúdo desta pasta para a raiz do seu projeto.
2. Preencha a seção "Contexto do projeto" e a tabela de propriedade de arquivos no `CLAUDE.md` raiz.
3. Preencha `docs/design/system.md` com seus tokens e componentes.
4. Instale e valide:
   ```
   pip install -r orchestration/requirements.txt
   python orchestration/main.py --dry-run
   ```
5. Execute um pedido:
   ```
   python orchestration/main.py "Permitir exportar histórico de pedidos em CSV" --mode com-aprovacao
   ```

O `loader.py` junta o `CLAUDE.md` raiz com o do agente e expande linhas `@shared/arquivo.md`. Ele não depende do SDK; o `main.py` converte o resultado em `AgentDefinition`. Confira os campos na [referência do SDK](https://code.claude.com/docs/en/agent-sdk/subagents), pois eles variam entre versões.

### No Claude Code nativo

```
python orchestration/export_native.py
```

Gera `.claude/agents/<nome>.md` para os 12 subagentes. O orquestrador é a sessão principal: copie `agents/orchestrator/CLAUDE.md` para o `CLAUDE.md` do projeto.

## Princípios de desenho

- **Contract-first:** o contrato de API congelado permite front e back em paralelo sem compartilhar contexto.
- **Comunicação por arquivos:** specs, contratos e `status.md` são a memória do time, não o contexto do orquestrador.
- **Escala de esforço:** bug simples usa 1 a 2 agentes; só feature completa usa o fluxo inteiro.
- **Gates humanos** em G1 (spec) e G2 (contrato e design) no modo `com-aprovacao`.
- **Revisão independente:** reviewers são somente leitura e não implementam correções.
- **Segurança operacional:** nenhum agente executa comandos contra produção.

## Custo e quando NÃO usar

Sistemas multi-agente gastam muito mais tokens que um agente único (a Anthropic relata cerca de 15x mais que um chat). Para tarefas pequenas ou fortemente acopladas, um agente único com bom prompt costuma bastar. Use `evals/cases.yaml` para medir se o orquestrador está acionando só o necessário.

## Manutenção

- Adicione uma regra ao `CLAUDE.md` do agente quando ele errar pela segunda vez, em vez de inflar o arquivo de antemão.
- Mantenha cada `CLAUDE.md` abaixo de 200 linhas e as instruções verificáveis.
- Adicione agentes criando `agents/<nome>/` com os dois arquivos; o loader os encontra sozinho.
